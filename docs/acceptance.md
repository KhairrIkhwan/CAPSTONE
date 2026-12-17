# Phase 15 — Final system and acceptance testing

## Scope and status

Baseline: Phase 14 merged in [PR #6](https://github.com/KhairrIkhwan/CAPSTONE/pull/6), commit `86f7b3ddfff72b0e0759c7211ddcfa1224bc113f`. This is developer acceptance of the **standalone synthetic demo**, not tuition-centre approval or production certification. Keep the demo private. No real children, bank payments or credentials should be included in test evidence.

## Requirements traceability and evidence

| ID | Acceptance requirement | Evidence available before Phase 15 | Final verification |
| --- | --- | --- | --- |
| AT-01 | Parent registration, password login, logout and session recovery | Developer screenshots, Phase 14 session tests | New browser password-login journey; complete CI |
| AT-02 | Family isolation and role permissions | Parent/admin/super-admin navigation verified 17 Dec; backend isolation and current-role tests | New browser role-navigation journey; complete CI |
| AT-03 | Eligible class and plan selection, server-calculated price and reservation | Manual and assistant bookings; Phase 14 receipt regression below | Existing API and browser tests |
| AT-04 | Expiry, cancellation, replay and capacity protection | Previous manual cancelled/expired bookings; simulated expiry and final-seat tests | Existing API and browser tests |
| AT-05 | Simulated settlement, consistent enrolment and downloadable PDF | Verified 17 Dec; see transaction below | Existing settlement, receipt and browser tests |
| AT-06 | Bilingual grounded policy answers, unrelated questions, no unauthorized payment | Developer web/Telegram prompts and labelled offline regression set | Existing retrieval, guardrail and evaluation checks |
| AT-07 | Assistant recommendations and reversible drafts | Developer prompts and cross-channel booking; API tests | Existing recommendation, revision and timeout tests |
| AT-08 | Linked Telegram, shared history, notifications and unlinking | Developer live demo 16 Dec, including backlog fix; mocked channel tests | Existing Telegram regression checks (live provider not part of CI) |
| AT-09 | Staff catalogue, knowledge publication and escalation | Integration suite, dashboard visibility; prior demonstration | Existing API and browser tests |
| AT-10 | App health and migration compatibility | Four local services started; Phase 14 API healthy | CI build, health and Alembic checks |
| AT-11 | Catalogue caching and controlled concurrency | [Phase 13 measured benchmark](portfolio.md#phase-13--performance-and-concurrency-benchmark): 180/180 successful HTTP responses, 27/27 labelled retrieval hits | CI performance correctness checks, not production capacity |
| AT-12 | Mobile navigation and policy citations | Existing Chromium mobile journey | Existing browser test |

### Phase 15 final automated result — 18 December 2026 (MYT)

PR #7 was merged after both checks passed on corrected commit `e790cce016a7e50c0c45e53a624bab4329af1e1d`. [Push verification](https://github.com/KhairrIkhwan/CAPSTONE/actions/runs/50159818089) and [pull request verification](https://github.com/KhairrIkhwan/CAPSTONE/actions/runs/50159828825) concluded successfully. The push job recorded 46 backend tests, two frontend unit tests and six browser journeys passed (54 total), as well as successful build, health, migration, offline evaluation and performance steps. The prior run's only failed browser test was a selector matching two alert elements; the corrected test targets the sign-in form.

Status: automated regression gate passed and PR merged (`ca7a0fe08a90e03f8e3803f44a1f6d7ebd871093`). This is evidence of developer/demo acceptance, not external stakeholder or production sign-off. A fresh verification is required for each deployment commit; advisory scan findings still require review.

## Recorded local evidence (17 December 2026, MYT)

Developer screenshots showed sign-out returning to the login screen, access to the demo workspace, an empty separate parent account, and Parent/Admin/Super admin/Parent navigation with Accounts visible only for Super admin. The password entry itself was not independently visible; the new browser journey tests explicit correct and incorrect credentials.

Manual form checkout for synthetic student Tun, Year 4:
- Reference: `EF-743D4217`, Mandarin, Saturday 19:00 MYT, Plus / one month, RM 210.
- Booking initially Pending payment; simulated payment then Paid in Payments and Confirmed in Enrolments.
- Downloaded one-page PDF shows matching reference, student, year, tutor, class, plan, RM 210.00, transaction ID and MYT payment date. It is explicitly marked simulated; no funds collected.

These screenshots substantiate visible state and consistency, not independent backend penetration testing. Phase 14 automated tests cover server permission enforcement and state transitions.

## How to complete the release gate

1. Open the Phase 15 pull request and its **Verify EduFlow** checks. Both push and pull-request runs must pass. Review lint, build, health, migrations, offline evaluation, performance checks, integration, frontend and browser test results. Inspect advisory source/image scan findings; resolve applicable blockers before deploying.
2. Record the commit SHA, run links, test counts and evaluation output from the jobs. Do not count skipped tests as passed. If anything fails, reproduce and fix it before merging.
3. On the existing local demo, run these read-only commands in Windows CMD from the repository root:

   ```cmd
   docker compose ps
   curl -f http://localhost:3001/api/health
   ```

   Expect a successful health response and running services. The CI stack is disposable; do **not** run the mutation-heavy integration suite against your existing local demo database.
4. Use the prior screenshots as local evidence; if desired, confirm password sign-in with the synthetic account you created (not the built-in demo identity) and inspect a paid booking. No additional payment is needed. For a manual run, record date, expected outcome, actual outcome, result and a redacted screenshot.
5. Merge only after checks pass and the developer reviews the remaining limitations. Record final acceptance status: pass/fail/deferred, reviewer, commit and date. No centre sign-off is presumed.

## Deferred / external validation

- A live Stripe **test-mode** checkout and webhook, real email delivery and OIDC provider sign-in have not been independently validated. Simulated fixtures are not evidence of live settlement.
- A held-out evaluation of live model citation groundedness, latency and cost, large-scale network load, backup/restore rehearsal and independent security/privacy assessment remain open.
- Cloud resources, budget approval, actual tuition-centre process integration, stakeholder feedback, institutional submission requirements and field-measured time savings remain open. No production or business acceptance is claimed.

See [operations](operations.md), [capstone report](capstone.md) and [prior results](portfolio.md). The Phase 15 changes are tests and documentation only; application containers do not require rebuilding solely for these changes.
