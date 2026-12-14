# Tuition registration architecture

## Process and scope

The reported process starts with a WhatsApp enquiry. An administrator gathers child and guardian details, checks tuition packages and schedules, enters data, checks payment and sends confirmation. The proposed system allows a parent to complete those steps directly. A verified account supplies guardian identity and email. Staff handle exceptions through tickets. The centre has no connected production API in this implementation.

The demo assumes primary school Years 1–6, one-hour weekly classes, a single month per purchase, MYR pricing and Malaysia time. Sample prices are flat per package, regardless of how many eligible subjects the parent selects within its limit. The centre marks confirmed tuition completed at the end of the teaching period. This releases seats. Automatic renewals and refunds require a separate billing policy.

```mermaid
flowchart LR
  Parent --> Portal[Next.js]
  Parent --> Telegram
  Admin --> Portal
  Portal --> API[FastAPI /api/v1]
  Telegram --> API
  API --> Auth[Verified identity and ownership]
  Auth --> Agent[LangGraph]
  Agent --> Retriever[Published documents only]
  Retriever --> Vector[(pgvector)]
  Agent --> Business[Tuition and payment services]
  Auth --> Business
  Business --> SQL[(PostgreSQL)]
  Auth --> Redis[(Redis)]
  Business --> Checkout[Stripe sandbox]
  Checkout -->|signed webhook| API
  SQL --> Notifications --> Parent
```

## Records

```mermaid
erDiagram
  USERS ||--o{ STUDENTS : owns
  STUDENTS ||--o{ ENROLMENTS : attends
  SUBJECTS ||--o{ CLASSES : schedules
  SUBJECTS ||--o{ PLAN_SUBJECTS : qualifies
  PLANS ||--o{ PLAN_SUBJECTS : includes
  PLANS ||--o{ ENROLMENTS : prices
  ENROLMENTS ||--|{ ENROLMENT_ITEMS : reserves
  CLASSES ||--o{ ENROLMENT_ITEMS : contains
  ENROLMENTS ||--|| PAYMENTS : collects
  PAYMENTS ||--o{ PAYMENT_EVENTS : verifies
  USERS ||--o{ CONVERSATIONS : opens
  CONVERSATIONS ||--o{ TURNS : captures
  USERS ||--o{ COLLECTIONS : publishes
  COLLECTIONS ||--o{ SOURCES : contains
  SOURCES ||--o{ PASSAGES : embeds
  USERS ||--o{ NOTIFICATIONS : receives
  USERS ||--o{ TICKETS : raises
  USERS ||--o{ AUDIT_LOGS : acts
```

Roles, guardian identity, OIDC subject and Telegram binding are fields on the user. Tutor and weekly schedule are stored on each class. The conversation stores the active draft and checkpoint. Each turn captures its route, channel, citations, latency and reported generation tokens. Financial events store unique provider event identifiers. A purchase keeps a copy of class names, tutors, plan and price, insulating receipts from catalogue edits.

## Registration

```mermaid
sequenceDiagram
  participant F as Family
  participant C as Web or Telegram
  participant A as Agent
  participant S as Tuition service
  participant D as PostgreSQL
  participant P as Stripe sandbox
  F->>C: Child, year, subjects and plan
  C->>A: Message plus authenticated actor
  A->>S: Resolve catalogue and validate selection
  loop Missing or ambiguous
    A->>F: Ask for a field or time
    F->>A: Supply details or cancel
  end
  S-->>F: Schedule, amount and confirmation
  F->>A: Confirm exact proposal
  A->>S: Revalidate in a transaction
  S->>D: Lock seats and save pending booking and payment
  S->>P: Create hosted Checkout
  P-->>F: Hosted payment page
  P->>S: Signed settlement event
  S->>D: Confirm once and queue notification
  D-->>F: Receipt and updated timetable
```

The assistant checks account identity on every request. One active draft is shared between linked channels. A five-minute confirmation code belongs to one user's stored selection. Editing the draft invalidates its prior code. The server rechecks eligibility, child ownership, overlapping times, capacity and a digest of displayed terms. The assistant cannot set payment status. The manual wizard calls the same quote and reservation services.

Pending and confirmed bookings occupy seats. A pending booking can transition to confirmed, cancelled, expired or payment failed. Unpaid holds without Checkout expire after 45 minutes. A generated Stripe session extends the deadline by 31 minutes to allow its minimum checkout window. A hosted hold waits for a signed Stripe event or an authoritative cancellation to prevent premature release. Duplicate submission keys and provider events are checked separately.

PostgreSQL transactions acquire row locks in a consistent order for bookings. Cached catalogue data expires after two minutes and uses a new Redis version on each edit. Seat counts are read from PostgreSQL and booking validation always uses live records. Redis also holds session identifiers, single-use refresh and linking secrets, rate limits and Telegram deduplication keys. Private student data is excluded from the knowledge index. Administrative monitoring displays activity metadata rather than raw family transcripts.

## Booking lifecycle

```mermaid
stateDiagram-v2
    [*] --> Draft
    Draft --> Draft: Supply or change details
    Draft --> Review: Eligible selection
    Review --> Draft: Terms change or code expires
    Review --> Pending: Parent confirms and capacity check succeeds
    Pending --> Cancelled: Parent cancels successfully
    Pending --> Expired: Hold or hosted session expires
    Pending --> Failed: Payment failure
    Pending --> Confirmed: Verified paid event
    Confirmed --> Completed: Staff closes teaching period
```

## Proposed Azure deployment

```mermaid
flowchart LR
    Browser[Family or staff browser] -->|HTTPS| Web
    Events[Stripe and Telegram] -->|HTTPS webhooks| Web
    subgraph Azure
        Web[Web container with public ingress] -->|Internal HTTPS| API[API container]
        API --> Database[(Private PostgreSQL with pgvector)]
        API --> Cache[(Private Redis)]
        API --> Secrets[Key Vault references]
        API --> Logs[Azure Monitor]
        Registry[Container Registry] --> API
        Registry --> Web
    end
    Actions[Approved GitHub workflow] -->|OIDC| Registry
    API --> Providers[Configured identity, model, payment and messaging services]
```

The [operations manual](operations.md) describes setup, migration sequencing and rollback. This diagram describes the intended deployment. The local environment uses Compose and the cloud workflow targets preconfigured resources.
