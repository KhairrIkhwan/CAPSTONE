import hmac
import json
import os
import re
import secrets
import time

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from . import assistant, guest, payments
from .auth import Actor, Register, User, hasher, origin, throttle
from .db import DB, Session, cache, engine, now
from .models import Enrolment, Notification, Payment
from .receipts import render_receipt

router = APIRouter(tags=["Integrations"])
token = os.getenv("TELEGRAM_BOT_TOKEN")
tg_secret = os.getenv("TELEGRAM_WEBHOOK_SECRET", "")
bot = os.getenv("TELEGRAM_USERNAME")
telegram = bool(token and bot and len(tg_secret) >= 16)


@router.post("/telegram")
def link(user: Actor):
    if not telegram:
        raise HTTPException(503, "Configure the Telegram bot first")
    code = secrets.token_urlsafe(24)
    cache.setex("telegram:" + code, 300, user.id)
    cache.setex("latest:" + user.id, 300, code)
    return {"url": f"https://t.me/{bot}?start={code}"}


class GuestLink(BaseModel):
    code: str = Field(pattern=r"^[A-Za-z0-9_-]{32}$")


@router.post("/telegram/guest-link")
def guest_link(data: GuestLink, user: Actor):
    if not telegram or user.role != "parent" or user.email.endswith("@demo.invalid"):
        raise HTTPException(403, "Parent Telegram linking unavailable")
    throttle("telegram:claim:" + user.id, 5)
    cid = cache.getdel("telegram:guest:" + data.code)
    if not cid:
        raise HTTPException(400, "Link expired. Request another in Telegram.")
    # A forwarded or stolen browser link cannot silently bind an account.
    confirmation = secrets.token_urlsafe(18)
    cache.setex("telegram:accept:" + confirmation, 300, cid + "|" + user.id)
    try:
        send(
            cid,
            "Link this chat to "
            + user.email
            + "? Confirm only if this is your account.",
            [{"text": "Link my account", "callback_data": "/link " + confirmation}],
        )
    except httpx.HTTPError:
        cache.delete("telegram:accept:" + confirmation)
        raise HTTPException(
            502, "Telegram unavailable. Request a new registration link."
        )
    return {"ok": True}


def guest_buttons(cid):
    code = secrets.token_urlsafe(24)
    cache.setex("telegram:guest:" + code, 900, cid)
    return [
        {"text": "Register / Sign in securely", "url": origin + "/#telegram=" + code}
    ]


@router.delete("/telegram")
def unlink(user: Actor, db: DB):
    # Serialize connection changes with the notification delivery worker.
    user = db.get(User, user.id, with_for_update=True, populate_existing=True)
    cache.delete("latest:" + user.id)
    user.telegram_id = None
    user.telegram_linked_at = None
    db.commit()
    return {"ok": True}


def send(cid, text, buttons=None):
    body = {"chat_id": cid, "text": text[:4000]}
    if buttons:
        body["reply_markup"] = {"inline_keyboard": [buttons]}
    response = httpx.post(
        f"https://api.telegram.org/bot{token}/sendMessage", json=body, timeout=10
    )
    response.raise_for_status()


def demo_registration(db, cid, question, message):
    """Local demo only. Never route registration replies through the AI."""
    key = "telegram:registration:" + cid
    command = question.lower()
    is_password = command == "/password" or command.startswith("/password ")
    if is_password:
        # Remove the credential before doing anything else. Deletion cannot
        # undo transmission to Telegram, so only disposable demo passwords
        # are permitted and a failed deletion blocks account creation.
        if type(message.get("message_id")) is not int:
            return "Password submission could not be protected. Try the website form."
        try:
            response = httpx.post(
                f"https://api.telegram.org/bot{token}/deleteMessage",
                json={"chat_id": cid, "message_id": message["message_id"]},
                timeout=10,
            )
            response.raise_for_status()
            if not response.json().get("ok"):
                return "Could not delete that message. Use the website form instead."
        except (httpx.HTTPError, ValueError):
            return "Could not delete that message. Use the website form instead."
    if os.getenv("DEMO_MODE") != "true":
        cache.delete(key)
        return "Use the secure website registration form." if is_password else None
    if command == "/register":
        throttle("telegram:register-start:" + cid, 5)
        cache.setex(key, 900, json.dumps({"step": "name"}))
        return (
            "Let's create your demo parent account here. "
            "Use fictional details and a unique disposable test password. "
            "Telegram bot messages are not end-to-end encrypted. "
            "What is your full name? (/cancel to stop, /website for the form)"
        )
    raw = cache.get(key)
    if command in ("/cancel", "/website"):
        cache.delete(key)
        return "Registration cancelled." if raw and command == "/cancel" else None
    if not raw:
        return (
            "Registration expired. Type /register to begin again."
            if is_password
            else None
        )
    throttle("telegram:registration-step:" + cid, 20)
    state = json.loads(raw)
    if is_password and state["step"] != "password":
        return "Please complete the name and email steps first."
    if state["step"] == "name":
        if question.startswith("/") or not 1 <= len(question) <= 80:
            return "Enter your full name (1–80 characters), or /cancel."
        state.update(step="email", name=question)
        cache.setex(key, 900, json.dumps(state))
        return "What is your email address? You can use it to sign in on the website."
    if state["step"] == "email":
        try:
            validated = Register(
                name=state["name"], email=question, password="temporary-validation"
            )
        except ValidationError:
            return "Enter a valid email address."
        state.update(step="password", email=str(validated.email).lower())
        cache.setex(key, 900, json.dumps(state))
        return (
            "Create a unique demo password, 8–128 characters. "
            "Send /password followed by your disposable password. "
            "I will try to delete the message immediately. Never reuse a real password."
        )
    if not is_password:
        return "For your safety, use /password followed by a disposable test password, or /website."
    password = question.partition(" ")[2]
    try:
        data = Register(name=state["name"], email=state["email"], password=password)
    except ValidationError:
        return "Password must contain 8–128 characters. Try /password again."
    throttle("telegram:registration-finish:" + cid, 5)
    throttle("register:" + data.email.lower(), 5)
    if cache.getdel(key) != raw:
        return "Registration changed or expired. Type /register to begin again."
    user = User(
        name=data.name.strip(),
        email=data.email.lower(),
        password_hash=hasher.hash(data.password),
        verified=True,
        telegram_id=cid,
        telegram_linked_at=now(),
    )
    try:
        db.add(user)
        db.flush()
        transferred = guest.transfer(db, user, "tg:" + cid)
        db.commit()
    except IntegrityError:
        db.rollback()
        return "Account already exists or chat is linked. Use /website to sign in or /register to try again."
    return (
        "Parent account created and Telegram linked! You can sign in to the website with your email and test password. "
        + (
            "Type /resume to continue your tuition selection."
            if transferred
            else "Tell me your child's name, year and subjects to start booking."
        )
    )


def deliver(db):
    if not telegram:
        return
    for n, u in db.execute(
        select(Notification, User)
        .join(User, User.id == Notification.owner)
        .where(
            ~Notification.delivered,
            User.telegram_id.is_not(None),
            User.telegram_linked_at.is_not(None),
            Notification.created_at > User.telegram_linked_at,
            User.enabled,
        )
        .order_by(Notification.created_at)
        .limit(10)
        .with_for_update(skip_locked=True)
    ):
        try:
            send(u.telegram_id, n.message)
            n.delivered = True
        except httpx.HTTPError:
            continue
    db.commit()


@router.post("/webhooks/telegram")
def handle(request: Request, update: dict, db: DB):
    if not telegram or not hmac.compare_digest(
        request.headers.get("x-telegram-bot-api-secret-token", ""), tg_secret
    ):
        raise HTTPException(403)
    return process(update, db)


def process(update, db):
    # Telegram can send non-text events; ignore them without taking down the
    # worker. The webhook is authenticated separately before dispatch.
    if not isinstance(update, dict) or type(update.get("update_id")) is not int:
        return {"ok": True}
    buttons = []
    callback = update.get("callback_query", {})
    if not isinstance(callback, dict):
        return {"ok": True}
    message = callback.get("message", update.get("message", {}))
    if not isinstance(message, dict):
        return {"ok": True}
    chat = message.get("chat", {})
    question = callback.get("data") if callback else message.get("text", "")
    if (
        not isinstance(chat, dict)
        or chat.get("type") != "private"
        or type(chat.get("id")) is not int
        or not isinstance(question, str)
        or not question.strip()
    ):
        return {"ok": True}
    question = question.strip()[:1600]
    sender = callback.get("from", {})
    if callback and (not isinstance(sender, dict) or sender.get("id") != chat["id"]):
        return {"ok": True}
    cid = str(chat["id"])
    seen = "update:" + str(update["update_id"])
    if not cache.set(seen, "1", ex=86400, nx=True):
        return {"ok": True}
    if callback.get("id"):
        # Acknowledge the button promptly, before potentially slow checkout work.
        try:
            httpx.post(
                f"https://api.telegram.org/bot{token}/answerCallbackQuery",
                json={"callback_query_id": callback["id"]},
                timeout=3,
            ).raise_for_status()
        except httpx.HTTPError:
            # An expired UI acknowledgement must not prevent a valid action.
            pass
    user = db.scalar(
        select(User)
        .filter_by(telegram_id=cid, enabled=True, verified=True)
        .with_for_update()
    )
    reply = (
        "Ask about tuition fees, schedules or policies. Type /register to get started."
    )
    registration_reply = None
    if (
        not callback
        and not question.startswith("/start ")
        and (not user or question.lower().split(" ", 1)[0] == "/password")
    ):
        try:
            if user:
                cache.delete("telegram:registration:" + cid)
            registration_reply = demo_registration(db, cid, question, message)
        except HTTPException as exc:
            registration_reply = str(exc.detail)
    if registration_reply is not None:
        reply = registration_reply
        if question.lower() == "/register":
            buttons = guest_buttons(cid)
            if not origin.startswith("https://"):
                reply += "\nOptional website registration/sign-in: " + buttons[0]["url"]
                buttons = []
    elif callback and question.startswith("/link "):
        code = question.split(" ", 1)[1]
        value = cache.get("telegram:accept:" + code)
        reply = "Link expired or unavailable. Request a new link."
        if (
            value
            and value.split("|")[0] == cid
            and cache.getdel("telegram:accept:" + code) == value
        ):
            target = db.get(User, value.split("|")[1], with_for_update=True)
            occupied = db.scalar(select(User.id).filter_by(telegram_id=cid))
            if (
                target
                and target.enabled
                and target.verified
                and target.role == "parent"
                and target.telegram_id in (None, cid)
                and occupied in (None, target.id)
            ):
                target.telegram_id = cid
                target.telegram_linked_at = now()
                transferred = guest.transfer(db, target, "tg:" + cid)
                try:
                    db.commit()
                    cache.delete("telegram:registration:" + cid)
                    reply = "Account linked! Type /resume to continue your tuition selection or register your child."
                    if not transferred:
                        reply = "Account linked! Tell me your child's name, year and preferred subjects to start booking."
                except IntegrityError:
                    db.rollback()
    elif question.startswith("/start "):
        code = question.split(" ", 1)[1]
        uid = cache.getdel("telegram:" + code)
        reply = "Link expired or chat already linked. Check your EduFlow AI settings."
        if uid and (not user or user.id == uid):
            target = db.get(User, uid, with_for_update=True, populate_existing=True)
            if (
                target
                and target.enabled
                and target.verified
                and target.telegram_id in (None, cid)
                and not db.scalar(
                    select(User.id).where(User.telegram_id == cid, User.id != uid)
                )
                and cache.get("latest:" + uid) == code
            ):
                cache.delete("latest:" + uid)
                target.telegram_id = cid
                target.telegram_linked_at = now()
                transferred = guest.transfer(db, target, "tg:" + cid)
                db.commit()
                cache.delete("telegram:registration:" + cid)
                reply = (
                    "Connected. Ask a question about your EduFlow AI sources. "
                    "Only new notifications will be sent here."
                )
                if transferred:
                    reply += " Type /resume to continue your guest tuition selection."
    elif user:
        try:
            if callback and re.fullmatch(r"/paydemo EF-[A-F0-9]{8}", question):
                if user.role != "parent":
                    raise HTTPException(403, "Parent payment only")
                e = payments.simulate(question.split()[1], user, db)
                reply = f"Demo payment received for {e.reference}. Type /receipt {e.reference} to download your PDF."
                send(
                    cid,
                    reply,
                    [
                        {
                            "text": "Download PDF receipt",
                            "callback_data": "/receipt " + e.reference,
                        }
                    ],
                )
                return {"ok": True}
            if question.split()[0].lower() == "/receipt":
                if user.role != "parent":
                    raise HTTPException(403, "Parent receipts only.")
                match = re.fullmatch(
                    r"/receipt(?:\s+(EF-[A-F0-9]{8}))?", question, re.I
                )
                if not match:
                    raise HTTPException(400, "Use /receipt or /receipt EF-12345678.")
                query = (
                    select(Enrolment, Payment)
                    .join(Payment)
                    .where(
                        Enrolment.owner == user.id,
                        Payment.owner == user.id,
                        Enrolment.status.in_(("CONFIRMED", "COMPLETED")),
                        Payment.status == "PAID",
                        Payment.paid_at.is_not(None),
                    )
                )
                if match[1]:
                    query = query.where(Enrolment.reference == match[1].upper())
                row = db.execute(
                    query.order_by(Payment.paid_at.desc(), Enrolment.reference).limit(1)
                ).first()
                if row is None:
                    raise HTTPException(404, "No paid receipt found.")
                enrolment, payment = row
                response = httpx.post(
                    f"https://api.telegram.org/bot{token}/sendDocument",
                    data={"chat_id": cid},
                    files={
                        "document": (
                            enrolment.reference + "-receipt.pdf",
                            render_receipt(enrolment, payment),
                            "application/pdf",
                        )
                    },
                    timeout=10,
                )
                response.raise_for_status()
                return {"ok": True}
            result = assistant.respond(db, user, question, "telegram")
            reply = (
                result["answer"]
                + "\n"
                + "\n".join(
                    f"[{i}] {c['title']}" for i, c in enumerate(result["citations"], 1)
                )
            )
            if result["mode"] == "status":
                reply += "\nType /receipt for your latest paid receipt, or add a booking reference."
            if result.get("confirm"):
                buttons = [
                    {
                        "text": "Confirm / Sahkan",
                        "callback_data": "/confirm " + result["confirm"],
                    },
                    {"text": "Cancel / Batal", "callback_data": "/cancel"},
                ]
            if result.get("reference"):
                link = payments.start(db, user, result["reference"])
                db.commit()
                if link.startswith("/"):
                    reply += "\nDemo payment only: " + origin + link
                    buttons = [
                        {
                            "text": "Simulate payment (demo)",
                            "callback_data": "/paydemo " + result["reference"],
                        }
                    ]
                elif link.startswith("https://"):
                    buttons = [{"text": "Pay / Bayar", "url": link}]
                else:
                    reply += "\n" + link
        except HTTPException as exc:
            db.rollback()
            reply = str(exc.detail)
        except httpx.HTTPError:
            cache.delete(seen)
            raise HTTPException(502, "Telegram delivery failed")
    else:
        try:
            result = guest.consult(db, "tg:" + cid, question)
            reply = result["answer"]
            if question.lower() == "/website":
                result["registration"] = True
                reply = "Open the secure website registration or sign-in form."
            if result.get("registration"):
                if os.getenv("DEMO_MODE") == "true" and question.lower() != "/website":
                    reply += "\nType /register to create a demo parent account directly here, one question at a time."
                reply += "\nAlternatively, use the secure form to create or sign in to an account and link this chat."
            if result.get("registration") or question.lower() in ("/start", "/help"):
                buttons = guest_buttons(cid)
                if not origin.startswith("https://"):
                    reply += (
                        "\nLocal testing only: open this link on the computer hosting EduFlow: "
                        + buttons[0]["url"]
                    )
                    buttons = []
            if result.get("citations"):
                reply += "\n" + "\n".join(
                    f"[{i}] {c['title']}" for i, c in enumerate(result["citations"], 1)
                )
        except HTTPException as exc:
            reply = str(exc.detail)
    try:
        send(cid, reply, buttons)
    except httpx.HTTPError:
        cache.delete(seen)
        raise HTTPException(502, "Telegram delivery failed")
    return {"ok": True}


def poll():
    if not telegram:
        raise SystemExit("Configure Telegram before polling.")
    offset = 0
    while True:
        try:
            response = httpx.get(
                f"https://api.telegram.org/bot{token}/getUpdates",
                params={"offset": offset, "timeout": 25},
                timeout=35,
            )
        except httpx.RequestError:
            time.sleep(3)
            continue
        if response.status_code == 429 or response.status_code >= 500:
            # Back off on provider throttling/outages without logging the
            # request URL, which contains the bot credential.
            time.sleep(30 if response.status_code == 429 else 3)
            continue
        if not response.is_success:
            raise SystemExit(
                "Check bot token and remove the remote webhook before polling."
            )
        try:
            updates = response.json()["result"]
            if not isinstance(updates, list):
                raise ValueError()
        except (ValueError, KeyError, TypeError):
            time.sleep(3)
            continue
        for update in updates:
            if not isinstance(update, dict) or type(update.get("update_id")) is not int:
                continue
            try:
                with Session(engine, expire_on_commit=False) as db:
                    process(update, db)
            except HTTPException as exc:
                if exc.status_code != 502:
                    raise
                # A failed send releases the update deduplication key in
                # process(). Retry without acknowledging this update.
                time.sleep(3)
                break
            offset = update["update_id"] + 1


if __name__ == "__main__":
    poll()
