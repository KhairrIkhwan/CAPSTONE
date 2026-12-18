import hmac
import os
import re
import secrets
import time

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from . import assistant, guest, payments
from .auth import Actor, User, origin, throttle
from .db import DB, Session, cache, engine, now
from .models import Notification
from .receipts import render_receipt
from .tuition import lookup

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
    if callback and question.startswith("/link "):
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
                send(cid, reply)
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
            reply = (
                result["answer"]
                + "\n"
                + "\n".join(
                    f"[{i}] {c['title']}" for i, c in enumerate(result["citations"], 1)
                )
            )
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
            if result.get("registration"):
                reply += "\nUse the secure form to create a parent account or sign in with your email and password. Return here to confirm the link and continue booking."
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
