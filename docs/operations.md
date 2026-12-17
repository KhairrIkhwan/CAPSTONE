# Operations

## Development

Use Python 3.12, Node 24, PostgreSQL 17 with pgvector and Redis 7. Run the full stack with Compose as described in the README. For hot reload, use a local or development database, set DATABASE_URL to a postgresql+psycopg URL, set REDIS_URL to a redis URL, export the .env variables, and run the services separately.

```sh
cd api
python3.12 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --port 8100 --reload --no-access-log
```

From a second terminal run `cd web && npm ci && npm run dev`. Next.js proxies requests to the API at 127.0.0.1 on port 8100 by default. API_INTERNAL_URL overrides this at build time. The Compose backend and Redis ports are intentionally internal.

## Accounts and data

Create an empty, isolated database for each environment. Before the first non-demo launch set DEMO_MODE=false and use distinct credentials, a fresh Redis database, a strong random SECRET_KEY and an HTTPS PUBLIC_URL without a trailing slash. The API rejects a database containing the demo administrator when demo mode is off. Email registration always creates a parent. A trusted operator creates staff accounts in the API container.

```sh
docker compose exec api python -m app.manage create-user super_admin owner@example.org "Centre Lead"
docker compose exec api python -m app.manage create-user admin admin@example.org "Tuition Coordinator"
```

The commands prompt for a password. Configure SMTP_HOST, SMTP_PORT, SMTP_FROM and, if authentication is required, SMTP_USER and SMTP_PASSWORD. A non-demo registration sends a single-use verification link via STARTTLS, valid for 15 minutes. The demo omits email delivery. Access cookies expire after 15 minutes. Refresh cookies rotate on use and expire after seven days. Logging out revokes the presented refresh session even if the access token has already expired. Validation responses omit raw submitted field values. Redis must remain reachable for authentication and confirmations.

Sign in as an administrator to set up subjects, weekly classes and plans, then publish approved materials through Knowledge base. For a production rollout use managed secrets, separate migration and runtime privileges and a verified identity provider. Limit upload sizes at the reverse proxy. Avoid collecting sensitive student information before implementing scanning, retention and access review. The browser authenticates with an HttpOnly JWT cookie. HTTPS public URLs enable Secure cookies. Session and confirmation identifiers should never appear in reverse proxy logs.

## Optional integrations

Set server variables in .env or the deployment secret store. Recreate the API after changing configuration. Do not add secrets to public Next.js variables or commit .env.

| Integration | Configuration and checks |
| --- | --- |
| OpenAI | Set OPENAI_API_KEY and optionally OPENAI_MODEL. The embedding model is text-embedding-3-small at 512 dimensions. Provider use can incur costs. When switching embedding modes run `docker compose exec api python -m app.manage reindex` before requesting answers. Try a question with known evidence and inspect citations. |
| Langflow | Import the [included prototype](../ai-prototypes/langflow/README.md) and set LANGFLOW_RUN_URL to the full /api/v1/run/{flow-id} URL and LANGFLOW_API_KEY. The API supplies passages and chat context. No tool components or database credentials are needed in the flow. A configured flow handles answer generation. LangGraph retains control of business actions. |
| OAuth 2.0 and OIDC | Set OIDC_DISCOVERY_URL to the provider discovery document and set OIDC_CLIENT_ID and OIDC_CLIENT_SECRET. Register the exact callback PUBLIC_URL/api/v1/auth/callback. Require openid, email and profile scopes, verified email, and ID token claims for subject and issuer. Existing password accounts are never silently merged. |
| Telegram | Create a dedicated test bot. Set TELEGRAM_USERNAME without @, TELEGRAM_BOT_TOKEN and a random TELEGRAM_WEBHOOK_SECRET of 32 or more URL-safe characters. Through Bot API setWebhook, register PUBLIC_URL/api/v1/webhooks/telegram with the matching secret_token. Open Settings → Link Telegram and start the bot within five minutes. Only private chats can use the assistant. For local development without a webhook, run python -m app.integrations in a second API process with the same variables. Disable polling before registering a webhook. Use the confirmation button to approve a booking. |
| Stripe | Use STRIPE_SECRET_KEY beginning with sk_test_ and STRIPE_WEBHOOK_SECRET for the test endpoint PUBLIC_URL/api/v1/webhooks/stripe. Subscribe to checkout.session.completed, checkout.session.async_payment_succeeded, checkout.session.async_payment_failed and checkout.session.expired. Verify a MYR Checkout session and the signed callback before expecting the Enrolled status. Refresh Payments after the webhook arrives. Live keys are unsupported. |

## Local deployment (selected CAPSTONE target)

See [local Docker deployment](deployment.md) for startup, verification and shutdown. The portal binds to loopback. No Azure subscription or resources are required.

## Run on Azure (optional; deferred)

The deployment workflow updates existing infrastructure and must be manually triggered. It does not provision resources. Its release gate rejects non-main refs and requires a successful Verify EduFlow push run for the exact selected commit before Azure authentication or updates. Use a protected GitHub environment and review advisory scan findings separately. See [Phase 16 deployment checklist](deployment.md#optional-future-azure-readiness-deferred) for subscription/budget approval, infrastructure preparation, smoke tests and cleanup.

1. Create an Azure Container Registry, a Container Apps environment connected to a Log Analytics workspace and two apps. The web app uses external HTTPS ingress targeting port 3000. The API uses internal ingress targeting 8100. Both apps need managed identity access to pull from the registry. Use a single API replica during initial migration.
2. Prepare Azure Database for PostgreSQL Flexible Server. Allow the vector extension and enable it in the application database. Configure encrypted connections to PostgreSQL and Azure Managed Redis. Provide DATABASE_URL, REDIS_URL, PUBLIC_URL, SECRET_KEY and DEMO_MODE=false to the API through secret references and application settings. Verify database network access from the app environment. Keep tuition and student data out of the image.
3. Configure GitHub Actions workload identity federation for the selected environment. Grant only the permissions needed for registry push and application updates. Add AZURE_CLIENT_ID, AZURE_TENANT_ID and AZURE_SUBSCRIPTION_ID as GitHub environment secrets. Set AZURE_RESOURCE_GROUP, ACR_NAME, API_APP, WEB_APP and API_INTERNAL_URL as environment variables. API_INTERNAL_URL is the full internal HTTPS ingress origin without a trailing slash.
4. Back up PostgreSQL and verify point-in-time restore before applying migrations. Run the manual deployment workflow. The API container upgrades the schema at startup. The workflow verifies /api/health through the public web ingress. Set up the administrator from a trusted container console and smoke test a parent account.
5. Configure availability checks for /api/health, error-rate and latency alerts, CPU and database connection alerts and payment reconciliation. API logs contain the route template, HTTP method, status and duration. The health endpoint checks both PostgreSQL and Redis. Use a query such as the following against Container Apps console logs.

```kusto
ContainerAppConsoleLogs_CL
| where Log_s contains '"route"'
| extend request = parse_json(extract(@"(\{.*\})", 1, Log_s))
| summarize errors=countif(toint(request.status) >= 500), p95ms=percentile(todouble(request.ms),95)
    by bin(TimeGenerated, 5m), tostring(request.route)
```

For rollback, move traffic to the last compatible revisions. Keep migrations backwards compatible. If a schema change is incompatible, restore a verified backup into a separate database and reconcile later writes before switching traffic. Never reuse demo storage or Stripe test events as real financial records.

## Operational safeguards

Before onboarding real families, review permission and consent for minors, confirm a retention policy, restrict network access to Redis and PostgreSQL and enable authenticated TLS connections. Use an approved model provider and assess privacy implications of forwarding family messages and recent chat history. Keep raw child information out of public guides. Restrict uploaded content to approved centre staff. Apply malware scanning or disable PDF ingestion at the gateway. Limit incoming body sizes and request rates at ingress.

Back up PostgreSQL daily to encrypted storage under separate access controls and enable point-in-time recovery. Rehearse a restore into an isolated database, verify Alembic revision, seat totals and payment event identifiers, then run a read-only smoke test. Retain the original database until financial reconciliation and service-owner approval. Redis is transient. After a loss, sign in again and request new Telegram links.

Watch for overdue Stripe reservations. The application releases hosted holds only after verified Stripe events or successful remote expiry on cancellation. If a webhook is delayed, reconcile the provider event and resend it through the signed sandbox endpoint. Never mark a booking paid based on the browser redirect. Telegram only sends notifications created after the latest successful account link. Unlinking ends the delivery window; reconnecting does not replay the previous backlog. For existing linked accounts, the schema upgrade sets a fresh cutoff without unlinking them or changing any portal history. If Telegram delivery fails, notifications stay in the portal and the background worker retries while the same connection remains active. Delivery can repeat if the worker stops between sending and committing.


## Build checks

The Verify EduFlow workflow uses an isolated database and synthetic secrets on each run. Ruff checks the Python sources. Compose builds both application images and starts the databases. Alembic checks that the migrations match the ORM. The offline evaluation enforces the specified thresholds for intent, field extraction and retrieval. Tests cover the API and Chromium journeys. Trivy reports high and critical dependency, secret and application image findings in the Actions log. These scans are advisory. Review each finding and address applicable issues before a deployment. The manual Azure workflow is independent of verification. Run it only for a reviewed commit with passing checks.


The Telegram polling worker ignores malformed or non-text events, backs off on transient request errors, HTTP 429 and server errors, and retries a failed reply without advancing its update offset. Invalid credentials or a conflicting remote webhook still require operator intervention. Delivery is not exactly-once: a reply failure after a committed business action can require the user to check their existing booking before retrying.
