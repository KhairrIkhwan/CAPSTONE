# Code guide

EduFlow is a tuition portal with a Next.js interface, a FastAPI service, PostgreSQL storage, Redis-backed session and cache state, and optional AI, Stripe, email, and Telegram integrations. Source-file comments explain each module's purpose and the reasoning behind its main steps.

## Request path

1. The browser starts in `web/app/page.tsx`. It loads account, workspace, catalogue, and conversation state and selects the dashboard view.
2. Browser components call `web/lib/data.ts`. Its `api` helper sends requests to `/api/v1`, attaches the app request header, retries once after session refresh, and turns API errors into readable messages.
3. `web/next.config.mjs` forwards `/api/*` requests to the API service. `api/app/main.py` creates the FastAPI app, attaches middleware and routers, and starts maintenance.
4. API routers use `api/app/auth.py` to identify the caller, `api/app/db.py` to provide database sessions and shared storage clients, and `api/app/models.py` for database records.
5. Tuition booking rules live in `api/app/tuition.py`. Payment state transitions and provider callbacks live in `api/app/payments.py`. The assistant graph is in `api/app/assistant.py`, with intent handling in `api/app/conversation.py` and document search in `api/app/retrieval.py`.

## File map

| Area | Files | Purpose |
| --- | --- | --- |
| Browser entry and shared data | `web/app/page.tsx`, `web/app/chat/page.tsx`, `web/app/layout.tsx`, `web/lib/data.ts`, `web/lib/utils.ts` | Portal initialization, public chat, browser/API types, and shared helpers. |
| Browser features | `web/components/account.tsx`, `guest.tsx`, `assistant.tsx`, `dashboard.tsx`, `catalogue.tsx`, `forms.tsx`, `art.tsx`, `web/components/ui/*` | Login, guest consultation, signed-in chat, dashboards, booking forms, and reusable controls. |
| Styling | `web/app/globals.css` | Global theme, component styles, and responsive layouts. |
| API application | `api/app/main.py`, `auth.py`, `db.py`, `models.py`, `tuition.py`, `payments.py` | App setup, identity, persistence, records, enrolment rules, and payment handling. |
| AI and knowledge | `api/app/assistant.py`, `conversation.py`, `retrieval.py`, `library.py`, `guest.py` | Shared chat flow, language and intent interpretation, source indexing/search, knowledge management, and anonymous consultation. |
| External services | `api/app/integrations.py`, `api/app/receipts.py` | Telegram notifications and chat, plus PDF receipts for settled payments. |
| Data lifecycle | `api/migrations/versions/*`, `api/migrations/env.py`, `db.sql` | Schema upgrades and a read-only SQL listing of application tables. |
| Verification | `api/tests/test_tuition.py`, `api/evaluate.py`, `api/performance.py`, `web/lib/data.test.ts`, `web/e2e/tuition.spec.ts` | API tests, retrieval evaluation, isolated performance checks, utility tests, and browser journeys. |
| Local runtime and delivery | `compose*.yaml`, `api/Dockerfile`, `web/Dockerfile`, `.github/workflows/*`, `setup.py` | Local service wiring, container builds, CI and deployment jobs, and local environment creation. |
| Runtime settings and manifests | `.env.example`, `api/requirements.in`, `api/alembic.ini`, `api/pyproject.toml`, `web/tsconfig.json`, `web/package.json`, `web/components.json`, and the JSON files under `api/`, `docs/`, and `ai-prototypes/` | Optional provider settings, dependencies, migration and lint configuration, TypeScript/build settings, UI generator settings, evaluation prompts, and integration data. |
| Presentation source | `docs/presentation.html`, `web/app/icon.svg` | Slide navigation and responsive/print styling, plus the browser tab icon. |

JSON manifests keep strict JSON syntax. Their purpose and place in the project are listed here, while files that support comments use source comments next to the relevant settings.

## Booking and payment flow

The browser requests a quote before booking. The API checks the student, class slots, and plan, then reserves seats in a transaction and returns an enrolment reference. Payment checkout creates a stable provider session. A verified webhook records each event once and updates the enrolment. The receipt endpoint checks ownership and settled payment before rendering the PDF. See `api/app/tuition.py`, `api/app/payments.py`, and `api/app/receipts.py`.

## Assistant flow

Web and Telegram use the same persisted assistant. It classifies each turn, answers read-only questions from the catalogue or published knowledge, and changes enrolments only after explicit confirmation. Guest consultations use a separate temporary key and can transfer a draft after account creation. See `api/app/assistant.py`, `api/app/conversation.py`, `api/app/retrieval.py`, `api/app/guest.py`, and `api/app/integrations.py`.

## Runtime and checks

`compose.yaml` starts PostgreSQL, Redis, the API, and the web app. The API container applies Alembic migrations on startup. The workflows under `.github/workflows` show lint, build, integration, browser, security-scan, and release checks. `docs/guide.md` and `docs/operations.md` cover user and operator procedures.
