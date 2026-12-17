# Phase 16 — Local Docker deployment

## Selected deployment target — 18 December 2026 (MYT)

The project owner selected **local Docker Compose deployment** for CAPSTONE demonstration and submission instead of paid or trial Azure hosting. The core application and data remain on the existing laptop. No Azure account, subscription, payment card, public endpoint or cloud resources are required. External OpenAI or other provider requests may still consume their own credits.

Azure deployment preparation is retained in the repository as an optional future capability, not a completed cloud rollout. Phase 15 automated evidence is recorded in [acceptance.md](acceptance.md).

## Local topology

| Service | Runtime | Access |
| --- | --- | --- |
| Web | Next.js container | http://localhost:3001 (IPv4 loopback only) |
| API | FastAPI container | Internal Compose network, port 8100; web proxies /api |
| Database | PostgreSQL 17 with pgvector | Internal network; persistent named volume |
| Cache | Redis | Internal network |
| Verification | GitHub Actions | Disposable CI stack, separate from local data |

The web port is bound to 127.0.0.1 to avoid intentionally exposing the shared demo over the LAN. Demonstrate in the browser on the same laptop. Keep the existing .env private; do not publish the shared demo or copy real family records into it.

## Start on the existing Windows laptop

Open Docker Desktop and use CMD in the repository root. Pull the reviewed code through GitHub Desktop. If application images already exist, apply the Compose configuration without a rebuild:

```cmd
docker compose up -d --no-build --wait
docker compose ps
curl -f http://localhost:3001/api/health
```

For a fresh clone only, generate local config with `python setup.py` and run `docker compose up -d --build --wait`. The usual database volume persists across ordinary stop/start; do not run `down -v` or prune volumes. If images are missing, build them normally. Do not change provider keys solely for deployment; keep synthetic data and use simulated payments.

Open [EduFlow AI](http://localhost:3001), verify the dashboard and inspect a previously paid booking and its downloadable PDF receipt. The simulated payment record is not a real financial transaction. On shutdown, run `docker compose stop` before closing Docker Desktop; the next startup uses `docker compose up -d --wait`.

## Local deployment acceptance

| ID | Check | Status |
| --- | --- | --- |
| LOC-01 | Existing Compose stack and demo data | Previously demonstrated on developer laptop |
| LOC-02 | Exact release CI | Pending Phase 16 checks |
| LOC-03 | Web bound to localhost only | Configuration implemented; confirm with compose ps after pulling |
| LOC-04 | API health (PostgreSQL and Redis) | Pending final local response |
| LOC-05 | Existing dashboard and paid booking/receipt accessible | Prior evidence recorded in acceptance.md; final smoke check pending |
| LOC-06 | Cloud account and resource provisioning | Deferred by owner; not required for selected local demo |

Rehearse database restore on separate storage before real-world use. Local demonstration is not production or external stakeholder acceptance.

---

# Optional future Azure readiness (deferred)

## Status

The Azure workflow supports deployment preparation only, not a deployed cloud service. No Azure resources have been created, paid services enabled, provider keys transferred, public URL issued or cloud smoke test run. Phase 15 automated verification is recorded in [acceptance.md](acceptance.md). The deployment workflow is manually invoked and has an exact-commit verification gate. A university/portfolio demo must remain synthetic and access-restricted; public hosting of the shared demo workspace is inappropriate.

## 1. Confirm account and budget before provisioning

- Sign in to [Azure Portal](https://portal.azure.com/) and inspect Subscriptions. Record subscription type, available credit, supported region, spending limit, and planned shutdown date without sharing identifiers or secrets.
- If eligible, review [Azure for Students](https://azure.microsoft.com/free/students/). Do not assume that credits or free allowances cover all components.
- Estimate the specific regional resource SKUs using the [Azure pricing calculator](https://azure.microsoft.com/pricing/calculator/). Container Apps compute can consume a free grant, but database, cache, registry, network and logging may incur separate charges. Do not create resources until the owner approves the estimate and budget; budgets/alerts are not a guarantee of a hard spending cap.
- If a suitable subscription or budget is unavailable, keep local deployment and mark the cloud rollout deferred.

## 2. Target infrastructure

| Azure resource | Purpose |
| --- | --- |
| Resource group | Dedicated staging boundary for the project |
| Container Registry | Private versioned API and web images |
| Container Apps environment | Web (external HTTPS restricted to approved testers) and API (internal ingress) |
| PostgreSQL Flexible Server | Isolated app database, pgvector, TLS and backups |
| Azure Managed Redis | Isolated session/cache store, encrypted connections |
| Log Analytics | Bounded log retention and health/error evidence |

Use the smallest supported configuration compatible with the app and budget; verify regional availability and actual estimates first. Keep separate identity and secret references for infrastructure and application. Do not copy a laptop demo database or .env into cloud resources. Start with one API replica for migrations, and configure scaling deliberately since scaling and background tasks affect cost and runtime behaviour.

See [operations](operations.md#run-on-azure) for provisioning and the required environment variables. The cloud stack is preconfigured by an authorized operator; the workflow only builds/pushes commit-tagged images and updates existing apps.

## 3. Configuration and release

- Create a protected GitHub deployment environment (e.g. azure-staging) and restrict deployments to main; use workload identity federation rather than an uploaded long-lived Azure credential. Use only resource-scoped minimum permissions.
- Configure the environment variables and Azure identity values listed in [operations](operations.md#run-on-azure). Store application secrets only on the API in Azure secret references.
- Set DEMO_MODE=false for any remotely reachable non-disposable environment; prepare isolated data and authorized staff. Keep ingress restricted and test with fictional records; arrange email verification if using password registration.
- Ensure both apps can pull images from the registry, API can reach the two data services over encrypted links, and web's build-time API_INTERNAL_URL points at the correct internal HTTPS ingress. Validate migration permissions and rehearse backup/restore prior to upgrading an existing database.
- Confirm the exact main commit has a successful Verify EduFlow push run. Review advisory scans and deployment environment protection.
- Only after owner approval, manually run Deploy to Azure Container Apps from main using the designated environment. The workflow does not create the above infrastructure.

## 4. Cloud acceptance (pending)

| ID | Check | Evidence required |
| --- | --- | --- |
| DEP-01 | Subscription and estimate approved | Redacted approval, SKU/region and expiry |
| DEP-02 | Isolated infrastructure and access | Resource status, ingress and identity configuration |
| DEP-03 | Full CI on exact release and manual workflow | Successful run/commit links |
| DEP-04 | HTTPS health | Actual URL, successful health response |
| DEP-05 | Registration, booking and staff authorization | Fictional account smoke-test results |
| DEP-06 | Database/cache connectivity, logs and recovery | Health evidence and isolated restore rehearsal |
| DEP-07 | Cost and cleanup | Usage/budget review and shutdown/deletion plan |

No item is marked passed until evidence is collected. Review deployment limitations, security and privacy safeguards before any real user data. Keep the original laptop stack intact. After the demonstration, remove only the dedicated resources that the owner has approved for deletion, and verify the subscription has no unintended chargeable resources. Retain required sanitized evidence separately.

Official references: [Container Apps billing](https://learn.microsoft.com/azure/container-apps/billing), [Azure Container Apps documentation](https://learn.microsoft.com/azure/container-apps/), [Azure PostgreSQL documentation](https://learn.microsoft.com/azure/postgresql/), [Azure Managed Redis documentation](https://learn.microsoft.com/azure/redis/), [GitHub workflow run API](https://docs.github.com/en/rest/actions/workflow-runs).
