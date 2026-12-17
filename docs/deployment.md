# Phase 16 — Azure deployment readiness

## Status

The repository is ready for **deployment preparation**, not a deployed service. No Azure resources have been created, paid services enabled, provider keys transferred, public URL issued or cloud smoke test run. Phase 15 automated verification is recorded in [acceptance.md](acceptance.md). The deployment workflow is manually invoked and has an exact-commit verification gate. A university/portfolio demo must remain synthetic and access-restricted; public hosting of the shared demo workspace is inappropriate.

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
