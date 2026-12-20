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

Share `http://localhost:3001/chat` for local demonstrations (or `PUBLIC_URL/chat` when hosted). The dedicated public page is accessible even in a browser with an existing portal session. The signed-out homepage also opens the public assistant. Ask about tuition and type `/register` to choose in-chat registration, website registration, existing-account sign-in or continued browsing. In-chat registration asks for a name, email and two masked password entries. Review the name and email, then confirm, edit or cancel. The password stays in component memory until confirmation submits it to the account endpoint. Outside demo mode, verify the email before continuing. The conversation stays on the page. Use `/resume` to carry guest tuition preferences into child registration, then confirm the booking, make a demo payment and download the receipt in chat. Open Parent Portal is optional. Guest preferences expire after 30 minutes.

Telegram offers the same choices. In demo mode, select **Register here in chat**, provide fictional name and email details, and send a disposable password twice with `/password`. The bot requires successful deletion of each password message and retains a temporary hash for comparison. Confirm the summary to create and link the account. Telegram can retain messages on devices or servers, so use a disposable demo password. Real accounts use the secure website flow. Use `/account` to view the linked identity, `/resume` to continue a selection and `/signout` to disconnect.

For the secure form alternative (required for non-demo Telegram registration), the bot sends a 15-minute registration/sign-in link. Complete the form (email is the account's login identifier), verify the email outside demo mode, then choose the intended signed-in parent account on the website and confirm the link in the original private Telegram chat within five minutes. Use /resume or register a child, review the generated quote, confirm within five minutes, and select checkout. Demo mode offers an explicit simulated-payment button; Stripe test mode uses hosted checkout. After confirmed payment, type /receipt EF-XXXXXXXX with your own booking reference to receive the PDF. Never enter payment-card details or real/reused passwords in Telegram chat.

Use an HTTPS PUBLIC_URL accessible by the customer's device for Telegram registration and Stripe. For local-only development, paste the bot's local link into a browser on the computer hosting EduFlow. Email verification requires SMTP, and must complete in the same browser (or sign in again in the original browser). Existing webhook or polling configuration remains required.

Public RAG is opt-in: administrators must check "Also publish to anonymous guest chat" on approved knowledge articles. Existing family/staff articles remain private; only exact synthetic seed guides become public in demo mode. No database migration is required. The shared catalogue exposes active tuition offerings; guest endpoints cannot read or create student, booking, account or payment records. Production payment remains outside the capstone's sandbox scope.

### Chat booking and renewal reminders

A signed-in parent can send the following messages individually in web chat or Telegram.

1. I want to register my child for tuition.
2. Hana
3. Year 5
4. Mathematics and English
5. Basic
6. Confirm

A new request starts a fresh booking. Use `/resume` to reuse a draft. Type several subjects together in English or Malay. Check the name, year, class times and amount before confirming. Plain-text confirmation applies only to the latest summary in the same channel within five minutes. Payment is separate. Select **Continue to payment** to open the web dialog or review the demo amount in Telegram.

#### Three-minute demo in Windows CMD

Use a demo database with `DEMO_MODE=true`. From the repository root run the command below to capture outgoing mail locally in Mailpit. This override replaces SMTP settings for this demo stack.

```cmd
docker compose -f compose.yaml -f compose.mailpit.yaml up -d --build --wait
```

1. Open http://localhost:3001 and sign in as an admin. Go to **Enrolments → Subscription renewals**. Search for a parent or booking reference with a confirmed payment. The demo parent Nadia has sample subscriptions in a fresh database.
2. Click **Schedule 3-min test** once. Keep the API running. The background worker checks due reminders every five seconds. You can leave the page.
3. After three minutes open http://localhost:8025 to check for a single email marked **[TEST]**. Sign in as that parent and check **Home**, **Enrolments** and the notification bell. Open pages refresh within 30 seconds when visible. A page reload refreshes immediately.
4. Choose **Continue next month** or **Stop after this month**. Check the test preference on the admin page. Tests never change the billing period or the actual renewal decision.
5. **Send reminder** posts the real portal prompt immediately and queues email. It replaces the automatic reminder for this period. Staff can resend after 24 hours if the parent has not replied.

A subscription ends one calendar month after payment confirmation in Malaysia time. Dates clamp to the last day of the next month. The automatic reminder is due seven days before that time. Completed and expired subscriptions are skipped. Responses record intent only. They do not renew seats, charge a card or cancel the current month.

For external delivery, use a verified parent address and set `PUBLIC_URL`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM`, `SMTP_USER` and `SMTP_PASSWORD` in the private environment. The SMTP server must support STARTTLS. Use the normal Compose stack without the Mailpit override. To switch back, run `docker compose -f compose.yaml -f compose.mailpit.yaml stop mailpit` followed by `docker compose up -d --build --wait`. The portal works without SMTP. Admins see email status separately, including unconfigured SMTP, retry and failure. External SMTP skips fictional addresses ending in .invalid.
