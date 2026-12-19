"""Small deterministic regression set. Run in the API directory on a disposable demo database."""

import json
import math
import os
import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.assistant import extract
from app.db import engine
from app.main import app
from app.models import Conversation
from app.retrieval import provider, retrieve
from app.tuition import catalogue

if os.getenv("DEMO_MODE") != "true" or provider != "Local search":
    raise SystemExit("Use an offline demo instance only.")
cases = json.loads(Path(__file__).with_name("evaluation.json").read_text())
intents = []
fields = []
retrieval = []
queries = []
timings = []
misses = []
with TestClient(app, headers={"x-eduflow": "1"}) as client, Session(engine) as db:
    r = client.post("/api/v1/auth/demo")
    r.raise_for_status()
    data = catalogue(db)
    labels = {x["id"]: x["name"] for k in ("plans", "subjects") for x in data[k]}
    for expected, q, *truth in cases:
        route, info = extract(q, data, {})
        intents.append(route == expected)
        if route != expected:
            misses.append(q)
        if truth and expected == "register":
            name, year, subjects, plan = truth[0]
            fields.extend(
                [
                    info.get("name") == name,
                    info.get("year") == year,
                    {labels[k] for k in info.get("subjects", [])} == set(subjects),
                    labels.get(info.get("plan")) == plan,
                ]
            )
        if expected == "policy":
            start = time.perf_counter()
            result = retrieve(
                {"db": db, "chat": Conversation(id="eval"), "question": q}
            )
            queries.append((time.perf_counter() - start) * 1000)
            retrieval.append(
                any(c["title"].startswith(truth[0]) for c in result["citations"])
            )
    for _ in range(30):
        start = time.perf_counter()
        client.get("/api/v1/classes").raise_for_status()
        timings.append((time.perf_counter() - start) * 1000)


def p95(times):
    """Return the nearest-rank 95th percentile in milliseconds."""
    return round(sorted(times)[math.ceil(0.95 * len(times)) - 1], 1)


print(
    json.dumps(
        {
            "mode": provider,
            "intent": [sum(intents), len(intents)],
            "explicit_fields": [sum(fields), len(fields)],
            "single_relevant_source_recall_at_5": [sum(retrieval), len(retrieval)],
            "retrieval_p95_ms": p95(queries),
            "classes_http_p95_ms": p95(timings),
            "wrong_intents": misses,
        },
        indent=2,
    )
)


if "--check" in sys.argv:
    for name, values, threshold in [
        ("intent classification", intents, 0.90),
        ("field extraction", fields, 0.95),
        ("source recall", retrieval, 0.85),
    ]:
        if not values or sum(values) / len(values) < threshold:
            raise SystemExit(f"Below regression threshold for {name}")
