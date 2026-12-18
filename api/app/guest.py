"""Anonymous consultation with a strictly read-only catalogue and public knowledge."""

import json
import re
import secrets
from types import SimpleNamespace

from fastapi import APIRouter, Request, Response

from . import assistant, retrieval
from .auth import Actor, secure, throttle
from .db import DB, cache
from .models import Conversation
from .tuition import catalogue

router = APIRouter(tags=["Guest consultation"])
TTL = 1800
COOKIE = "eduflow_guest"


def consult(db, key, question):
    throttle("guest:global", 180)
    throttle("guest:rate:" + key, 20)
    q = question.strip()
    if not q:
        return dict(answer="Enter a tuition question.", mode="guest", citations=[])
    if re.search(r"\b(password|kata laluan)\s*[:=]", q, re.I):
        return dict(
            answer="Do not send passwords in chat. Use the secure account form.",
            mode="registration",
            citations=[],
            registration=True,
        )
    draft = json.loads(cache.get("guest:draft:" + key) or "{}")
    ms = retrieval.language(q) == "ms"
    data = catalogue(db)
    # Do not pass anonymous registration text to the extraction LLM.
    intent, fields = assistant.extract(q, data, draft, use_model=False)
    if re.search(
        r"\b(ignore (previous|all)|system prompt|override instructions|abaikan arahan|mark.*paid)\b",
        q,
        re.I,
    ) or q.startswith("/confirm"):
        intent = "help"
    # Follow-up questions reuse only anonymous tuition preferences, not names
    # or other personal data. Explicit plan choices remain draft-only.
    if intent == "policy" and not re.search(
        r"\b(refund|policy|policies|polisi|absence|missed|tidak hadir|bayaran balik)\b",
        q,
        re.I,
    ):
        if re.search(
            r"\b(how much|berapa harga|berapa sebulan|monthly cost)\b", q, re.I
        ):
            intent = "recommend" if draft.get("subjects") else "plans"
        elif re.search(
            r"\b(what time|what day|when are|pukul berapa|hari apa)\b", q, re.I
        ):
            intent = "catalogue"
    if q.lower() in (
        "/register",
        "sign up",
        "create account",
        "register here",
        "daftar",
        "/resume",
    ):
        intent = "register"
    if q.lower() in ("/start", "/help", "help", "hi", "hello", "hai"):
        intent = "help"
    if q.lower() in ("/cancel", "/reset"):
        cache.delete("guest:draft:" + key)
        intent = "help"
        draft = {}
    ctx = dict(db=db, q=q, route=intent, ms=ms, fields=fields, state=draft, data=data)
    # Only non-identifying preferences cross the authentication boundary.
    if intent in ("register", "recommend", "catalogue", "plans"):
        draft.update(
            {k: v for k, v in fields.items() if k in ("year", "subjects", "plan")}
        )
        if draft:
            cache.setex("guest:draft:" + key, TTL, json.dumps(draft))
    if intent == "recommend":
        result = assistant.recommendation(ctx)["result"]
        result["answer"] = (
            result["answer"]
            .replace(
                "Use /resume to continue your draft.",
                "Type /register when ready to enrol.",
            )
            .replace(
                "Guna /resume untuk sambung draf.", "Taip /register apabila bersedia."
            )
        )
        return result
    if intent in ("plans", "catalogue"):
        if intent == "catalogue":
            ctx["fields"] = {
                k: fields.get(k) or draft[k]
                for k in ("year", "subjects")
                if fields.get(k) or k in draft
            }
        # The shared read node needs no identity for these two branches.
        ctx.update(user=None, chat=None)
        return assistant.read(ctx)["result"]
    if intent == "policy":
        # A transient conversation never queries another user's history.
        chat = SimpleNamespace(
            id="guest-" + secrets.token_hex(16), collection=None, source=None
        )
        result = retrieval.agent.invoke(dict(db=db, chat=chat, question=q, public=True))
        if result["citations"]:
            return {k: result[k] for k in ("answer", "mode", "citations")}
    if intent in ("register", "status", "profiles", "support"):
        answer = (
            "Create or sign in to a parent account to continue securely. "
            "Do not send passwords or student details in chat."
        )
        if ms:
            answer = "Daftar atau log masuk akaun ibu bapa untuk meneruskan. Jangan hantar kata laluan atau butiran anak dalam chat."
        return dict(answer=answer, mode="registration", citations=[], registration=True)
    return dict(
        answer=(
            "Tanya tentang yuran, jadual, subjek atau polisi tuisyen. Taip /register apabila bersedia."
            if ms
            else "Ask about monthly fees, class schedules, subjects or tuition policies. Type /register when ready."
        ),
        mode="guest",
        citations=[],
    )


def browser_key(request, response):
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
    throttle("guest:ip:" + (request.client.host if request.client else "unknown"), 60)
    return consult(db, browser_key(request, response), data.question)


def transfer(db, user, key):
    if user.role != "parent" or user.email.endswith("@demo.invalid"):
        return False
    raw = cache.getdel("guest:draft:" + key)
    if not raw:
        return False
    draft = json.loads(raw)
    # Never overwrite an authenticated proposal or active draft.
    chat = assistant.current_chat(db, user)
    if chat and chat.state:
        return False
    if not chat:
        chat = Conversation(owner=user.id, title="Family tuition", state={})
        db.add(chat)
    chat.state = draft
    return True


@router.post("/guest/claim")
def claim(request: Request, response: Response, user: Actor, db: DB):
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
