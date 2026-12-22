"""One calendar month per confirmed enrolment, with opt-in renewal enquiries."""

import calendar
import os
import secrets
import smtplib
from datetime import timedelta, timezone
from typing import Literal

from fastapi import APIRouter
from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session, object_session

from . import mailer
from .auth import User, throttle
from .db import DB, engine, now
from .models import Enrolment, Notification, Plan, RenewalReminder
from .tuition import (
    Input,
    Parent,
    Selection,
    Staff,
    audit,
    check,
    commit,
    create_reservation,
    lookup,
    quote_for,
)
from .tuition import row as get_row

router = APIRouter(tags=["Renewals"])
MYT = timezone(timedelta(hours=8))
LEAD = timedelta(days=7)


def schedule_payment_test(db, e):
    """Queue one demo reminder atomically with the first successful settlement."""
    if (
        os.getenv("DEMO_MODE") == "true"
        and os.getenv("DEMO_PAYMENT_REMINDERS", "true").lower() == "true"
    ):
        db.add(
            RenewalReminder(
                enrolment=e.id, test=True, due=e.confirmed + timedelta(minutes=3)
            )
        )


def period_end(start):
    """Use the same local time next month, clamped to its last day."""
    start = start.astimezone(MYT)
    year = start.year + int(start.month == 12)
    month = start.month % 12 + 1
    day = min(start.day, calendar.monthrange(year, month)[1])
    return start.replace(year=year, month=month, day=day)


def active(e, at):
    return (
        e.status == "CONFIRMED"
        and e.confirmed
        and e.confirmed <= at < period_end(e.term_start or e.confirmed)
    )


def overview(db, enrolments, staff):
    """Only show parents delivered reminders for their own current subscriptions."""
    at = now()
    active_rows = {e.id: e for e in enrolments if active(e, at)}
    rows = db.scalars(
        select(RenewalReminder).where(RenewalReminder.enrolment.in_(active_rows.keys()))
    )
    indexed = {(r.enrolment, r.test): r for r in rows}
    result = []
    for e in active_rows.values():
        end = period_end(e.term_start or e.confirmed)
        for test in (False, True):
            reminder = indexed.get((e.id, test))
            if test and reminder is None:
                continue
            if not staff and (not reminder or not reminder.notified):
                continue
            item = dict(
                reference=e.reference,
                end=end,
                test=test,
                decision=reminder.decision if reminder else None,
            )
            if staff:
                item.update(
                    due=reminder.due if reminder else end - LEAD,
                    notified=reminder.notified if reminder else None,
                    email_status=reminder.email_status if reminder else "scheduled",
                )
            result.append(item)
    return result


def find(db, e, test):
    return db.scalar(
        select(RenewalReminder).filter_by(enrolment=e.id, test=test).with_for_update()
    )


def publish(db, e, row, at):
    end = period_end(e.term_start or e.confirmed)
    prefix = "[TEST] " if row.test else ""
    db.add(
        Notification(
            owner=e.owner,
            reference=e.reference,
            delivered=True,
            message=f"{prefix}{e.reference} · Tuition ends on {end:%d %b %Y}. Continue next month? Reply on Home.",
        )
    )
    row.notified = at
    row.email_status = "queued"
    row.attempts = 0
    row.retry_at = at


@router.post("/renewals/{ref}/notify")
def notify(ref: str, user: Staff, db: DB, test: bool = False):
    """Send a reminder now, or schedule a separate three-minute demo."""
    check(not test or os.getenv("DEMO_MODE") == "true", "Demo only.", 403)
    throttle("renewals:" + user.id, 20)
    e = lookup(db, user, ref, True)
    at = now()
    due = at + timedelta(minutes=3) if test else at
    check(active(e, due), "Choose a current, paid subscription.")
    recipient = db.get(User, e.owner)
    check(
        recipient.enabled and recipient.verified and recipient.role == "parent",
        "Choose an enabled, verified parent.",
    )
    row = find(db, e, test)
    if not row:
        row = RenewalReminder(enrolment=e.id, test=test, due=due)
        db.add(row)
    else:
        check(
            row.notified
            and at - row.notified >= timedelta(minutes=1 if test else 1440),
            "A reminder is already scheduled or was recently sent.",
        )
        check(test or not row.decision, "This parent has already replied.")
        row.due = due
        row.decision = None
        row.notified = row.retry_at = None
        row.email_status = "scheduled"
    if not test:
        publish(db, e, row, at)
    audit(
        db,
        user,
        e.reference,
        "Scheduled test reminder" if test else "Sent renewal reminder",
    )
    commit(db)
    return {"due": due}


@router.post("/renewals/{ref}/reply")
def reply(
    ref: str,
    decision: Literal["continue", "stop"],
    user: Parent,
    db: DB,
    test: bool = False,
):
    """Record intent only. Billing and enrolment require separate confirmation."""
    e = lookup(db, user, ref, True)
    row = find(db, e, test)
    check(active(e, now()) and row and row.notified, "No active reminder.")
    check(
        test or decision != "stop" or not pending(db, e),
        "Cancel the pending renewal in Payments first.",
    )
    row.decision = decision
    row.retry_at = None
    if row.email_status in ("queued", "retrying"):
        row.email_status = "cancelled"
    audit(
        db,
        user,
        e.reference,
        ("Test " if test else "") + "Renewal preference · " + decision,
    )
    commit(db)
    return {"decision": decision}


def enqueue(db, at):
    # Both manual and automatic writers lock the enrolment first. A manual
    # reminder satisfies the automatic reminder for this billing period.
    seen = (
        select(RenewalReminder.id)
        .where(RenewalReminder.enrolment == Enrolment.id, ~RenewalReminder.test)
        .exists()
    )
    candidates = (
        select(Enrolment)
        .where(
            Enrolment.status == "CONFIRMED",
            func.coalesce(Enrolment.term_start, Enrolment.confirmed).between(
                at - timedelta(days=31), at - timedelta(days=28) + LEAD
            ),
            ~seen,
        )
        .with_for_update(skip_locked=True)
    )
    for e in db.scalars(candidates):
        due = period_end(e.term_start or e.confirmed) - LEAD
        if due <= at and active(e, at) and not find(db, e, False):
            row = RenewalReminder(enrolment=e.id, test=False, due=due)
            db.add(row)
            publish(db, e, row, at)
    tests = (
        select(Enrolment)
        .join(RenewalReminder, RenewalReminder.enrolment == Enrolment.id)
        .where(
            RenewalReminder.test,
            RenewalReminder.notified.is_(None),
            RenewalReminder.due <= at,
        )
        .with_for_update(skip_locked=True)
    )
    for e in db.scalars(tests):
        row = find(db, e, True)
        if active(e, at) and os.getenv("DEMO_MODE") == "true":
            publish(db, e, row, at)
        else:
            db.delete(row)
    db.commit()


def deliver(db, at, model=RenewalReminder):
    """Commit portal notices first. Retry transient delivery failures independently."""
    for _ in range(10):
        query = select(model).where(model.retry_at <= at)
        if model is RenewalReminder:
            query = query.where(model.decision.is_(None))
        row = db.scalar(
            query.order_by(model.retry_at).limit(1).with_for_update(skip_locked=True)
        )
        if not row:
            break
        e = db.get(Enrolment, row.enrolment) if model is RenewalReminder else None
        parent = db.get(User, e.owner if e else row.owner)
        row.retry_at = None
        if (
            (e and not active(e, at))
            or not parent.enabled
            or not parent.verified
            or parent.role != "parent"
        ):
            row.email_status = "cancelled"
        else:
            row.attempts += 1
            try:
                row.email_status = (
                    send_email(e, row, parent.email)
                    if e
                    else send_notice(db, row, parent)
                )
            except (OSError, smtplib.SMTPException, ValueError, KeyError):
                row.email_status = "failed"
                if row.attempts < 4:
                    row.retry_at = at + timedelta(minutes=2**row.attempts)
                    row.email_status = "retrying"
        db.commit()


def sweep():
    with Session(engine) as db:
        enqueue(db, now())
        deliver(db, now())
        deliver(db, now(), Notification)


def pending(db, e):
    return db.scalar(
        select(Enrolment).filter_by(renewal_of=e.id, status="PENDING_PAYMENT")
    )


class Continuation(Input):
    plan: str
    amount: int = Field(gt=0)


@router.post("/renewals/{ref}/reserve")
def continue_subscription(ref: str, data: Continuation, user: Parent, db: DB):
    """Hold a new invoice, keeping the paid seat until settlement."""
    db.scalar(select(User.id).filter_by(id=user.id).with_for_update())
    e = lookup(db, user, ref, True)
    existing = pending(db, e)
    if existing:
        check(
            existing.plan == data.plan and existing.amount == data.amount,
            "You have a pending renewal. Open Payments to finish or cancel it first.",
        )
        return existing
    check(active(e, now()), "Subscription unavailable. Please check Enrolments.")
    selection = Selection(
        student=e.student,
        plan=data.plan,
        classes=[c["id"] for c in e.snapshot["classes"]],
    )
    summary = quote_for(db, user, selection, renewing=e)
    check(
        summary["amount"] == data.amount,
        "Plan price changed. Refresh and review the new fee.",
    )
    new = create_reservation(
        db,
        user,
        selection,
        summary,
        "renew-" + secrets.token_hex(16),
        previous=e,
        term_start=period_end(e.term_start or e.confirmed),
    )
    commit(db)
    return new


class Reminder(Input):
    message: str = Field(min_length=1, max_length=500, pattern=r"\S")


@router.post("/parents/{key}/remind")
def remind(key: str, data: Reminder, user: Staff, db: DB):
    """Use the recipient stored on the account for both channels."""
    throttle("manual:" + user.id, 20)
    parent = get_row(db, User, key, True)
    check(
        parent.enabled and parent.verified and parent.role == "parent",
        "Choose an enabled, verified parent.",
    )
    throttle("manual-recipient:" + parent.id, 3)
    n = Notification(
        owner=key,
        message=data.message.strip(),
        delivered=True,
        email_status="queued",
        retry_at=now(),
    )
    db.add(n)
    audit(db, user, None, "Sent parent reminder to " + key)
    commit(db)
    return {"id": n.id}


def send_email(e, row, address):
    db = object_session(e)
    plans = list(
        db.scalars(select(Plan).where(Plan.active).order_by(Plan.price, Plan.name))
    )
    end = period_end(e.term_start or e.confirmed)
    prefix = "[TEST] " if row.test else ""
    body = (
        f"Hi {db.get(User, e.owner).name},\n\n"
        f"{e.snapshot['name']}’s {e.snapshot['plan']} plan ends on {end:%d %B %Y at %H:%M} MYT. "
        "Keep the same weekly classes for another month by choosing an eligible plan and confirming payment.\n\n"
        f"Booking {e.reference}"
    )
    if row.test:
        body += "\nThis is a test reminder. Opening the link only shows the renewal options."
    return mailer.send(
        address,
        prefix + "Continue EduFlow tuition next month?",
        prefix + "Ready for next month?",
        body,
        "Review plans & pay",
        "/?renew=" + e.reference,
        plans,
        e.plan,
    )


def send_notice(db, n, parent):
    if not n.reference:
        return mailer.send(
            parent.email,
            "A reminder from EduFlow",
            "A note from your tuition team",
            f"Hi {parent.name},\n\n{n.message}",
            "Open parent portal",
            "/?inbox=1",
        )
    e = lookup(db, parent, n.reference)
    if "awaiting payment" in n.message and e.status != "PENDING_PAYMENT":
        return "cancelled"
    title = "Payment due" if e.status == "PENDING_PAYMENT" else "Tuition update"
    return mailer.send(
        parent.email,
        f"EduFlow · {title} · {e.reference}",
        title,
        f"Hi {parent.name},\n\n{e.snapshot['name']} · {e.snapshot['plan']}\n{n.message}",
        "Review & pay" if e.status == "PENDING_PAYMENT" else "View booking",
        "/?pay=" + e.reference,
    )
