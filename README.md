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

### Telegram registration, sign-in and tuition

In a private chat, send `/register` or `Saya nak daftar akaun` to choose Telegram or the portal. Send `/login` or `Saya dah ada akaun` for the two sign-in options. These menus also work if an old account is still connected. Choose **Switch account** to disconnect the current parent before using a different account. **Keep current account** leaves the existing link in place. The old parent's bookings stay with that parent. Use `/signout` to disconnect explicitly.

In demo mode you can register directly in Telegram. Provide a fictional parent name and email, then enter the same disposable password twice with `/password`. Check the summary and confirm. For an existing demo parent, select **Sign in here in Telegram**, enter the email and send `/password` followed by the disposable password once. This requires successful message deletion. Telegram can retain messages, so never use real passwords. The bot will not take over an account linked to another chat.

For real accounts, the Telegram choice opens a secure form inside Telegram when HTTPS is configured. The portal choice opens the browser form. Complete verification where required, choose **Continue with this account** and confirm **Link my account** in the original Telegram chat. The initial link expires in 15 minutes and the confirmation in five minutes.

Once connected, use **Book tuition** or `/book` for a new booking, `/resume` for saved choices, `/bookings` for references and status, and `/schedule` for the current paid weekly timetable in Malaysia time. Check the booking summary and confirm before payment. Demo payments have a separate review and confirmation. Stripe uses hosted checkout. After payment, use `/receipt EF-XXXXXXXX` with your reference to download the PDF.

Use an HTTPS PUBLIC_URL accessible by the customer's device for Telegram registration and Stripe. For local-only development, paste the bot's local link into a browser on the computer hosting EduFlow. Email verification requires SMTP, and must complete in the same browser (or sign in again in the original browser). Existing webhook or polling configuration remains required.

Public RAG is opt-in: administrators must check "Also publish to anonymous guest chat" on approved knowledge articles. Existing family/staff articles remain private; only exact synthetic seed guides become public in demo mode. No database migration is required. The shared catalogue exposes active tuition offerings; guest endpoints cannot read or create student, booking, account or payment records. Production payment remains outside the capstone's sandbox scope.

### Chat booking and renewal reminders

See the [demo and delivery guide](docs/renewal-demo.md) for instant Mailpit previews, personal inbox testing, payment links, admin reminders, meeting exports and super-admin reporting. Run `docker compose -f compose.yaml -f compose.mailpit.yaml exec -T api python -m app.manage preview-renewal` after starting the Mailpit stack to preview a renewal without waiting.

**Review plans & pay** opens an authenticated renewal for the same classes. Current catalogue prices and eligibility are checked again. Confirming payment adds a month from the existing end date and preserves one seat per class. A preference alone has no billing effect.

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

1. With demo mode enabled, make a **new** payment from Telegram or the website. If using local Telegram polling, start one worker in a separate CMD window with `docker compose exec api python -m app.integrations`. Keep it open. Skip the worker if a webhook or another poller is active.
2. The successful payment schedules a test reminder at the payment timestamp plus 180 seconds. The API checks every five seconds. Keep Docker running. No admin action is required. Pending, failed, cancelled, pre-existing and seeded payments do not start a new timer.
3. Check http://localhost:8025 for a single email marked **[TEST]**. Log in on http://localhost:3001 as the paying parent. Check **Home**, **Enrolments** and the notification bell. The visible demo parent page refreshes every five seconds when no dialog is open.
4. Choose **Continue next month** or **Stop after this month**. In **Admin → Enrolments → Subscription renewals**, search by the booking reference and verify the separate test preference. Test decisions leave the subscription, billing and regular reminder unchanged.
5. Staff can still schedule a three-minute test manually for older active bookings or repeat a completed test after one minute. **Send reminder** posts the regular portal prompt immediately and queues email. Staff can resend after 24 hours if the parent has not replied.

The demo timer defaults to enabled. To disable automatic demo tests set `DEMO_PAYMENT_REMINDERS=false` in the API environment and recreate the API container. Outside demo mode no three-minute test is scheduled.

A subscription ends one calendar month after payment confirmation in Malaysia time. Dates clamp to the last day of the next month. The automatic reminder is due seven days before that time. Completed and expired subscriptions are skipped. Responses record intent only. They do not renew seats, charge a card or cancel the current month.

For external delivery, use a verified parent address and set `PUBLIC_URL`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM`, `SMTP_USER` and `SMTP_PASSWORD` in the private environment. The SMTP server must support STARTTLS. Use the normal Compose stack without the Mailpit override. To switch back, run `docker compose -f compose.yaml -f compose.mailpit.yaml stop mailpit` followed by `docker compose up -d --build --wait`. The portal works without SMTP. Admins see email status separately, including unconfigured SMTP, retry and failure. External SMTP skips fictional addresses ending in .invalid.
