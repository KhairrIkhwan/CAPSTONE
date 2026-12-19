# EduFlow AI

**AI-Powered Student Enrolment and Business Process Automation System Using Agentic AI and RAG**

EduFlow replaces manual tuition intake over messaging with a family portal and a shared English and Malay assistant. A parent can register several children, check live classes, choose a monthly package, review the server-calculated total and pay. A successful payment confirms the enrolment, updates the administrator's dashboard and notifies the family.

[Capstone report](docs/capstone.md) · [User guide](docs/guide.md) · [Watch the 44-second demo](docs/tuition-demo.webm) · [Administrator view](docs/admin.png) · [Testing and limitations](docs/portfolio.md) · [Final acceptance checklist](docs/acceptance.md)

![Parent portal with weekly lessons, children and payment records](docs/dashboard.png)

## Run locally

Local Docker Compose is the selected CAPSTONE deployment. [Deployment instructions and acceptance](docs/deployment.md). Azure hosting is deferred.

Install Python 3 and Docker Compose v2. From a fresh clone run

```sh
python3 setup.py
docker compose up --build --wait
```

Open [the family portal](http://localhost:3001), [Swagger UI](http://localhost:3001/api/docs) or [the health check](http://localhost:3001/api/health). The web port is bound to IPv4 loopback for same-laptop demonstrations. Stop the stack with `docker compose stop`. The database volume persists. The setup script creates random local secrets and leaves existing configuration alone.

**The default demo is a shared fictional workspace.** Anyone with access can switch roles. Keep it private, use synthetic information and never reuse a demo database for real families. With no provider keys, the bilingual rules, local pgvector search and payment simulator run offline. Demo payments do not contact Stripe. Live Stripe credentials are unsupported.

## Try the capstone scenario

1. Open **AI assistant** from the parent portal. Send “Saya nak daftar Adam, Darjah 5, Matematik dan English, pakej Basic.”
2. Check Adam’s year, the Monday and Tuesday classes and the RM120 total. Change the plan or use /cancel to discard the draft. Confirm booking to create the child profile and hold seats for payment.
3. Choose **Continue to payment**. In the offline demo select **Simulate payment**. With Stripe test credentials the button opens hosted Checkout. Only a verified signed paid event settles Stripe bookings.
4. Inspect Notifications, Schedule and Payments. Open the payment to download a receipt. Use **Demo workspace → Admin** to see the same booking and occupancy. Admins manage the catalogue, support tickets and published sources. Super admins can also assign administrative access to eligible accounts.
5. For manual enrolment, open **My children**, add a child and select **Enrol in classes**. For a cited answer ask “What is the refund policy?” Type /support followed by a question to reach the centre.

![Bilingual enrolment confirmation](docs/chat.png)

## Present the project

Open [the eight-slide presentation](docs/presentation.html) in a browser from a local checkout, keeping the images and video in the same directory. Navigate with the arrow keys. You can also serve the slides from the project root with `python3 -m http.server 8080 --bind 127.0.0.1 --directory docs` and visit [the slides](http://127.0.0.1:8080/presentation.html).

## Engineering

For a file map and walkthrough of the main request, booking, payment, and assistant flows, see the [code guide](docs/code-guide.md).

| Component | Implementation |
| --- | --- |
| Portal | Next.js, React, TypeScript, Tailwind CSS and shadcn-style Radix components |
| API | FastAPI modular monolith, Pydantic, SQLAlchemy, Alembic, PostgreSQL and Redis |
| Agent | Shared LangGraph decision graph, durable conversation state, LangChain, optional OpenAI and Langflow |
| Knowledge | Published PDF, Markdown and text guides, pgvector similarity, citations and staff escalation |
| Identity | Parent, admin and super admin permissions, Argon2, rotating sessions, email verification and optional OIDC |
| Channels | Web and linked private Telegram chats, polling or webhook |
| Payments | Stripe sandbox, signed events, idempotent state changes, seat reservations and expiry |
| Delivery | Docker Compose, GitHub Actions and an optional Azure Container Apps deployment workflow |

- [Langflow prototype](ai-prototypes/langflow/README.md)
- [Architecture, data model and assumptions](docs/architecture.md)
- [Operations and external integrations](docs/operations.md)
- [Testing, portfolio evidence and limitations](docs/portfolio.md)
- [Postman collection](docs/EduFlow.postman_collection.json)

## Verification

Use a disposable demo database without external keys. Tests create synthetic records and modify the sample catalogue.

```sh
docker compose run --rm --no-deps -v "$PWD/api/tests:/app/tests:ro" api python -m pytest -q -p no:cacheprovider
docker compose exec api alembic check
docker compose exec api python evaluate.py
cd web
npm ci
npm run check
npm test
npx playwright install chromium
npm run e2e
```

The application is a standalone capstone implementation. Company integration, real operating policies, provider validation, institutional privacy review and production deployment require separate approval and configuration.


## Guest consultation and conversational onboarding

Share `http://localhost:3001/chat` for local demonstrations (or `PUBLIC_URL/chat` when hosted). The dedicated public page is accessible even in a browser with an existing portal session. The signed-out homepage also opens the public assistant. Ask about current plans, classes and public policies, then choose Register here or type /register to answer one question at a time: full name, email, then a masked password. The credentials go straight to the existing account endpoint, not the AI or chat history. Website registration and sign-in remain optional alternatives. Existing demo users must explicitly choose Open demo workspace. After sign-in, the assistant can resume guest year, subject and plan preferences using /resume; guest names, credentials and bookings are never persisted in guest drafts. Follow-up questions such as "What time?" and "How much per month?" reuse the selected subjects and year. Guest preferences expire after 30 minutes and never overwrite an existing signed-in draft.

In Telegram, open the configured bot without prior linking. Ask about tuition, then type /register. In local DEMO_MODE, the bot requests a fictional name, email, and a disposable test password using /password followed by the password. It attempts to delete the credential message before creating the account; if deletion fails, it does not create the account. Credentials are not sent to the AI or stored in chat history; only the existing password hash is persisted. Telegram bot messages are not end-to-end encrypted, and deletion does not guarantee that the provider or a device never retained the message. Never use real or reused passwords; direct Telegram password registration is disabled outside demo mode. After creation, the chat is linked automatically and /resume continues the selection. Type /cancel to stop or /website to use the existing secure form instead.

For the secure form alternative (required for non-demo Telegram registration), the bot sends a 15-minute registration/sign-in link. Complete the form (email is the account's login identifier), verify the email outside demo mode, then choose the intended signed-in parent account on the website and confirm the link in the original private Telegram chat within five minutes. Use /resume or register a child, review the generated quote, confirm within five minutes, and select checkout. Demo mode offers an explicit simulated-payment button; Stripe test mode uses hosted checkout. After confirmed payment, type /receipt EF-XXXXXXXX with your own booking reference to receive the PDF. Never enter payment-card details or real/reused passwords in Telegram chat.

Use an HTTPS PUBLIC_URL accessible by the customer's device for Telegram registration and Stripe. For local-only development, paste the bot's local link into a browser on the computer hosting EduFlow. Email verification requires SMTP, and must complete in the same browser (or sign in again in the original browser). Existing webhook or polling configuration remains required.

Public RAG is opt-in: administrators must check "Also publish to anonymous guest chat" on approved knowledge articles. Existing family/staff articles remain private; only exact synthetic seed guides become public in demo mode. No database migration is required. The shared catalogue exposes active tuition offerings; guest endpoints cannot read or create student, booking, account or payment records. Production payment remains outside the capstone's sandbox scope.
