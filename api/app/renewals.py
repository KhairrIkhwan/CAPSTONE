"""One calendar month per confirmed enrolment, with opt-in renewal enquiries."""

import calendar
import os
import smtplib
import ssl
from datetime import timedelta, timezone
from email.message import EmailMessage
from typing import Literal

from fastapi import APIRouter
from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import User, origin, throttle
from .db import DB, engine, now
from .models import Enrolment, Notification, RenewalReminder
from .tuition import Parent, Staff, audit, check, commit, lookup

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
        and e.confirmed <= at < period_end(e.confirmed)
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
        end = period_end(e.confirmed)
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
    end = period_end(e.confirmed)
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
            Enrolment.confirmed.between(
                at - timedelta(days=31), at - timedelta(days=28) + LEAD
            ),
            ~seen,
        )
        .with_for_update(skip_locked=True)
    )
    for e in db.scalars(candidates):
        due = period_end(e.confirmed) - LEAD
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


def send_email(e, row, address):
    host = os.getenv("SMTP_HOST")
    sender = os.getenv("SMTP_FROM")
    if not host or not sender:
        return "not configured"
    local = host == "mailpit" and os.getenv("DEMO_MODE") == "true"
    if not local and address.endswith(".invalid"):
        return "demo address"
    msg = EmailMessage()
    msg["From"], msg["To"] = sender, address
    prefix = "[TEST] " if row.test else ""
    msg["Subject"] = prefix + "Continue EduFlow tuition next month?"
    end = period_end(e.confirmed)
    msg.set_content(
        f"{prefix}Your {e.snapshot['plan']} tuition plan ({e.reference}) ends on {end:%d %B %Y at %H:%M} Malaysia time.\n\n"
        f"Would you like to continue next month? Sign in and choose Continue or Stop on Home.\n{origin}/\n\n"
        "Your reply records a preference only. No automatic payment will be taken."
    )
    with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587")), timeout=8) as mail:
        if not local:
            mail.starttls(context=ssl.create_default_context())
            if os.getenv("SMTP_USER"):
                mail.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        mail.send_message(msg)
    return "sent"


def deliver(db, at):
    """Commit portal notices first. Retry transient delivery failures independently."""
    for _ in range(10):
        row = db.scalar(
            select(RenewalReminder)
            .where(RenewalReminder.retry_at <= at, RenewalReminder.decision.is_(None))
            .order_by(RenewalReminder.retry_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if not row:
            break
        e = db.get(Enrolment, row.enrolment)
        parent = db.get(User, e.owner)
        row.retry_at = None
        if (
            not active(e, at)
            or not parent.enabled
            or not parent.verified
            or parent.role != "parent"
        ):
            row.email_status = "cancelled"
        else:
            row.attempts += 1
            try:
                row.email_status = send_email(e, row, parent.email)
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
