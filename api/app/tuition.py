"""Shared tuition policy. Public entry points enforce actor scope and never trust client prices."""

import hashlib
import json
import os
import secrets
from datetime import timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from .auth import Actor, User, profile, require
from .db import DB, cache, now
from .models import (
    Audit,
    Class,
    Enrolment,
    EnrolmentItem,
    Notification,
    Payment,
    Plan,
    PlanSubject,
    Student,
    Subject,
    Ticket,
    Turn,
)

router = APIRouter(tags=["Tuition"])
Staff = Annotated[User, Depends(require("admin", "super_admin"))]
Super = Annotated[User, Depends(require("super_admin"))]
Parent = Annotated[User, Depends(require("parent"))]
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=2, max_length=70)
]
ACTIVE = ["PENDING_PAYMENT", "CONFIRMED"]


def stripe_enabled():
    return bool(
        os.getenv("STRIPE_SECRET_KEY", "").startswith("sk_test_")
        and os.getenv("STRIPE_WEBHOOK_SECRET")
    )


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Child(Input):
    name: Name
    year: int = Field(ge=1, le=6)
    owner: str | None = None


class Course(Input):
    name: Name
    malay: Name
    active: bool = True


class Lesson(Input):
    year: int = Field(ge=1, le=6)
    tutor: Name
    subject: str
    day: int = Field(ge=0, le=6)
    start: str = Field(pattern=r"^([01]\d|2[0-2]):[0-5]\d$")
    capacity: int = Field(ge=1, le=500)
    active: bool = True


class Package(Input):
    name: Name
    price: int = Field(ge=2, le=10000)
    limit: int = Field(ge=1, le=12)
    subjects: list[str] = Field(min_length=1, max_length=100)
    active: bool = True


class Selection(Input):
    student: str
    plan: str
    classes: list[str] = Field(min_length=1, max_length=12)


class Booking(Selection):
    quote: str
    request_key: str = Field(min_length=12, max_length=100)


def check(ok, detail, code=409):
    if not ok:
        raise HTTPException(code, detail)


def row(db, model, key, lock=False):
    obj = db.get(
        model, key, with_for_update=True if lock else None, populate_existing=lock
    )
    check(obj, "Record unavailable", 404)
    return obj


def mine(user, obj):
    check(user.role != "parent" or obj.owner == user.id, "Record unavailable", 404)
    return obj


def audit(db, user, ref, description):
    db.add(Audit(actor=user.id, reference=ref, description=description))


def notify(db, e, message):
    db.add(Notification(owner=e.owner, reference=e.reference, message=message))


def commit(db):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A similar record already exists.")


def asdict(obj):
    return {col.name: getattr(obj, col.name) for col in obj.__table__.columns}


def occupancy(db):
    return dict(
        db.execute(
            select(EnrolmentItem.slot, func.count())
            .join(Enrolment)
            .where(Enrolment.status.in_(ACTIVE))
            .group_by(EnrolmentItem.slot)
        ).all()
    )


def catalogue(db, all_rows=False):
    # Versioned keys keep in-flight reads from repopulating an invalidated catalogue.
    key = "tuition:catalogue:" + (cache.get("catalogue_version") or "0")
    raw = cache.get(key)
    if raw:
        data = json.loads(raw)
    else:
        eligible = {}
        for link in db.scalars(select(PlanSubject)):
            eligible.setdefault(link.plan, []).append(link.subject)
        data = {
            "subjects": [
                asdict(x) for x in db.scalars(select(Subject).order_by(Subject.name))
            ],
            "classes": [
                asdict(x)
                for x in db.scalars(
                    select(Class).order_by(Class.day, Class.start, Class.id)
                )
            ],
            "plans": [
                {**asdict(x), "subjects": eligible.get(x.id, [])}
                for x in db.scalars(select(Plan).order_by(Plan.price))
            ],
        }
        cache.setex(key, 120, json.dumps(data, default=str))
    if not all_rows:
        data = {k: [x for x in v if x["active"]] for k, v in data.items()}
        ids = {s["id"] for s in data["subjects"]}
        data["classes"] = [c for c in data["classes"] if c["subject"] in ids]
    counts = occupancy(db)
    for c in data["classes"]:
        c["available"] = c["capacity"] - counts.get(c["id"], 0)
    return data


def store(db, user, model, data, key=None):
    obj = row(db, model, key, True) if key else model()
    values = data.model_dump()
    subjects = values.pop("subjects", None)
    if model == Class:
        row(db, Subject, data.subject)
        if key and occupancy(db).get(key):
            check(
                all(
                    getattr(obj, k) == values[k]
                    for k in ("subject", "year", "day", "start", "tutor")
                ),
                "A booked class cannot be rescheduled. Add a new class.",
            )
            check(
                data.capacity >= occupancy(db)[key], "Capacity is below reserved seats."
            )
    if subjects:
        check(
            data.limit <= len(set(subjects)),
            "Add enough eligible subjects for this plan.",
        )
        for sid in subjects:
            row(db, Subject, sid)
        if key:
            db.execute(delete(PlanSubject).where(PlanSubject.plan == key))
    for k, v in values.items():
        setattr(obj, k, v)
    db.add(obj)
    try:
        db.flush()
    except IntegrityError:
        raise HTTPException(409, "This name or class time already exists.")
    for sid in set(subjects or []):
        db.add(PlanSubject(subject=sid, plan=obj.id))
    audit(
        db,
        user,
        None,
        ("Updated " if key else "Created ") + model.__name__ + " " + obj.id,
    )
    commit(db)
    cache.incr("catalogue_version")
    return asdict(obj)


@router.get("/subjects")
def subjects(db: DB, user: Actor):
    return catalogue(db, user.role != "parent")["subjects"]


@router.get("/classes")
def classes(db: DB, user: Actor):
    return catalogue(db, user.role != "parent")["classes"]


@router.get("/plans")
def plans(db: DB, user: Actor):
    return catalogue(db, user.role != "parent")["plans"]


@router.post("/subjects", status_code=201)
def add_subject(data: Course, user: Staff, db: DB):
    return store(db, user, Subject, data)


@router.post("/classes", status_code=201)
def add_class(data: Lesson, user: Staff, db: DB):
    return store(db, user, Class, data)


@router.post("/plans", status_code=201)
def add_plan(data: Package, user: Staff, db: DB):
    return store(db, user, Plan, data)


@router.patch("/subjects/{key}")
def edit_subject(key: str, data: Course, user: Staff, db: DB):
    return store(db, user, Subject, data, key)


@router.patch("/classes/{key}")
def edit_class(key: str, data: Lesson, user: Staff, db: DB):
    return store(db, user, Class, data, key)


@router.patch("/plans/{key}")
def edit_plan(key: str, data: Package, user: Staff, db: DB):
    return store(db, user, Plan, data, key)


def students_for(db, user):
    q = select(Student).where(Student.active).order_by(Student.name)
    return db.scalars(
        q.where(Student.owner == user.id) if user.role == "parent" else q
    ).all()


@router.get("/students")
def students(user: Actor, db: DB):
    return students_for(db, user)


def child(db, user, data):
    owner = data.owner or user.id
    check(
        user.role != "parent" or user.id == owner,
        "Only your own family profiles are allowed",
        403,
    )
    check(row(db, User, owner).role == "parent", "Select a parent", 422)
    s = Student(name=data.name, year=data.year, owner=owner)
    db.add(s)
    db.flush()
    audit(db, user, None, "Created student " + s.id)
    return s


@router.post("/students", status_code=201)
def add_student(user: Actor, db: DB, data: Child):
    s = child(db, user, data)
    commit(db)
    return s


def booked(db, key):
    return db.scalar(
        select(Enrolment.id)
        .where(Enrolment.student == key, Enrolment.status.in_(ACTIVE))
        .limit(1)
    )


@router.patch("/students/{key}")
def edit_student(key: str, data: Child, user: Actor, db: DB):
    s = mine(user, row(db, Student, key, True))
    check(not data.owner or data.owner == s.owner, "Cannot change parent", 403)
    check(
        s.year == data.year or not booked(db, key),
        "Finish active classes before changing year.",
    )
    s.year, s.name = data.year, data.name
    audit(db, user, None, "Edited student " + key)
    commit(db)
    return s


@router.delete("/students/{key}")
def archive_student(key: str, user: Actor, db: DB):
    s = mine(user, row(db, Student, key, True))
    check(not booked(db, key), "Finish active enrolments before archiving.")
    s.active = False
    audit(db, user, None, "Archived student " + key)
    commit(db)
    return {"ok": True}


def minutes(t):
    return 60 * int(t[:2]) + int(t[3:])


def quote_for(db, user, selection, preview_child=None):
    check(user.role == "parent", "Only parents can book classes.", 403)
    s = preview_child or mine(user, row(db, Student, selection.student, True))
    check(s.active, "Profile archived")
    p = row(db, Plan, selection.plan, True)
    check(
        p.active and len(selection.classes) <= p.limit,
        "Select an active plan that covers your subjects.",
    )
    allowed = set(db.scalars(select(PlanSubject.subject).filter_by(plan=p.id)))
    slots = [row(db, Class, k, True) for k in sorted(set(selection.classes))]
    check(len(slots) == len(selection.classes), "Duplicate class")
    previous = (
        []
        if preview_child
        else list(
            db.scalars(
                select(Class)
                .join(EnrolmentItem, EnrolmentItem.slot == Class.id)
                .join(Enrolment)
                .where(Enrolment.student == s.id, Enrolment.status.in_(ACTIVE))
            )
        )
    )
    counts = occupancy(db)
    details = []
    subjects = {
        sid: row(db, Subject, sid, True) for sid in sorted({c.subject for c in slots})
    }
    for c in slots:
        subject = subjects[c.subject]
        check(
            c.active and subject.active and c.year == s.year and c.subject in allowed,
            "Class year or plan eligibility changed.",
        )
        check(
            c.capacity > counts.get(c.id, 0),
            subject.name + " is full. Choose another time.",
        )
        check(
            not any(v.subject == c.subject for v in previous),
            "This subject is already selected or enrolled.",
        )
        check(
            not any(
                v.day == c.day and abs(minutes(v.start) - minutes(c.start)) < 60
                for v in previous
            ),
            "These weekly classes overlap.",
        )
        previous.append(c)
        details.append(
            dict(id=c.id, name=subject.name, day=c.day, start=c.start, tutor=c.tutor)
        )
    summary = dict(
        name=s.name,
        year=s.year,
        plan=p.name,
        plan_id=p.id,
        amount=p.price,
        classes=details,
    )
    summary["quote"] = hashlib.sha256(
        json.dumps(summary, sort_keys=True).encode()
    ).hexdigest()
    return summary


@router.post("/enrolments/quote")
def quote(data: Selection, user: Parent, db: DB):
    return quote_for(db, user, data)


def reserve(db, user, data):
    db.scalar(select(User.id).filter_by(id=user.id).with_for_update())
    existing = db.scalar(
        select(Enrolment).filter_by(owner=user.id, request_key=data.request_key)
    )
    if existing:
        check(
            existing.snapshot["quote"] == data.quote
            and existing.student == data.student
            and existing.plan == data.plan
            and sorted(data.classes)
            == sorted(c["id"] for c in existing.snapshot["classes"]),
            "Request key already used",
        )
        return existing
    summary = quote_for(db, user, data)
    check(
        data.quote == summary["quote"],
        "Details changed. Please review your selection again.",
    )
    e = Enrolment(
        owner=user.id,
        student=data.student,
        plan=data.plan,
        status="PENDING_PAYMENT",
        reference="EF-" + secrets.token_hex(4).upper(),
        snapshot=summary,
        amount=summary["amount"],
        request_key=data.request_key,
        expires=now() + timedelta(minutes=45),
    )
    db.add(e)
    db.flush()
    db.add_all(EnrolmentItem(enrolment=e.id, slot=k) for k in data.classes)
    channel = (
        "Stripe" if stripe_enabled() or os.getenv("DEMO_MODE") != "true" else "Demo"
    )
    db.add(Payment(owner=user.id, enrolment=e.id, amount=e.amount, channel=channel))
    audit(db, user, e.reference, "Seats reserved")
    notify(db, e, f"{e.reference} · RM {e.amount} awaiting payment")
    return e


@router.post("/enrolments", status_code=201)
def enrol(data: Booking, user: Parent, db: DB):
    e = reserve(db, user, data)
    commit(db)
    return e


def lookup(db, user, ref, lock=False):
    q = select(Enrolment).filter_by(reference=ref.upper())
    if user.role == "parent":
        q = q.filter_by(owner=user.id)
    e = db.scalar(q.with_for_update() if lock else q)
    check(e, "Enrolment unavailable", 404)
    return e


@router.get("/enrolments/{ref}")
def details(ref: str, user: Actor, db: DB):
    return lookup(db, user, ref)


@router.get("/enrolments")
def enrolments(user: Actor, db: DB):
    q = select(Enrolment).order_by(Enrolment.created_at.desc())
    return db.scalars(q.filter_by(owner=user.id) if user.role == "parent" else q).all()


@router.post("/enrolments/{ref}/complete")
def complete(ref: str, user: Staff, db: DB):
    e = lookup(db, user, ref, True)
    check(e.status == "CONFIRMED", "Only paid enrolments can be completed.")
    e.status = "COMPLETED"
    notify(db, e, ref + " · Tuition completed")
    audit(db, user, ref, "Completed tuition")
    commit(db)
    return e


@router.get("/users/me")
def me(user: Actor):
    return profile(user)


class Role(Input):
    role: Literal["admin", "parent"]


@router.patch("/users/{key}")
def role(key: str, data: Role, user: Super, db: DB):
    target = row(db, User, key, True)
    check(
        target.role != "super_admin" and not target.email.endswith("@demo.invalid"),
        "This account is protected.",
    )
    check(
        not db.scalar(select(Student.id).filter_by(owner=key).limit(1)),
        "Family accounts with student records cannot be promoted.",
    )
    target.role = data.role
    audit(db, user, None, "Assigned " + data.role + " to " + key)
    commit(db)
    return profile(target)


@router.post("/notifications/read")
def read(db: DB, user: Actor):
    for n in db.scalars(select(Notification).filter_by(owner=user.id, read=False)):
        n.read = True
    commit(db)
    return {"ok": True}


class Response(Input):
    message: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)
    ]


@router.post("/tickets/{key}")
def respond(key: str, data: Response, db: DB, user: Staff):
    t = row(db, Ticket, key, True)
    check(not t.reply, "Already answered")
    t.reply = data.message
    db.add(Notification(owner=t.owner, message="Tuition support · " + t.reply))
    audit(db, user, None, "Answered ticket " + key)
    commit(db)
    return t


@router.get("/admin/dashboard")
def dashboard(user: Staff, db: DB):
    records = enrolments(user, db)
    return {
        "students": len(students_for(db, user)),
        "confirmed": sum(e.status == "CONFIRMED" for e in records),
        "pending": sum(e.status == "PENDING_PAYMENT" for e in records),
        "revenue": sum(e.amount for e in records if e.confirmed),
    }


@router.get("/workspace")
def workspace(user: Actor, db: DB):
    staff = user.role != "parent"
    notes = db.scalars(
        select(Notification)
        .filter_by(owner=user.id)
        .order_by(Notification.created_at.desc())
        .limit(60)
    ).all()
    pays = select(Payment).order_by(Payment.created_at.desc())
    if not staff:
        pays = pays.filter_by(owner=user.id)
    return {
        **catalogue(db, staff),
        "students": students_for(db, user),
        "enrolments": enrolments(user, db),
        "payments": [
            {k: v for k, v in asdict(x).items() if k not in ("checkout", "url")}
            for x in db.scalars(pays)
        ],
        "notifications": notes,
        "users": [profile(u) for u in db.scalars(select(User).order_by(User.name))]
        if staff
        else [],
        "events": db.scalars(
            select(Audit).order_by(Audit.created_at.desc()).limit(150)
        ).all()
        if staff
        else [],
        "tickets": db.scalars(select(Ticket).order_by(Ticket.created_at.desc())).all()
        if staff
        else [],
        "runs": [
            {
                "mode": t.mode,
                "channel": t.channel,
                "ms": t.latency_ms,
                "created_at": t.created_at,
                "tokens": t.tokens,
                "reference": t.reference,
                "citations": len(t.citations),
            }
            for t in db.scalars(
                select(Turn).order_by(Turn.created_at.desc()).limit(100)
            )
        ]
        if staff
        else [],
    }
