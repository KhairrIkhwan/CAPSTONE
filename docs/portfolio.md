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


### Observed local benchmark — 16 December 2026

One developer laptop run on the isolated synthetic stack (Windows host,
Docker Compose; hardware allocation not recorded). Dataset: 36 classes,
20 students, 20 enrolments and 10 indexed passages. The benchmark completed
with its correctness checks enabled.

**Catalogue cache comparison** (12 samples per condition):

| Condition | p50 (ms) | p95 (ms) | p99 (ms) | SQL statements per request |
| --- | ---: | ---: | ---: | ---: |
| Cold cache | 7.745 | 17.024 | 17.024 | 5 |
| Warm cache | 2.427 | 3.946 | 3.946 | 1 |

Warm cache reduced median latency by 68.7%, p95 latency by 76.8% and SQL
statement count by 80%. The catalogue IDs matched. Live occupancy still
requires a PostgreSQL query.

**Authenticated class-list API** (60 requests per concurrency level):

| Concurrent requests | p50 (ms) | p95 (ms) | p99 (ms) | HTTP 200 | Errors | Successful requests/s |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 13.823 | 18.068 | 21.679 | 60 | 0 | 69.36 |
| 5 | 88.413 | 119.732 | 148.809 | 60 | 0 | 54.28 |
| 10 | 142.024 | 195.662 | 211.386 | 60 | 0 | 66.44 |

Across the 180 measured requests, all returned HTTP 200. Latency increased
with concurrency and throughput was not monotonic. This small test does
not identify a bottleneck or establish maximum capacity.

**Offline RAG**: 27 calls across nine labelled prompts returned the
expected source 27 times (100% labelled-source hit rate); p50 3.289 ms,
p95 4.889 ms and p99 8.014 ms. The repeated small set measures retrieval
regression, not general AI answer accuracy or live provider latency.

Source: developer-supplied CMD output from the benchmark command above.
Results are a single local run; do not extrapolate to production or claim
time savings from these measurements.

## Phase 14 — Targeted security and reliability regression checks

The integration suite verifies server-side family isolation, current-role
authorization after permission changes, refresh rotation and logout after
access expiry, private response headers, validation error redaction, signed
payment events, payment state after attempted prompt injection, confirmation
expiry and replay, and concurrent capacity checks. Telegram tests cover
malformed/non-text updates, account unlinking, retry backoff and notification
delivery windows. Run the existing Verify EduFlow workflow for the exact
commit under review; the security scans are advisory and findings require
review. These targeted automated checks do not replace an independent
penetration test, privacy assessment or live-provider validation.

## Phase 15 — Final system and acceptance testing

See the [acceptance checklist and release gate](acceptance.md) for the requirement-to-test mapping, recorded local evidence, final workflow verification and explicit external-validation limits. The historical counts above describe the earlier baseline, not the final suite.
