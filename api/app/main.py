"""Create the FastAPI app, attach shared middleware, and start background maintenance."""

import asyncio
import json
import logging
import os
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from sqlalchemy import select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware

from . import (
    assistant,
    auth,
    demo,
    guest,
    integrations,
    library,
    mailer,
    operations,
    payments,
    renewals,
    retrieval,
    tuition,
)
from .db import DB, cache, engine

logger = logging.getLogger("uvicorn.error")
demo_enabled = os.getenv("DEMO_MODE") == "true"


@asynccontextmanager
async def lifespan(app):
    """Seed an isolated demo database and run cleanup until application shutdown."""
    with Session(engine) as db:
        if demo_enabled:
            demo.seed(db)
        elif db.scalar(select(auth.User).filter_by(email=demo.identities["admin"])):
            raise RuntimeError(
                "Demo data detected. Use a separate production database."
            )
    cache.ping()
    cache.incr("catalogue_version")
    tasks = [
        asyncio.create_task(maintenance(sweep, 20)),
        asyncio.create_task(maintenance(renewals.sweep, 5)),
    ]
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        engine.dispose()


def sweep():
    """Expire unpaid reservations and deliver queued Telegram notifications."""
    with Session(engine, expire_on_commit=False) as db:
        payments.expire(db)
        integrations.deliver(db)


async def maintenance(job, interval):
    """Run the synchronous maintenance sweep off the event loop at intervals."""
    while True:
        try:
            await asyncio.to_thread(job)
        except Exception:
            logger.exception("Maintenance failed in %s", job.__module__)
        await asyncio.sleep(interval)


app = FastAPI(
    title="EduFlow AI",
    lifespan=lifespan,
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url=None,
)
app.add_middleware(
    SessionMiddleware,
    secret_key=auth.secret,
    session_cookie="oidc_state",
    https_only=auth.secure,
    max_age=600,
)
for module in [
    auth,
    tuition,
    operations,
    payments,
    library,
    integrations,
    assistant,
    guest,
    renewals,
]:
    app.include_router(module.router, prefix="/api/v1")


@app.exception_handler(RedisError)
@app.exception_handler(OperationalError)
async def unavailable(request, exc):
    """Return a retryable service error when Redis or PostgreSQL is unavailable."""
    # Fail closed. In particular, never infer payment state or identity during outages.
    return JSONResponse(
        {"detail": "Storage temporarily unavailable. Please retry."},
        status_code=503,
        headers={"Retry-After": "10"},
    )


@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    """Return field-level validation details without echoing submitted values."""
    # Pydantic validation errors may contain raw submitted values, including
    # credentials or student information. Return only actionable field errors.
    errors = [
        {
            "type": error["type"],
            "loc": error["loc"],
            "msg": "Invalid value" if error["type"] == "value_error" else error["msg"],
        }
        for error in exc.errors()
    ]
    return JSONResponse({"detail": errors}, status_code=422)


def security_headers(response):
    """Prevent browsers and intermediaries from caching sensitive portal data."""
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.middleware("http")
async def protect(request: Request, call_next):
    """Require the app request header for writes and log safe request metadata."""
    if request.method not in (
        "GET",
        "HEAD",
        "OPTIONS",
    ) and not request.url.path.startswith("/api/v1/webhooks/"):
        if request.headers.get("x-eduflow") != "1":
            return security_headers(
                JSONResponse({"detail": "Missing request header"}, status_code=403)
            )
    start = time.perf_counter()
    response = await call_next(request)
    logger.info(
        json.dumps(
            dict(
                method=request.method,
                route=getattr(request.scope.get("route"), "path", "unknown"),
                status=response.status_code,
                ms=round((time.perf_counter() - start) * 1000),
            )
        )
    )
    return security_headers(response)


@app.get("/api/health")
def health(db: DB):
    """Check database and Redis connectivity for container health probes."""
    db.execute(text("SELECT 1"))
    return {"ok": cache.ping()}


@app.get("/api/v1/config")
def config():
    """Expose enabled feature flags so the browser can show available options."""
    return {
        "demo": demo_enabled,
        "mail": mailer.mode(),
        "oidc": auth.oidc_enabled,
        "engine": retrieval.provider,
        "stripe": tuition.stripe_enabled(),
        "telegram": integrations.telegram,
        "telegramUsername": integrations.bot if integrations.telegram else None,
    }


@app.post("/api/v1/auth/demo")
def guest(db: DB, response: Response, role: str = "parent"):
    """Issue a demo session only when demo mode is enabled for this deployment."""
    if not demo_enabled:
        raise HTTPException(404)
    auth.throttle("new-demo", 30)
    if role not in demo.identities:
        raise HTTPException(403)
    return auth.issue(
        db.scalar(select(auth.User).filter_by(email=demo.identities[role])), response
    )
