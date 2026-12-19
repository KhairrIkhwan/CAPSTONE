"""Reproducible, offline benchmark for an isolated synthetic EduFlow stack."""

import argparse
import json
import math
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import event, func, select
from sqlalchemy.orm import Session

from app.db import cache, engine
from app.main import app
from app.models import Class, Conversation, Enrolment, Passage, Student
from app.retrieval import provider, retrieve
from app.tuition import catalogue

LEVELS = (1, 5, 10)


def latency(samples):
    """Summarize the sample count and nearest-rank latency percentiles."""
    ordered = sorted(samples)

    def percentile(p):
        """Select one percentile from the sorted timing samples."""
        return round(ordered[math.ceil(len(ordered) * p) - 1], 3)

    return {
        "samples": len(samples),
        "p50_ms": percentile(0.50),
        "p95_ms": percentile(0.95),
        "p99_ms": percentile(0.99),
    }


def catalogue_benchmark():
    """Compare cold and warm catalogue reads, their query counts, and results."""
    cold_times, warm_times, cold_sql, warm_sql = [], [], [], []
    comparable = True
    with engine.connect() as connection, Session(bind=connection) as db:
        statements = 0

        def count_sql(*args):
            """Count SQL statements issued by the current catalogue read."""
            nonlocal statements
            statements += 1

        event.listen(connection, "before_cursor_execute", count_sql)
        try:
            for _ in range(12):
                # Only permitted on the dedicated performance stack.
                cache.incr("catalogue_version")
                pair = []
                for timings, queries in (
                    (cold_times, cold_sql),
                    (warm_times, warm_sql),
                ):
                    statements = 0
                    start = time.perf_counter()
                    data = catalogue(db)
                    timings.append((time.perf_counter() - start) * 1000)
                    queries.append(statements)
                    pair.append(
                        {
                            key: [row["id"] for row in data[key]]
                            for key in ("classes", "plans", "subjects")
                        }
                    )
                comparable &= pair[0] == pair[1]
        finally:
            event.remove(connection, "before_cursor_execute", count_sql)

    return {
        "cold": {**latency(cold_times), "sql_statements": cold_sql},
        "warm": {**latency(warm_times), "sql_statements": warm_sql},
        "same_catalogue_ids": comparable,
        "query_reduction_verified": all(
            cold > warm >= 1 for cold, warm in zip(cold_sql, warm_sql)
        ),
    }


def api_benchmark(client, requests):
    """Measure endpoint latency and success rate at each configured concurrency."""

    def fetch(_):
        """Time one class-catalogue request and record whether its response is valid."""
        start = time.perf_counter()
        response = client.get("/api/v1/classes")
        elapsed = (time.perf_counter() - start) * 1000
        valid = response.status_code == 200 and isinstance(response.json(), list)
        return elapsed, response.status_code, valid

    client.get("/api/v1/classes").raise_for_status()
    results = []
    for concurrency in LEVELS:
        start = time.perf_counter()
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            records = list(pool.map(fetch, range(requests)))
        duration = time.perf_counter() - start
        successful = sum(valid for _, _, valid in records)
        results.append(
            {
                "concurrency": concurrency,
                **latency([ms for ms, _, _ in records]),
                "successful": successful,
                "errors": requests - successful,
                "status_codes": {
                    status: sum(code == status for _, code, _ in records)
                    for status in sorted({code for _, code, _ in records})
                },
                "successful_requests_per_second": round(successful / duration, 2),
            }
        )
    return results


def retrieval_benchmark(db):
    """Measure offline retrieval latency against labelled policy questions."""
    cases = json.loads(Path(__file__).with_name("evaluation.json").read_text())
    queries = [(q, truth[0]) for kind, q, *truth in cases if kind == "policy"]
    timings, hits = [], 0
    for _ in range(3):
        for question, expected in queries:
            start = time.perf_counter()
            result = retrieve(
                {"db": db, "chat": Conversation(id="benchmark"), "question": question}
            )
            timings.append((time.perf_counter() - start) * 1000)
            hits += any(c["title"].startswith(expected) for c in result["citations"])
    return {
        **latency(timings),
        "labelled_prompts": len(queries),
        "relevant_source_hits": hits,
        "retrieval_calls": len(timings),
    }


def main():
    """Validate isolation, run offline benchmarks, and optionally enforce thresholds."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--requests", type=int, default=60, choices=(30, 60, 120))
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if (
        os.getenv("PERFORMANCE_ISOLATED") != "true"
        or os.getenv("DEMO_MODE") != "true"
        or provider != "Local search"
        or any(
            os.getenv(key)
            for key in (
                "OPENAI_API_KEY",
                "LANGFLOW_RUN_URL",
                "STRIPE_SECRET_KEY",
                "TELEGRAM_BOT_TOKEN",
                "SMTP_HOST",
            )
        )
    ):
        raise SystemExit("Use only the isolated offline performance stack.")

    with TestClient(app, headers={"x-eduflow": "1"}) as client, Session(engine) as db:
        client.post("/api/v1/auth/demo").raise_for_status()
        dataset = {
            model.__tablename__: db.scalar(select(func.count()).select_from(model))
            for model in (Class, Student, Enrolment, Passage)
        }
        report = {
            "environment": "offline synthetic demo; in-process HTTP test client",
            "dataset": dataset,
            "catalogue": catalogue_benchmark(),
            "classes_api": api_benchmark(client, args.requests),
            "offline_retrieval": retrieval_benchmark(db),
        }

    print(json.dumps(report, indent=2))
    if args.check:
        cache_report = report["catalogue"]
        rag = report["offline_retrieval"]
        if (
            not cache_report["same_catalogue_ids"]
            or not cache_report["query_reduction_verified"]
            or any(result["errors"] for result in report["classes_api"])
            or rag["relevant_source_hits"] / rag["retrieval_calls"] < 0.85
        ):
            raise SystemExit("Performance correctness checks failed.")


if __name__ == "__main__":
    main()
