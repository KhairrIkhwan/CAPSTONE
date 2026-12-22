"""Create checkouts, process idempotent payment events, and enforce receipt access."""

import os
from datetime import timedelta

import stripe
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import select

from .auth import Actor, User, origin
from .db import DB, now
from .models import Enrolment, EnrolmentItem, Payment, PaymentEvent
from .receipts import render_receipt
from .renewals import schedule_payment_test
from .tuition import (
    Parent,
    asdict,
    audit,
    check,
    commit,
    lookup,
    mine,
    notify,
    row,
    stripe_enabled,
)

router = APIRouter(tags=["Payments"])


def processor():
    """Return Stripe's checkout client after checking provider configuration."""
    check(stripe_enabled(), "Stripe sandbox needs test credentials.", 503)
    return stripe.StripeClient(os.environ["STRIPE_SECRET_KEY"]).v1.checkout.sessions


def payment(db, e):
    """Find the payment row associated with an enrolment."""
    return db.scalar(select(Payment).filter_by(enrolment=e.id))


def transition(db, e, p, status, event, *, seed=False):
    """Apply a payment event once and update enrolment, notification, and audit data."""
    if db.scalar(select(PaymentEvent.id).filter_by(event=event)):
        return
    db.add(PaymentEvent(event=event, payment=p.id, kind=status))
    if e.status != "PENDING_PAYMENT":
        return
    e.status = status
    if status == "CONFIRMED":
        p.status = "PAID"
        e.confirmed = p.paid_at = now()
        if e.renewal_of:
            previous = row(db, Enrolment, e.renewal_of, True)
            check(
                previous.status == "CONFIRMED", "Original subscription is unavailable."
            )
            previous.status = "COMPLETED"
            db.add_all(
                EnrolmentItem(enrolment=e.id, slot=c["id"])
                for c in e.snapshot["classes"]
            )
            audit(
                db,
                db.get(User, e.owner),
                previous.reference,
                "Renewed as " + e.reference,
            )
        if not seed:
            schedule_payment_test(db, e)
        message = f"Payment received · RM {e.amount} · Enrolment confirmed"
    else:
        p.status = status
        message = status.replace("_", " ").capitalize() + (
            " · Original classes unchanged" if e.renewal_of else " · Seats released"
        )
    notify(db, e, e.reference + " · " + message, email=not seed)
    audit(db, db.get(User, e.owner), e.reference, message)


def expire(db):
    """Release expired reservations that do not have a hosted checkout session."""
    # A hosted payment can race a local timer. Stripe owns expiry after a session exists.
    pending = (
        select(Enrolment)
        .join(Payment)
        .where(
            Enrolment.status == "PENDING_PAYMENT",
            Enrolment.expires <= now(),
            Payment.checkout.is_(None),
        )
        .with_for_update(skip_locked=True)
    )
    for e in db.scalars(pending):
        transition(db, e, payment(db, e), "EXPIRED", "timeout-" + e.id)
    db.commit()


class Checkout(BaseModel):
    """Identify the pending enrolment for which the parent requests checkout."""

    reference: str


@router.get("/payments/{key}")
def status(key: str, db: DB, user: Actor):
    """Return the caller's payment state without exposing provider checkout data."""
    p = mine(user, row(db, Payment, key))
    return {k: v for k, v in asdict(p).items() if k not in ("checkout", "url")}


@router.get(
    "/enrolments/{ref}/receipt",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
def receipt(ref: str, db: DB, user: Actor):
    """Render a PDF only when the caller owns a settled and confirmed enrolment."""
    e = lookup(db, user, ref)
    p = payment(db, e)
    check(
        p
        and p.status == "PAID"
        and p.paid_at
        and e.status in ("CONFIRMED", "COMPLETED"),
        "Receipt available only after confirmed payment.",
    )
    return Response(
        render_receipt(e, p),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{e.reference}-receipt.pdf"',
            "Cache-Control": "no-store",
        },
    )


def start(db, user, ref):
    """Reuse or create a checkout URL for a pending enrolment."""
    e = lookup(db, user, ref, True)
    check(e.owner == user.id and user.role == "parent", "Parent payment only", 403)
    check(e.status == "PENDING_PAYMENT", "Payment no longer pending.")
    p = payment(db, e)
    if p.url:
        return p.url
    if e.expires <= now():
        transition(db, e, p, "EXPIRED", "timeout-" + e.id)
        commit(db)
        raise HTTPException(409, "Reservation expired")
    if p.channel == "Demo":
        check(os.getenv("DEMO_MODE") == "true", "Simulation disabled", 403)
        return "/?pay=" + e.reference
    try:
        # Stable parameters preserve Stripe idempotency across retries.
        expiry = e.expires + timedelta(minutes=31)
        result = processor().create(
            {
                "mode": "payment",
                "payment_method_types": ["card"],
                "client_reference_id": e.reference,
                "metadata": {"enrolment": e.id},
                "expires_at": int(expiry.timestamp()),
                "line_items": [
                    {
                        "quantity": 1,
                        "price_data": {
                            "currency": "myr",
                            "unit_amount": e.amount * 100,
                            "product_data": {"name": "Tuition · " + e.reference},
                        },
                    }
                ],
                "success_url": origin + "/?success=" + e.reference,
                "cancel_url": origin + "/?pay=" + e.reference,
            },
            options={"idempotency_key": "edu-" + e.id},
        )
    except stripe.StripeError:
        raise HTTPException(502, "Could not open Stripe. Retry from Payments.")
    p.url, p.checkout, e.expires = result.url, result.id, expiry
    check(
        p.url and p.url.startswith("https://checkout.stripe.com/"),
        "Unexpected payment URL",
        502,
    )
    db.flush()
    return p.url


@router.post("/payments/checkout")
def checkout(data: Checkout, user: Parent, db: DB):
    """Persist checkout state and return the payment provider URL."""
    link = start(db, user, data.reference)
    commit(db)
    return {"url": link}


@router.post("/payments/{ref}/simulate")
def simulate(ref: str, user: Parent, db: DB, fail: bool = False):
    """Simulate settlement only for demo enrolments in demo mode."""
    e = lookup(db, user, ref, True)
    p = payment(db, e)
    check(
        os.getenv("DEMO_MODE") == "true"
        and p.channel == "Demo"
        and not stripe_enabled(),
        "Simulation disabled",
        403,
    )
    check(e.status == "PENDING_PAYMENT" and e.expires > now(), "Payment unavailable")
    transition(db, e, p, "PAYMENT_FAILED" if fail else "CONFIRMED", "demo-" + e.id)
    commit(db)
    return e


@router.post("/enrolments/{ref}/cancel")
def cancel(ref: str, user: Parent, db: DB):
    """Cancel a pending reservation and expire any hosted checkout first."""
    e = lookup(db, user, ref, True)
    check(e.status == "PENDING_PAYMENT", "Only pending enrolments can be cancelled.")
    p = payment(db, e)
    if p.checkout:
        try:
            processor().expire(p.checkout)
        except stripe.StripeError:
            raise HTTPException(
                409, "Unable to expire this session. Check payment status."
            )
    transition(db, e, p, "CANCELLED", "cancel-" + e.id)
    commit(db)
    return e


@router.post("/webhooks/stripe")
async def stripe_webhook(request: Request, db: DB):
    """Verify Stripe's signature and reconcile only the matching test checkout."""
    check(stripe_enabled(), "Stripe is not configured", 503)
    try:
        event = stripe.Webhook.construct_event(
            await request.body(),
            request.headers.get("stripe-signature", ""),
            os.environ["STRIPE_WEBHOOK_SECRET"],
        ).to_dict()
    except (ValueError, stripe.SignatureVerificationError):
        raise HTTPException(400, "Invalid Stripe signature")
    kinds = {
        "checkout.session.completed": "CONFIRMED",
        "checkout.session.async_payment_succeeded": "CONFIRMED",
        "checkout.session.expired": "EXPIRED",
        "checkout.session.async_payment_failed": "PAYMENT_FAILED",
    }
    status = kinds.get(event["type"])
    if not status or event["livemode"]:
        return {"ignored": True}
    obj = event["data"]["object"]
    e = db.scalar(
        select(Enrolment)
        .filter_by(reference=obj.get("client_reference_id"))
        .with_for_update()
    )
    if not e:
        return {"ignored": True}
    p = payment(db, e)
    check(
        p.channel == "Stripe"
        and p.checkout
        and obj.get("id") == p.checkout
        and (obj.get("metadata") or {}).get("enrolment") == e.id
        and obj.get("amount_total") == e.amount * 100
        and obj.get("currency") == "myr"
        and obj.get("mode") == "payment",
        "Checkout mismatch",
        400,
    )
    if status == "CONFIRMED" and obj.get("payment_status") != "paid":
        return {"pending": True}
    transition(db, e, p, status, event["id"])
    commit(db)
    return {"ok": True}
