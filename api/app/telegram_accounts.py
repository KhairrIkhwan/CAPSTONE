"""Telegram account menus and private, expiring demo login sessions."""

import json
import os
import re
import secrets

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from . import guest
from .auth import Login, User, authenticate, throttle
from .db import cache, now

METHODS = {"/register_here", "/website", "/login_here", "/login_portal"}


def button(text, action):
    return {"text": text, "callback_data": action}


def registration_choices(ms=False):
    return [
        button(
            "Daftar di Telegram" if ms else "Register here in chat", "/register_here"
        ),
        button("Daftar di portal" if ms else "Register on website", "/website"),
        button("Saya dah ada akaun" if ms else "I already have an account", "/signin"),
        button("Teruskan melihat kelas" if ms else "Continue browsing", "/browse"),
    ]


def login_choices(ms=False):
    return [
        button(
            "Log masuk di Telegram" if ms else "Sign in here in Telegram", "/login_here"
        ),
        button(
            "Log masuk di portal" if ms else "Sign in on the portal", "/login_portal"
        ),
        button("Daftar akaun baharu" if ms else "Create a new account", "/register"),
        button("Teruskan melihat kelas" if ms else "Continue browsing", "/browse"),
    ]


def parent_actions(ms=False):
    return [
        button("Daftar anak" if ms else "Book tuition", "/book"),
        button("Tempahan saya" if ms else "My bookings", "/bookings"),
        button("Jadual saya" if ms else "My schedule", "/schedule"),
        button("Akaun saya" if ms else "My account", "/account"),
    ]


def command_for(question, in_progress):
    """Handle account requests before the tuition assistant, keeping child enrolment distinct."""
    q = question.casefold().strip(" .!?")
    if q in ("/login", "/signin", "/register"):
        return "/signin" if q == "/login" else q
    if in_progress or q.startswith("/"):
        return question
    for ms in (False, True):
        for choice in registration_choices(ms) + login_choices(ms):
            if q == choice["text"].casefold():
                return choice["callback_data"]
    if re.search(
        r"\b(?:don['’]?t have|do not have|belum ada|tak ada) (?:an? )?(?:account|acc|akaun)\b",
        q,
    ):
        return "/register"
    if re.search(
        r"\b(?:log ?in|sign ?in|log masuk|(?:already have|already registered|have|got) (?:an? |my )?(?:account|acc)|(?:dah|sudah) (?:ada|daftar) (?:akaun|acc))\b",
        q,
    ):
        return "/signin"
    if q in {
        "register",
        "daftar",
        "sign up",
        "register here",
        "i want to register",
        "i would like to register",
        "i want to sign up",
        "saya nak daftar",
        "nak daftar",
        "daftar akaun baru",
    } or re.search(
        r"\b(?:sign up|register|create|open|daftar(?:kan)?|buka|buat)\s+(?:(?:an?|my|new|parent|baru)\s+)*(?:account|acc|akaun)\b",
        q,
    ):
        return "/register"
    return question


def method_prompt(command, ms, linked):
    if command == "/signin":
        prompt = "Nak log masuk di mana?" if ms else "Where would you like to sign in?"
        buttons = login_choices(ms)
    else:
        prompt = (
            "Nak daftar akaun ibu bapa di mana?"
            if ms
            else "How would you like to register your parent account?"
        )
        buttons = registration_choices(ms)
    if linked:
        prompt += (
            "\nTelegram ini masih dipautkan ke akaun terdahulu. Sahkan sebelum bertukar akaun."
            if ms
            else "\nThis chat is linked to an earlier account. You’ll be asked before switching."
        )
        buttons[-1] = button(
            "Kekalkan akaun ini" if ms else "Keep current account", "/keep"
        )
    return prompt, buttons


def switch_prompt(cid, user, command, ms):
    nonce = secrets.token_urlsafe(12)
    cache.setex("telegram:switch:" + cid, 300, json.dumps([nonce, user.id, command]))
    return (
        "Putuskan pautan akaun semasa dan teruskan? Tempahan lama kekal dalam akaun asal."
        if ms
        else "Disconnect the current account and continue? Its bookings will stay with that account.",
        [
            button("Ya, tukar akaun" if ms else "Switch account", "/switch " + nonce),
            button("Batal" if ms else "Cancel", "/keep"),
        ],
    )


def consume_switch(cid, user, question):
    key = "telegram:switch:" + cid
    raw = cache.get(key)
    if raw and user:
        nonce, owner, command = json.loads(raw)
        if (
            owner == user.id
            and question == "/switch " + nonce
            and cache.getdel(key) == raw
        ):
            return command
    return None


def demo_login(db, cid, question, raw, state):
    """Keep credentials out of chat history and reuse the web password verifier."""
    key = "telegram:registration:" + cid
    if os.getenv("DEMO_MODE") != "true":
        cache.delete(key)
        return "Use the secure sign-in form."
    if state["step"] == "login_email":
        try:
            email = Login(email=question, password="validation-only").email.lower()
        except ValidationError:
            return "Enter a valid parent email address or /cancel."
        cache.setex(key, 300, json.dumps({"step": "login_password", "email": email}))
        return "Send /password followed by your disposable demo password. Do not send a real password. Use /cancel to stop."
    if not question.lower().startswith("/password "):
        return "Send /password followed by your disposable demo password, or /cancel."
    if not cache.eval(
        "if redis.call('get',KEYS[1]) == ARGV[1] then return redis.call('del',KEYS[1]) else return 0 end",
        1,
        key,
        raw,
    ):
        return "Sign-in expired. Type /login to start again."
    throttle("telegram:login:" + cid, 5, 300)
    try:
        credentials = Login(email=state["email"], password=question.partition(" ")[2])
        parent = authenticate(credentials, db, lock=True)
        if (
            not parent
            or parent.role != "parent"
            or not parent.enabled
            or not parent.verified
            or parent.telegram_id is not None
            or parent.email.endswith("@demo.invalid")
            or db.scalar(select(User.id).filter_by(telegram_id=cid))
        ):
            raise HTTPException(403)
        parent.telegram_id = cid
        parent.telegram_linked_at = now()
        db.flush()
        guest.transfer(db, parent, "tg:" + cid)
        db.commit()
        cache.delete("latest:" + parent.id)
    except (ValidationError, HTTPException, IntegrityError) as exc:
        db.rollback()
        if isinstance(exc, HTTPException) and exc.status_code == 429:
            raise
        return "Could not sign in. Check your credentials and any existing Telegram link. Use /login to try again."
    return f"Signed in as {parent.name}. You can book tuition and check your schedule here."
