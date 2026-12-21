"""Connect Telegram chats, process inbound updates, and deliver queued notices."""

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

from . import assistant, conversation, guest, payments
from . import telegram_accounts as accounts
from .auth import Actor, Register, User, hasher, origin, throttle
from .db import DB, Session, cache, engine, now
from .models import Notification, Passage, Source
from .receipts import render_receipt
from .tuition import lookup

router = APIRouter(tags=["Integrations"])
token = os.getenv("TELEGRAM_BOT_TOKEN")
tg_secret = os.getenv("TELEGRAM_WEBHOOK_SECRET", "")
bot = os.getenv("TELEGRAM_USERNAME")
telegram = bool(token and bot and len(tg_secret) >= 16)


@router.post("/telegram")
def link(user: Actor):
    """Return instructions for connecting the signed-in account to Telegram."""
    if not telegram:
        raise HTTPException(503, "Configure the Telegram bot first")
    code = secrets.token_urlsafe(24)
    cache.setex("telegram:" + code, 300, user.id)
    cache.setex("latest:" + user.id, 300, code)
    return {"url": f"https://t.me/{bot}?start={code}"}


class GuestLink(BaseModel):
    """Validate the temporary guest handoff token submitted by a parent."""

    code: str = Field(pattern=r"^[A-Za-z0-9_-]{32}$")


@router.post("/telegram/guest-link")
def guest_link(data: GuestLink, user: Actor):
    """Create an expiring link that a guest must confirm in Telegram."""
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
    """Build Telegram actions for the current guest consultation."""
    code = secrets.token_urlsafe(24)
    cache.setex("telegram:guest:" + code, 900, cid)
    return [
        {"text": "Register / Sign in securely", "url": origin + "/#telegram=" + code}
    ]


@router.delete("/telegram")
def unlink(user: Actor, db: DB):
    """Disconnect Telegram and stop notification delivery for this account."""
    # Serialize connection changes with the notification delivery worker.
    user = db.get(User, user.id, with_for_update=True, populate_existing=True)
    if user.telegram_id:
        cache.delete(
            "telegram:registration:" + user.telegram_id,
            "telegram:switch:" + user.telegram_id,
            "guest:draft:tg:" + user.telegram_id,
        )
    cache.delete("latest:" + user.id)
    user.telegram_id = None
    user.telegram_linked_at = None
    db.commit()
    return {"ok": True}


def send(cid, text, buttons=None):
    """Send a text message and optional inline keyboard to a Telegram chat."""
    body = {"chat_id": cid, "text": text[:4000]}
    if buttons:
        if all(
            b.get("callback_data", "").startswith(("ask:", "subject:")) for b in buttons
        ):
            rows = [buttons[i : i + 2] for i in range(0, len(buttons), 2)]
        elif len(buttons) > 2 or any(
            b.get("callback_data", "").startswith(
                ("cite:", "/register_here", "/create_")
            )
            for b in buttons
        ):
            rows = [[button] for button in buttons]
        else:
            rows = [buttons]
        body["reply_markup"] = {"inline_keyboard": rows}
    response = httpx.post(
        f"https://api.telegram.org/bot{token}/sendMessage", json=body, timeout=10
    )
    response.raise_for_status()


def browse_buttons(result, cid, user):
    """Turn assistant follow-up choices into Telegram callback buttons."""
    buttons = []
    for i, citation in enumerate(result.get("citations", []), 1):
        key = secrets.token_urlsafe(12)
        owner = user.id if user else "guest"
        cache.setex(
            f"telegram:cite:{cid}:{owner}:{key}", guest.TTL, json.dumps(citation)
        )
        buttons.append(
            {
                "text": f"📖 [{i}] {citation['title'][:48]}",
                "callback_data": "cite:" + key,
            }
        )
    for label in result.get("choices", []):
        choice = conversation.picked(label)
        if choice:
            intent, language = choice
            buttons.append({"text": label, "callback_data": f"ask:{language}:{intent}"})
        elif re.fullmatch(r"Y[1-6] · .+", label):
            key = secrets.token_urlsafe(12)
            cache.setex(f"telegram:subject:{cid}:{key}", guest.TTL, label)
            buttons.append({"text": label, "callback_data": "subject:" + key})
    return buttons


def show_citation(db, cid, user, key, callback_id):
    """Resolve a citation callback against a currently published source."""
    owner = user.id if user else "guest"
    raw = cache.get(f"telegram:cite:{cid}:{owner}:{key}")
    text = "This source is no longer available here. Ask the policy question again for a fresh copy."
    if raw:
        citation = json.loads(raw)
        passage = db.scalar(
            select(Passage.body)
            .join(Source, Passage.source == Source.id)
            .where(
                Source.id == citation["source"],
                Source.active,
                Source.scope.in_(("public", "family") if user else ("public",)),
                Passage.body == citation["text"],
            )
        )
        if passage:
            text = passage
    long = len(text.encode("utf-16-le")) > 400
    if callback_id:
        try:
            httpx.post(
                f"https://api.telegram.org/bot{token}/answerCallbackQuery",
                json={
                    "callback_query_id": callback_id,
                    "text": "Opening the full passage below 👇" if long else text,
                    "show_alert": not long,
                },
                timeout=3,
            ).raise_for_status()
            if not long:
                return
        except httpx.HTTPError:
            pass
    send(cid, text)


def demo_registration(db, cid, question, message):
    """Handle local demo registration separately from the AI conversation flow."""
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
    if command in ("/register", "/browse", "/website", "/login_portal"):
        cache.delete(key)
        return {
            "/register": "How would you like to continue?",
            "/browse": "Of course! Which classes would you like to explore?",
            "/website": "Open the secure website to create and link your account.",
            "/login_portal": "Sign in on the website to link your existing parent account.",
        }[command]
    if os.getenv("DEMO_MODE") != "true":
        cache.delete(key)
        return (
            "Use the secure website registration form."
            if is_password or command in ("/register_here", "/login_here")
            else None
        )
    if command == "/login_here":
        throttle("telegram:login-start:" + cid, 10, 300)
        cache.setex(key, 300, json.dumps({"step": "login_email"}))
        return "Sign in here with a demo parent account. Telegram bot chats are not end-to-end encrypted. What is your email address? (/cancel to stop)"
    if command == "/register_here":
        throttle("telegram:register-start:" + cid, 5)
        cache.setex(key, 900, json.dumps({"step": "name"}))
        return (
            "Let's create your demo parent account here. "
            "Use fictional details and a unique disposable test password. "
            "Telegram bot messages are not end-to-end encrypted. "
            "What is your full name? (/cancel to stop, /website for the form)"
        )
    raw = cache.get(key)
    if command == "/cancel":
        cache.delete(key)
        return (
            "Sign-in cancelled."
            if raw and json.loads(raw).get("step", "").startswith("login_")
            else "Registration cancelled."
            if raw
            else None
        )
    if not raw:
        return (
            "Registration expired. Type /register to begin again."
            if is_password or command.startswith(("/create_", "/edit_registration"))
            else None
        )
    throttle("telegram:registration-step:" + cid, 20)
    state = json.loads(raw)
    if state["step"] in ("login_email", "login_password"):
        return accounts.demo_login(db, cid, question, raw, state)
    if command == "/edit_registration":
        cache.setex(key, 900, json.dumps({"step": "name"}))
        return "Let’s update your details. What is your full name?"
    if is_password and state["step"] not in ("password", "confirm_password"):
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
    if state["step"] in ("password", "confirm_password"):
        if not is_password:
            return "Use /password followed by your disposable password, or /cancel."
        password = question.partition(" ")[2]
        if not 8 <= len(password) <= 128:
            state.pop("password_hash", None)
            state["step"] = "password"
            cache.setex(key, 900, json.dumps(state))
            return "Enter an 8–128 character disposable password using /password."
        if state["step"] == "password":
            state.update(step="confirm_password", password_hash=hasher.hash(password))
            cache.setex(key, 900, json.dumps(state))
            return "Repeat the same disposable password using /password to confirm it."
        if not hasher.verify(password, state["password_hash"]):
            state.pop("password_hash")
            state["step"] = "password"
            cache.setex(key, 900, json.dumps(state))
            return "Those passwords didn’t match. Start again with /password."
        state.update(step="review", nonce=secrets.token_hex(12))
        cache.setex(key, 900, json.dumps(state))
        return f"Review your parent account before creating it.\nName: {state['name']}\nEmail: {state['email']}\nPassword: confirmed"
    if command != "/create_" + state.get("nonce", "") or state["step"] != "review":
        return "Review your details, then choose Confirm, Edit or Cancel."
    throttle("telegram:registration-finish:" + cid, 5)
    throttle("register:" + state["email"], 5)
    if not cache.eval(
        "if redis.call('get',KEYS[1]) == ARGV[1] then return redis.call('del',KEYS[1]) else return 0 end",
        1,
        key,
        raw,
    ):
        return "Registration changed or expired. Type /register to begin again."
    user = User(
        name=state["name"].strip(),
        email=state["email"],
        password_hash=state["password_hash"],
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
        return "Account already exists or chat is linked. Use /login to sign in or /register to try again."
    return (
        "Parent account created and Telegram linked! You can sign in to the website with your email and test password. "
        + (
            "Type /resume to continue your tuition selection."
            if transferred
            else "Tell me your child's name, year and subjects to start booking."
        )
    )


def deliver(db):
    """Send queued account notifications and mark successfully delivered items."""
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
    """Authenticate Telegram webhook requests before dispatching updates."""
    if not telegram or not hmac.compare_digest(
        request.headers.get("x-telegram-bot-api-secret-token", ""), tg_secret
    ):
        raise HTTPException(403)
    return process(update, db)


def process(update, db):
    """Handle one Telegram message or callback and preserve state on errors."""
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
    user = db.scalar(
        select(User)
        .filter_by(telegram_id=cid, enabled=True, verified=True)
        .with_for_update()
    )
    review_payment = callback and re.fullmatch(r"/reviewpay (EF-[A-F0-9]{8})", question)
    if review_payment and user and user.role == "parent":
        ref = review_payment[1]
        try:
            booking = lookup(db, user, ref)
            if booking.status != "PENDING_PAYMENT" or booking.expires <= now():
                raise HTTPException(409, "This payment is no longer pending.")
            summary = f"{ref} · {booking.snapshot['plan']} · RM {booking.amount}\nDemo payment only. No money will be charged."
            if callback.get("id"):
                try:
                    httpx.post(
                        f"https://api.telegram.org/bot{token}/answerCallbackQuery",
                        json={
                            "callback_query_id": callback["id"],
                            "show_alert": True,
                            "text": summary,
                        },
                        timeout=3,
                    ).raise_for_status()
                except httpx.HTTPError:
                    pass
            send(
                cid,
                summary,
                [
                    {
                        "text": "Simulate payment (demo)",
                        "callback_data": "/paydemo " + ref,
                    },
                    {"text": "Back to chat", "callback_data": "/back_to_chat"},
                ],
            )
        except HTTPException as exc:
            send(cid, str(exc.detail))
        return {"ok": True}
    if callback.get("id") and not question.startswith("cite:"):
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
    if callback and question.startswith("cite:"):
        try:
            show_citation(db, cid, user, question[5:], callback.get("id"))
        except httpx.HTTPError:
            cache.delete(seen)
            raise HTTPException(502, "Telegram delivery failed")
        return {"ok": True}
    if callback and question.startswith("subject:"):
        label = cache.get(f"telegram:subject:{cid}:{question[8:]}")
        question = label or "Browse subjects"
    if callback and question.startswith("ask:"):
        parts = question.split(":")
        if len(parts) != 3 or parts[2] not in conversation.CHOICES.get(parts[1], {}):
            return {"ok": True}
        question = conversation.CHOICES[parts[1]][parts[2]]
    reply = (
        "Ask about tuition fees, schedules or policies. Type /register to get started."
    )
    key = "telegram:registration:" + cid
    switch_key = "telegram:switch:" + cid
    ms_key = "telegram:account-ms:" + cid
    registering = cache.exists(key)
    original = question
    question = accounts.command_for(question, registering)
    command = question.casefold()
    if not callback and command in ("/register", "/signin"):
        cache.setex(
            ms_key,
            900,
            "1"
            if re.search(r"\b(akaun|nak|saya|log masuk|daftar)\b", original, re.I)
            else "0",
        )
    ms = cache.get(ms_key) == "1"
    if not callback and command == "/start":
        cache.delete(key, switch_key, ms_key)
    if callback and command.startswith("/switch "):
        method = accounts.consume_switch(cid, user, question)
        if not method:
            send(cid, "This request has expired. Choose /register or /login again.")
            return {"ok": True}
        unlink(user, db)
        user = None
        question = command = method
    if command in ("/register", "/signin"):
        cache.delete(key, switch_key)
        send(cid, *accounts.method_prompt(command, ms, user))
        return {"ok": True}
    if command == "/keep" and callback:
        cache.delete(switch_key)
        send(
            cid,
            "Akaun dikekalkan." if ms else "Your account is unchanged.",
            accounts.parent_actions(ms) if user else None,
        )
        return {"ok": True}
    if command in accounts.METHODS and user:
        send(cid, *accounts.switch_prompt(cid, user, command, ms))
        return {"ok": True}
    if not user and command.strip(" .?!") in {
        "/schedule",
        "/bookings",
        "/account",
        "/book",
        "my bookings",
        "my schedule",
        "jadual saya",
        "tempahan saya",
    }:
        send(cid, *accounts.method_prompt("/signin", ms, False))
        return {"ok": True}
    registration_reply = None
    if (
        (
            not callback
            or command in accounts.METHODS
            or command in ("/browse", "/edit_registration", "/cancel")
            or command.startswith("/create_")
        )
        and not question.startswith("/start ")
        and (not user or command.split(" ", 1)[0] == "/password")
    ):
        try:
            if user:
                cache.delete(key)
            registration_reply = demo_registration(db, cid, question, message)
        except HTTPException as exc:
            registration_reply = str(exc.detail)
    if registration_reply is not None:
        reply = registration_reply
        if command in ("/website", "/login_portal") or (
            command in ("/register_here", "/login_here")
            and os.getenv("DEMO_MODE") != "true"
        ):
            mode = (
                "login" if command in ("/login_here", "/login_portal") else "register"
            )
            url = guest_buttons(cid)[0]["url"].replace(
                "/#telegram=", f"/?auth={mode}#telegram="
            )
            label = "Sign in" if mode == "login" else "Register"
            if origin.startswith("https://"):
                if command.endswith("_here"):
                    reply = "Open the secure form inside Telegram, then confirm the link here."
                    buttons = [
                        {"text": label + " in Telegram", "web_app": {"url": url}}
                    ]
                else:
                    buttons = [{"text": label + " on the portal", "url": url}]
            else:
                reply += "\nOpen on the computer running EduFlow:\n" + url
        elif registration_reply.startswith(("Parent account created", "Signed in as")):
            buttons = accounts.parent_actions(ms)
            if "/resume" in reply:
                buttons.insert(
                    0, accounts.button("Continue tuition selection", "/resume")
                )
        elif command == "/browse":
            buttons = browse_buttons(
                {"choices": conversation.choices("welcome", "en")}, cid, None
            )
        else:
            state = json.loads(cache.get("telegram:registration:" + cid) or "{}")
            if state.get("step") == "review":
                buttons = [
                    {
                        "text": "Confirm account creation",
                        "callback_data": "/create_" + state["nonce"],
                    },
                    {"text": "Edit details", "callback_data": "/edit_registration"},
                    {"text": "Cancel", "callback_data": "/cancel"},
                ]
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
                    buttons = accounts.parent_actions(ms)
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
                buttons = accounts.parent_actions(ms)
                reply = (
                    "Connected. Book tuition or check your schedule here. "
                    "Only new notifications will be sent here."
                )
                if transferred:
                    reply += " Type /resume to continue your guest tuition selection."
    elif user:
        try:
            if callback and question == "/back_to_chat":
                send(
                    cid,
                    "Payment is still pending. Ask for payment status to return to checkout.",
                )
                return {"ok": True}
            if command == "/book":
                question = (
                    "Saya nak daftar anak saya"
                    if ms
                    else "I want to register my child for tuition."
                )
            if question.casefold() == "/account":
                send(
                    cid,
                    f"Signed in as {user.name} · {user.email}",
                    [
                        *accounts.parent_actions(ms)[:3],
                        {"text": "My children", "callback_data": "My children"},
                        {
                            "text": "Payment status",
                            "callback_data": "Check payment status",
                        },
                        {"text": "Sign out", "callback_data": "/signout"},
                    ],
                )
                return {"ok": True}
            if question.casefold() == "/signout":
                send(
                    cid,
                    "Disconnect this Telegram chat from your parent account?",
                    [{"text": "Sign out", "callback_data": "/disconnect"}],
                )
                return {"ok": True}
            if callback and question == "/disconnect":
                unlink(user, db)
                send(
                    cid,
                    "Signed out. You can continue browsing here.",
                    accounts.registration_choices(ms),
                )
                return {"ok": True}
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
                        },
                        accounts.button("My schedule", "/schedule"),
                    ],
                )
                return {"ok": True}
            if re.fullmatch(r"/receipt EF-[A-F0-9]{8}", question, re.I):
                enrolment = lookup(db, user, question.split()[1].upper())
                payment = payments.payment(db, enrolment)
                if (
                    user.role != "parent"
                    or enrolment.owner != user.id
                    or enrolment.status not in ("CONFIRMED", "COMPLETED")
                    or not payment
                    or payment.status != "PAID"
                    or not payment.paid_at
                ):
                    raise HTTPException(
                        403, "Receipt available only after confirmed payment."
                    )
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
            reply = result["answer"]
            buttons = browse_buttons(result, cid, user)
            if result["mode"] in ("schedule", "bookings", "account"):
                buttons = accounts.parent_actions(ms)
                if result["mode"] == "bookings":
                    buttons.append(
                        accounts.button(
                            "Status bayaran" if ms else "Payment status",
                            "Semak bayaran saya" if ms else "Check payment status",
                        )
                    )
                # Telegram limits individual messages. Keep entire family lists readable.
                while len(reply) > 4000:
                    end = reply.rfind("\n", 0, 4000)
                    if end <= 0:
                        end = 4000
                    send(cid, reply[:end])
                    reply = reply[end:].lstrip("\n")
            if result["mode"] == "status":
                reply += (
                    "\nFor a paid booking, type /receipt followed by its EF reference."
                )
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
                    buttons = [
                        {
                            "text": "Continue to payment",
                            "callback_data": "/reviewpay " + result["reference"],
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
            if result.get("registration"):
                buttons = accounts.registration_choices(
                    result.get("answer", "").startswith("Nak ")
                )
            else:
                buttons = browse_buttons(result, cid, None)
        except HTTPException as exc:
            reply = str(exc.detail)
    try:
        send(cid, reply, buttons)
    except httpx.HTTPError:
        cache.delete(seen)
        raise HTTPException(502, "Telegram delivery failed")
    return {"ok": True}


def poll():
    """Poll Telegram when webhooks are unavailable and retry transient failures."""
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
