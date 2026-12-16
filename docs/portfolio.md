# Capstone evidence and remaining validation

## Demonstration

Use the standalone demo to show the parent dashboard, policy citation and multi-step registration. Ask for Adam's Year 5 Mathematics and English classes on Basic in Malay. Review the confirmed fields and change the plan before paying. Inspect the receipt, enrolment state and administrator view. Show a second attempt at an identical confirmation, then explain why the seat check and payment authority live on the server.

[Mobile parent view](mobile.png) · [Parent dashboard](dashboard.png) · [Chat review](chat.png)

## Results from the local build

| Check | Observed result |
| --- | --- |
| Pytest | 17 passing tests including family isolation, final-seat concurrency, refresh rotation, signed Stripe fixtures, duplicate events, failure and expiry, revision, cancellation, Telegram callbacks, expired confirmations, stale terms, publication changes, simulated email verification and service outages |
| Vitest | Two passing tests covering schedule ordering in Malaysia time and interface formatting |
| Playwright | Three passing journeys covering bilingual assistant checkout and admin visibility, manual enrolment and cancellation, and mobile knowledge retrieval |
| Offline intent classification | 24 of 24 labelled examples |
| Field extraction | 16 of 16 fields on four complete requests, covering name, year, subject set and plan |
| Retrieval Recall@5 | 9 of 9 policy prompts retrieved the labelled source |
| Local timing | Across two runs, retrieval p95 was 8.5 and 11.3 ms (9 calls per run). Class-list p95 was 21.2 and 31.2 ms (30 authenticated requests per run). |

Reproduce the last four rows with api/evaluate.py and api/evaluation.json. The microbenchmark uses a local FastAPI test client, PostgreSQL, Redis, a small synthetic corpus and no external model. It uses the nearest-rank percentile. Five guides and up to five candidates make the recall task easy. The examples are regression checks, not independent evidence of production accuracy. The timings exclude the internet, Telegram, Checkout and any generative model. Stripe signatures were computed locally with a test secret. Telegram delivery used a mock. No payment credentials were needed.

## Stakeholder assessment

Obtain permission before collecting observations. With the same anonymized intake cases, measure elapsed registration time, staff minutes, corrections, incomplete records and developer interventions in the current process and in EduFlow. Include incomplete attempts, report sample size and compare medians. Ask parents and administrators separately whether pricing, class selection and payment status are understandable. Record participant consent and sign-off. No company interviews, baseline measurements or time savings are claimed here.

Before an institutional pilot, validate the actual tuition catalogue, guardian fields, seat-hold duration, retention, notifications, billing and refund rules. Test live sandbox delivery, provider outages and unusual bilingual messages with a held-out set. Measure generated answer groundedness, tool selection, token cost, end-to-end completion, latency under load and security results. These remain open alongside cloud provisioning and stakeholder acceptance.

## Phase 13 — Performance and concurrency benchmark

Run the new benchmark from the repository root using a **separate Compose
project**. It creates its own PostgreSQL volume and Redis service, does not
publish a web port, and disables external model, payment and Telegram providers.
The existing local CAPSTONE database and its `.env` file are not modified.

```cmd
docker compose -p eduflow-perf -f compose.yaml -f compose.performance.yaml run --rm --build api sh -c "alembic upgrade head && python performance.py --check"
```

The JSON report includes:

- dataset size (classes, students, enrolments and indexed passages);
- twelve paired cold/warm catalogue requests: p50/p95/p99 durations and actual
  SQL statement counts; seat availability still comes from PostgreSQL;
- 60 authenticated class-list requests at each concurrency level (1, 5 and 10):
  p50/p95/p99, HTTP status counts, errors and achieved successful requests/sec;
- 27 offline policy retrieval calls across nine labelled questions: latency
  percentiles and labelled-source hits.

CI checks query reduction, catalogue identity consistency, successful API
responses and retrieval recall. It does not enforce a machine-specific latency
threshold. The six-parent simultaneous last-seat integration test separately
requires one successful reservation, five conflicts and zero remaining seats.

These are controlled synthetic tests using an in-process HTTP client. Results
depend on hardware, data size and container resources; the run does not measure
external LLM latency, internet traffic or production capacity. Record measured
values rather than substituting estimates.

After collecting the report, stop the dedicated benchmark services:

```cmd
docker compose -p eduflow-perf -f compose.yaml -f compose.performance.yaml down
```

The isolated volume persists for repeat runs. Do not use the benchmark on a
production or shared demo stack.
