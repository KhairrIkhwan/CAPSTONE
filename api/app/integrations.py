import hmac
import os
import secrets
import time

import httpx
from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import select

from . import assistant, payments
from .auth import Actor, User, origin
from .db import DB, Session, cache, engine, now
from .models import Notification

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
    reply = "Open Settings in EduFlow AI to link this private chat."
    if question.startswith("/start "):
        code = question.split(" ", 1)[1]
        uid = cache.getdel("telegram:" + code)
        reply = "Link expired or chat already linked. Check your EduFlow AI settings."
        if uid and (not user or user.id == uid):
            target = db.get(User, uid, with_for_update=True, populate_existing=True)
            if (
                target
                and target.enabled
                and target.verified
                and cache.get("latest:" + uid) == code
            ):
                cache.delete("latest:" + uid)
                target.telegram_id = cid
                target.telegram_linked_at = now()
                db.commit()
                reply = (
                    "Connected. Ask a question about your EduFlow AI sources. "
                    "Only new notifications will be sent here."
                )
    elif user:
        try:
            result = assistant.respond(db, user, question, "telegram")
            reply = (
                result["answer"]
                + "\n"
                + "\n".join(
                    f"[{i}] {c['title']}" for i, c in enumerate(result["citations"], 1)
                )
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
                    link = origin + link
                if link.startswith("https://"):
                    buttons = [{"text": "Pay / Bayar", "url": link}]
                else:
                    reply += "\n" + link
        except HTTPException as exc:
            db.rollback()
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
