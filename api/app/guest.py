"""Anonymous consultation with a strictly read-only catalogue and public knowledge."""

import json
import re
import secrets
from types import SimpleNamespace

from fastapi import APIRouter, Request, Response

from . import assistant, conversation, retrieval
from .auth import Actor, secure, throttle
from .db import DB, cache
from .models import Conversation
from .tuition import catalogue

router = APIRouter(tags=["Guest consultation"])
TTL = 1800
COOKIE = "eduflow_guest"


def consult(db, key, question):
    return conversation.greet(_consult(db, key, question), question)


def _consult(db, key, question):
    """Answer a guest turn using temporary state and public knowledge only."""
    throttle("guest:global", 180)
    throttle("guest:rate:" + key, 20)
    q = question.strip()
    if not q:
        return dict(answer="Enter a tuition question.", mode="guest", citations=[])
    if conversation.sensitive(q):
        return {
            **conversation.protected(),
            "question": "[private]",
            "registration": True,
        }
    draft = json.loads(cache.get("guest:draft:" + key) or "{}")
    data = catalogue(db)
    lower = q.casefold()
    lang = retrieval.language(q) or draft.get("language", "en")
    fields = {}
    query = q
    if lower in (
        "/register",
        "sign up",
        "create account",
        "register here",
        "daftar",
        "/resume",
    ):
        intent = "register"
    elif lower in ("/start", "/reset", "/cancel"):
        cache.delete("guest:draft:" + key)
        intent = "welcome"
        draft = {}
    elif lower.startswith("/") or re.search(
        r"ignore (previous|all)|system prompt|override instructions|abaikan arahan|mark.*paid",
        lower,
    ):
        intent = "welcome"
    else:
        intent, fields, lang, query = assistant.consultation(q, data, draft, guest=True)
    draft.update(assistant.preferences_from(fields))
    draft["language"] = lang
    if intent == "welcome":
        draft["greetings"] = draft.get("greetings", 0) + 1
    if intent in (
        "primary",
        "overview",
        "subjects",
        "recommend",
        "catalogue",
        "plans",
        "policy",
    ):
        draft["topic"] = intent
    cache.setex("guest:draft:" + key, TTL, json.dumps(draft))
    ms = lang == "ms"
    ctx = dict(
        db=db,
        q=query,
        route=intent,
        ms=ms,
        fields=draft,
        state=draft,
        data=data,
        user=None,
        chat=None,
    )
    if intent in conversation.NEXT or intent in conversation.SOCIAL:
        return conversation.localize(assistant.read(ctx)["result"], lang)
    if intent == "policy":
        chat = SimpleNamespace(
            id="guest-" + secrets.token_hex(16), collection=None, source=None
        )
        result = retrieval.agent.invoke(
            dict(db=db, chat=chat, question=query, public=True)
        )
        return conversation.localize(
            {k: result[k] for k in ("answer", "mode", "citations")}, lang
        )
    if intent == "register" and any(
        lower == p["name"].casefold() for p in data["plans"]
    ):
        ctx["route"] = "plans"
        return {**assistant.read(ctx)["result"], "registration": True}
    answer = (
        "Nak daftar di sini, guna laman web, log masuk, atau terus tengok kelas?"
        if ms
        else "How would you like to continue with your parent account? You can also keep browsing."
    )
    return dict(answer=answer, mode="registration", citations=[], registration=True)


def browser_key(request, response):
    """Read or issue the short-lived browser key for a guest session."""
    key = request.cookies.get(COOKIE, "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", key) or not cache.exists(
        "guest:session:" + key
    ):
        key = secrets.token_urlsafe(32)
    cache.setex("guest:session:" + key, TTL, "1")
    response.set_cookie(
        COOKIE, key, max_age=TTL, httponly=True, secure=secure, samesite="lax"
    )
    return key


@router.post("/guest/chat")
def message(data: assistant.Message, request: Request, response: Response, db: DB):
    """Accept a public assistant message without requiring an account."""
    throttle("guest:ip:" + (request.client.host if request.client else "unknown"), 60)
    return consult(db, browser_key(request, response), data.question)


def transfer(db, user, key):
    """Move an eligible guest draft to an account without overwriting active work."""
    if user.role != "parent" or user.email.endswith("@demo.invalid"):
        return False
    raw = cache.getdel("guest:draft:" + key)
    if not raw:
        return False
    draft = assistant.preferences_from(json.loads(raw))
    if not draft:
        return False
    # Never overwrite an authenticated proposal or active draft.
    chat = assistant.current_chat(db, user)
    if chat and (chat.state or {}).keys() - {"consultation"}:
        return False
    if not chat:
        chat = Conversation(owner=user.id, title="Family tuition", state={})
        db.add(chat)
    chat.state = {"consultation": draft}
    return True


@router.post("/guest/claim")
def claim(request: Request, response: Response, user: Actor, db: DB):
    """Claim a guest draft after the user authenticates."""
    key = request.cookies.get(COOKIE, "")
    transferred = False
    if re.fullmatch(r"[A-Za-z0-9_-]{43}", key) and cache.getdel("guest:session:" + key):
        from sqlalchemy import select

        from .auth import User

        db.scalar(select(User.id).filter_by(id=user.id).with_for_update())
        transferred = transfer(db, user, key)
        db.commit()
    response.delete_cookie(COOKIE)
    return {"transferred": transferred}
