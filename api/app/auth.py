"""Manage password and OIDC identity, session cookies, roles, and rate limits."""

import os
import secrets
from datetime import datetime, timedelta
from typing import Annotated, TypeAlias

import jwt
from authlib.integrations.starlette_client import OAuth
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pwdlib import PasswordHash
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import DateTime, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, mapped_column

from .db import DB, Record, cache, now

secret = os.environ["SECRET_KEY"]
if len(secret) < 32:
    raise RuntimeError("Use a random SECRET_KEY of at least 32 characters")
origin = os.getenv("PUBLIC_URL", "http://localhost:3000").rstrip("/")
secure = origin.startswith("https://")
router = APIRouter(prefix="/auth", tags=["Identity"])
hasher = PasswordHash.recommended()
dummy_hash = hasher.hash(secrets.token_hex(32))
oauth = OAuth()
oidc_enabled = bool(
    os.getenv("OIDC_CLIENT_ID")
    and os.getenv("OIDC_CLIENT_SECRET")
    and os.getenv("OIDC_DISCOVERY_URL")
)
if oidc_enabled:
    oauth.register(
        "provider",
        client_id=os.environ["OIDC_CLIENT_ID"],
        client_secret=os.environ["OIDC_CLIENT_SECRET"],
        server_metadata_url=os.environ["OIDC_DISCOVERY_URL"],
        client_kwargs={
            "scope": "openid email profile",
            "code_challenge_method": "S256",
        },
    )


class User(Record):
    """Persist a parent or staff account and its active identity-provider links."""

    __tablename__ = "users"
    email: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]
    password_hash: Mapped[str | None]
    subject: Mapped[str | None] = mapped_column(unique=True)
    role: Mapped[str] = mapped_column(default="parent")
    verified: Mapped[bool] = mapped_column(default=False)
    enabled: Mapped[bool] = mapped_column(default=True)
    telegram_id: Mapped[str | None] = mapped_column(unique=True)
    telegram_linked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


def profile(u: User):
    """Expose only the account fields needed by the browser."""
    return {
        "id": u.id,
        "name": u.name,
        "email": u.email,
        "role": u.role,
        "telegram": bool(u.telegram_id),
        "enabled": u.enabled,
        "verified": u.verified,
    }


class Login(BaseModel):
    """Validate the email and password accepted by the sign-in endpoint."""

    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class Register(Login):
    """Add the bounded display name required when creating a parent account."""

    name: str = Field(min_length=1, max_length=80, pattern=r"\S")


def issue(user: User, response: Response):
    """Create short-lived access and refresh sessions for a verified account."""
    if not user.enabled:
        raise HTTPException(403, "Account disabled")
    if not user.verified:
        raise HTTPException(403, "Verify your email before signing in.")
    lifetime = 900
    refresh = secrets.token_urlsafe(48)
    sid = secrets.token_urlsafe(32)
    token = jwt.encode(
        {
            "iss": "eduflow",
            "aud": "portal",
            "sub": user.id,
            "jti": sid,
            "exp": now() + timedelta(seconds=lifetime),
        },
        secret,
        algorithm="HS256",
    )
    cache.setex(f"session:{sid}", lifetime, user.id)
    response.set_cookie(
        "session", token, max_age=lifetime, httponly=True, secure=secure, samesite="lax"
    )
    cache.setex("refresh:" + refresh, 604800, user.id + "|" + sid)
    response.set_cookie(
        "refresh", refresh, httponly=True, secure=secure, samesite="lax", max_age=604800
    )
    return profile(user)


@router.post("/refresh")
def renew(request: Request, response: Response, db: DB):
    """Rotate a one-time refresh cookie and issue a fresh access session."""
    value = cache.getdel("refresh:" + request.cookies.get("refresh", ""))
    if not value:
        raise HTTPException(401, "Please sign in again")
    uid, sid = value.split("|")
    cache.delete("session:" + sid)
    user = db.get(User, uid)
    if not user:
        raise HTTPException(401, "Please sign in again")
    return issue(user, response)


def current(request: Request, db: DB):
    """Resolve and validate the current cookie-backed session."""
    try:
        data = jwt.decode(
            request.cookies.get("session", ""),
            secret,
            algorithms=["HS256"],
            audience="portal",
            issuer="eduflow",
            options={"require": ["exp", "sub", "jti"]},
        )
        if cache.get("session:" + data["jti"]) == data["sub"]:
            user = db.get(User, data["sub"])
            if user and user.enabled and user.verified:
                request.state.sid = data["jti"]
                return user
    except jwt.InvalidTokenError:
        pass
    raise HTTPException(401, "Sign in to continue")


Actor: TypeAlias = Annotated[User, Depends(current)]


def require(*roles):
    """Build a dependency that allows only the listed account roles."""

    def check(user: Actor):
        """Reject callers whose active role is outside the allowed set."""
        if user.role not in roles:
            raise HTTPException(403, "Insufficient permissions")
        return user

    return check


def throttle(key: str, limit: int, seconds: int = 60):
    """Count attempts atomically in Redis and reject requests above the limit."""
    count, _ = cache.pipeline().incr(key).expire(key, seconds, nx=True).execute()
    if count > limit:
        raise HTTPException(429, "Too many attempts. Try again later.")


def save(db, user):
    """Persist an account and turn duplicate-email races into a conflict response."""
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            409, "This email already has an account. Use your original sign-in method."
        )


@router.post("/register", status_code=201)
def register(data: Register, db: DB, response: Response, chat: bool = False):
    """Create a parent account and require email verification outside demo mode."""
    throttle("register:" + data.email.lower(), 5)
    user = User(
        name=data.name.strip(),
        email=data.email.lower(),
        password_hash=hasher.hash(data.password),
        verified=os.getenv("DEMO_MODE") == "true",
    )
    if not user.verified:
        existing = db.scalar(select(User).filter_by(email=user.email))
        if existing and existing.verified:
            raise HTTPException(409, "Email already registered")
        if existing:
            user = existing
        send_verification(user, data, chat)
        return {"verify": True}
    save(db, user)
    return issue(user, response)


def send_verification(user, data, chat=False):
    """Email a short-lived verification link and store its pending account data."""
    import json
    import smtplib
    from email.message import EmailMessage

    code = secrets.token_urlsafe(32)
    message = EmailMessage()
    try:
        message["From"] = os.environ["SMTP_FROM"]
        message["To"] = user.email
        message["Subject"] = "Verify your EduFlow account"
        message.set_content(
            "If you registered on EduFlow, open this link within 15 minutes to verify your address: "
            + origin
            + ("/chat#verify=" if chat else "/#verify=")
            + code
            + (
                "\nYou can also paste this verification link into your original tuition chat."
                if chat
                else ""
            )
        )
        with smtplib.SMTP(
            os.environ["SMTP_HOST"], int(os.getenv("SMTP_PORT", "587")), timeout=10
        ) as mail:
            mail.starttls()
            if os.getenv("SMTP_USER"):
                mail.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
            mail.send_message(message)
    except (KeyError, OSError, smtplib.SMTPException):
        raise HTTPException(503, "Verification email unavailable. Check SMTP settings.")
    cache.setex(
        "verify:" + code,
        900,
        json.dumps(
            {
                "email": user.email,
                "name": data.name.strip(),
                "password_hash": user.password_hash,
            }
        ),
    )


class Verification(BaseModel):
    """Carry the one-time email verification token submitted by the browser."""

    code: str


@router.post("/verify")
def verify(data: Verification, db: DB, response: Response):
    """Consume a one-time verification code, create the account, and sign in."""
    import json

    value = cache.getdel("verify:" + data.code)
    if not value:
        raise HTTPException(400, "Invalid or expired link. Register again.")
    user = User(**json.loads(value), verified=True)
    save(db, user)
    return issue(user, response)


@router.post("/login")
def login(data: Login, db: DB, response: Response):
    """Authenticate and issue a browser session."""
    return issue(authenticate(data, db), response)


def authenticate(data: Login, db: DB, *, lock=False):
    """Verify credentials with shared throttling and a timing-safe fallback."""
    email = data.email.lower()
    throttle("login:" + email, 10)
    query = select(User).where(User.email == email)
    user = db.scalar(query.with_for_update() if lock else query)
    if (
        not hasher.verify(data.password, (user and user.password_hash) or dummy_hash)
        or not user
        or not user.password_hash
    ):
        raise HTTPException(401, "Incorrect email or password")
    return user


@router.get("/me")
def me(user: Actor):
    """Return the authenticated account's browser-safe profile."""
    return profile(user)


@router.post("/logout")
def logout(request: Request, response: Response):
    """Revoke access and refresh sessions and clear both authentication cookies."""
    # Logout must revoke a surviving refresh session even if the access JWT
    # has expired. An absent or invalid cookie is safe to discard.
    value = cache.getdel("refresh:" + request.cookies.get("refresh", ""))
    if value:
        _, sid = value.split("|")
        cache.delete("session:" + sid)
    try:
        data = jwt.decode(
            request.cookies.get("session", ""),
            secret,
            algorithms=["HS256"],
            audience="portal",
            issuer="eduflow",
            options={"require": ["exp", "sub", "jti"], "verify_exp": False},
        )
        cache.delete("session:" + data["jti"])
    except jwt.InvalidTokenError:
        pass
    response.delete_cookie("session")
    response.delete_cookie("refresh")
    return {"ok": True}


@router.get("/oidc")
async def start(request: Request):
    """Start the configured OpenID Connect authorization redirect."""
    if not oidc_enabled:
        raise HTTPException(503, "Single sign-on is not configured")
    return await oauth.provider.authorize_redirect(
        request, origin + "/api/v1/auth/callback"
    )


@router.get("/callback")
async def callback(request: Request, db: DB):
    """Validate the identity-provider response and resolve its account."""
    if not oidc_enabled:
        raise HTTPException(503, "Single sign-on is not configured")
    try:
        token = await oauth.provider.authorize_access_token(request)
        info = token["userinfo"]
        if info.get("email_verified") is not True or not info.get("email"):
            raise ValueError()
        subject = info["iss"] + "|" + info["sub"]
    except Exception:
        raise HTTPException(
            401, "Single sign-on requires a verified email and a valid identity token"
        )
    user = db.scalar(select(User).where(User.subject == subject))
    if not user:
        user = User(
            name=info.get("name") or info["email"],
            email=info["email"].lower(),
            subject=subject,
            verified=True,
        )
        save(db, user)
    redirect = RedirectResponse(origin + "/", 303)
    issue(user, redirect)
    return redirect
