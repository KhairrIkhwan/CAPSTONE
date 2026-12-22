"""Staff notes, account access, and super-admin-only diagnostics."""

import os
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Query
from pydantic import EmailStr, Field
from sqlalchemy import select

from .auth import User, hasher, profile, throttle
from .db import DB
from .models import Conversation, ModelRate, Student, Turn
from .renewals import MYT, period_end
from .tuition import Input, Name, Staff, Super, audit, check, commit, lookup, row

router = APIRouter(tags=["Operations"])
Role = Literal["parent", "admin"]


class Account(Input):
    name: Name
    email: EmailStr
    role: Role
    password: str = Field(min_length=8, max_length=128)


@router.post("/users", status_code=201)
def create_account(data: Account, user: Super, db: DB):
    throttle("accounts:" + user.id, 10)
    target = User(
        name=data.name,
        email=data.email.lower(),
        role=data.role,
        verified=True,
        password_hash=hasher.hash(data.password),
    )
    check(
        not db.scalar(select(User.id).filter_by(email=target.email)),
        "Email already registered.",
    )
    db.add(target)
    audit(db, user, None, "Created " + target.role + " account · " + target.email)
    commit(db)
    return profile(target)


class Edit(Input):
    name: Name | None = None
    role: Role | None = None
    enabled: bool | None = None


@router.patch("/users/{key}")
def update_account(key: str, data: Edit, user: Super, db: DB):
    target = row(db, User, key, True)
    check(
        target.role != "super_admin" and not target.email.endswith("@demo.invalid"),
        "This account is protected.",
    )
    if data.role and target.role != data.role:
        check(
            not db.scalar(select(Student.id).filter_by(owner=key).limit(1)),
            "Family accounts with student records cannot be promoted.",
        )
        target.role = data.role
        audit(db, user, None, "Assigned " + data.role + " to " + key)
    if data.name and data.name != target.name:
        target.name = data.name
        audit(db, user, None, "Edited account · " + key)
    if data.enabled is not None and data.enabled != target.enabled:
        target.enabled = data.enabled
        audit(
            db,
            user,
            None,
            ("Restored" if target.enabled else "Removed") + " access · " + key,
        )
    commit(db)
    return profile(target)


class Comment(Input):
    message: str = Field(min_length=1, max_length=280, pattern=r"\S")
    reference: str = Field(default="", max_length=30)


@router.post("/activity/notes", status_code=201)
def staff_note(data: Comment, user: Staff, db: DB):
    throttle("notes:" + user.id, 30)
    ref = data.reference.strip()
    audit(
        db,
        user,
        lookup(db, user, ref).reference if ref else None,
        "Staff note · " + data.message.strip(),
    )
    commit(db)
    return {"ok": True}


class Rate(Input):
    model: str = Field(min_length=1, max_length=160, pattern=r"\S")
    prompt: float = Field(ge=0, le=100000)
    cached: float = Field(ge=0, le=100000)
    output: float = Field(ge=0, le=100000)


@router.post("/activity/rates")
def rate(data: Rate, user: Super, db: DB):
    record = db.scalar(select(ModelRate).filter_by(model=data.model).with_for_update())
    if not record:
        record = ModelRate(model=data.model)
        db.add(record)
    record.prompt, record.cached, record.output = data.prompt, data.cached, data.output
    audit(db, user, None, "Updated reporting rates · " + data.model)
    commit(db)
    return {"ok": True}


@router.get("/activity/usage")
def usage(user: Super, db: DB, month: str = Query(pattern=r"^20\d\d-(0[1-9]|1[0-2])$")):
    """Sum all signed-in turns for the selected MYT month. Never return chat content."""
    start = datetime.strptime(month, "%Y-%m").replace(tzinfo=MYT)
    rates = {r.model: r for r in db.scalars(select(ModelRate))}
    models = {os.getenv("OPENAI_MODEL") or "gpt-4.1-mini", *rates}
    query = (
        select(
            Turn.created_at,
            Turn.mode,
            Turn.channel,
            Turn.latency_ms,
            Turn.tokens,
            Turn.usage,
            Turn.reference,
            Conversation.owner,
        )
        .join(Conversation, Turn.conversation == Conversation.id)
        .where(Turn.created_at >= start, Turn.created_at < period_end(start))
        .order_by(Turn.created_at.desc())
    )
    total = tokens = turns = unpriced = metered = priced = 0
    runs = []
    for t in db.execute(query):
        turns += 1
        tokens += t.tokens
        cost = 0.0
        known = bool(t.usage)
        if known:
            metered += 1
        for model, counts in (t.usage or {}).items():
            models.add(model)
            r = rates.get(model)
            if not r:
                known = False
                continue
            cost += (
                (counts["prompt"] - counts["cached"]) * r.prompt
                + counts["cached"] * r.cached
                + counts["output"] * r.output
            ) / 1_000_000
        if known:
            priced += 1
            total += cost
        elif t.tokens:
            unpriced += 1
        if len(runs) < 100:
            runs.append(
                dict(
                    owner=t.owner,
                    channel=t.channel,
                    mode=t.mode,
                    ms=t.latency_ms,
                    created_at=t.created_at,
                    reference=t.reference,
                    tokens=t.tokens,
                    usage=t.usage,
                    cost=cost if known else None,
                )
            )
    return dict(
        runs=runs,
        turns=turns,
        tokens=tokens,
        unpriced=unpriced,
        metered=metered,
        priced=priced,
        total=total,
        models=sorted(models),
        rates=list(rates.values()),
    )
