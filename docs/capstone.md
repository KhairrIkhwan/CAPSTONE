# EduFlow AI implementation report

**AI-Powered Student Enrolment and Business Process Automation System Using Agentic AI and RAG**

## Abstract

A tuition centre that accepts requests through WhatsApp has to translate informal messages into student records and check the requested classes against available seats. EduFlow lets a guardian do this in English or Malay, either through a form or in conversation. Authorised services determine availability, prices and payment status. The assistant can prepare a booking and create it with permission. A fixed regression set and end-to-end tests on synthetic data demonstrate the workflow. The project has yet to measure administrative time savings in a centre.

## 1. Problem and research questions

The centre’s reported starting point is a conversation between a guardian and staff. Staff collect the child’s information, match the request to a timetable, enter the record and check payment. The main opportunity is to remove duplicate entry while preserving the parent’s ability to correct mistakes. The current process comes from the project brief. An on-site study would be needed to establish its actual cost.

1. Can a parent complete the same transaction through a form and a bilingual assistant?
2. Can the application reject a stale offer and prevent duplicate bookings or charges when messages and payment events repeat?
3. How often can the assistant find a relevant centre policy, and when should it hand the question to staff?
4. How much administrative time does a completed self-service registration save?

The first three questions admit software tests. The fourth requires a comparable manual baseline. A standalone system is feasible because its own database can hold synthetic classes, bookings and payments. Direct integration with the centre depends on an agreed data contract, access permission and a review of children’s privacy.

## 2. Related work and design choices

Lewis et al. describe [retrieval-augmented generation](https://arxiv.org/abs/2005.11401), in which a model has access to retrieved passages. Here an administrator can publish a revised guide without retraining a model. The assistant supplies excerpts or uses the retrieved text as context for a generated answer. Passage retrieval measures access to evidence. A human reviewer must still check whether each generated claim follows from the source.

Yao et al. describe the use of external actions in [ReAct](https://arxiv.org/abs/2210.03629). EduFlow restricts action selection to a small set of service calls. For example, a model can propose a student name. Only the authenticated parent can approve the displayed terms. The graph never exposes a tool that sets a payment to paid. This separation limits the consequences of an incorrect interpretation.

The design follows [PostgreSQL row locking](https://www.postgresql.org/docs/17/explicit-locking.html#LOCKING-ROWS) for capacity and [Stripe’s webhook guidance](https://docs.stripe.com/webhooks) for payment events. A last-seat race and a duplicate delivery are separate problems. The first requires serialising access to the class. The second requires recognising a repeated provider event.

## 3. Requirements and traceability

| Roadmap phase | Implemented behaviour and evidence | Outstanding validation |
| --- | --- | --- |
| 01–02, requirements and design | This report, [process and ERD](architecture.md), working [parent](dashboard.png) and [staff](admin.png) views | Interviews, approved centre rules and usability sign-off |
| 03–05, development and storage | [Compose stack](../compose.yaml), [schema migration](../api/migrations/versions/d8929bf6e4c2_tuition_platform.py), [business services](../api/app/tuition.py) and [Postman requests](EduFlow.postman_collection.json) | Rehearse a restore and decide the centre integration contract |
| 06–07, access and portals | [Identity controls](../api/app/auth.py), [web interface](../web/app/page.tsx) and [browser journeys](../web/e2e/tuition.spec.ts) | Provider-backed sign-in, real email delivery and an accessibility review |
| 08, sandbox settlement | [Checkout and signed event code](../api/app/payments.py), simulated checkout and signed event fixtures | Complete a real Stripe sandbox round trip, including retries |
| 09–11, language and actions | [Langflow prototype](../ai-prototypes/langflow/README.md), [retrieval](../api/app/retrieval.py), [state graph](../api/app/assistant.py) and [evaluation set](../api/evaluation.json) | Model-backed results on new examples and manual citation grading |
| 12–13, channels and performance | [Telegram adapter](../api/app/integrations.py), shared drafts, short-lived account links, versioned Redis cache and test doubles | Real bot delivery, larger catalogues and peak demand |
| 14–15, verification and release | [Integration suite](../api/tests/test_tuition.py), [browser tests](../web/e2e/tuition.spec.ts), [verification workflow](../.github/workflows/ci.yml) and [results](portfolio.md) | Independent security assessment and a controlled load test |
| 16, deployment | [Local Docker deployment](deployment.md) selected for submission; optional [Azure delivery workflow](../.github/workflows/deploy.yml) retained | Final local smoke check and isolated restore; cloud provisioning deferred by owner |
| 17, presentation and documentation | [Walkthrough](tuition-demo.webm), [presentation](presentation.html), [user guide](guide.md) and this report | Centre feedback and institution-specific submission requirements |

### Acceptance criteria

A parent can only update their family. A student’s year must match the class. A booking must use eligible subjects, non-overlapping times and an available seat in every class. The charge must equal the current monthly plan price. A changed quote requires a new review. A confirmed payment must produce a receipt, a notification and consistent information for both roles. Repeated callbacks must leave the same final state.

The API derives permissions from the logged-in account. It checks live inventory again at reservation time. A timeout during question answering must leave the booking unchanged. A failed database or session check must block the operation. Administrators maintain the catalogue, approve publication and handle exceptions. Only a super administrator can grant staff access to eligible users.

## 4. Implementation

The [architecture and sequence diagrams](architecture.md) show the service boundaries. One FastAPI deployment owns changes to bookings and payments. A single PostgreSQL transaction can therefore create a new student, reserve several classes and insert a pending payment. The API takes the account identity from a verified session and locks the relevant records. Failure on any class rolls back the operation. The web form and chat share this path.

For example, a parent requests Year 5 Mathematics and English for Adam on Basic. The agent extracts four fields and resolves them against the catalogue. If there are several class times, it asks the parent to select one. The review includes a name, tutor, timetable and amount. A short-lived code belongs to this exact draft. A change replaces that code. Once confirmed, the booking has its own reference and stays pending until payment. A failed payment frees the seats.

The retrieval service separates paragraphs and splits longer ones at up to 1,200 characters, with a 100-character overlap. Each 512-dimensional vector points to a source that records access scope and version. Candidates come from the nearest passages of active family guides. A lexical score helps with names and specific terms. The local mode uses hashed terms and returns excerpts. The configured OpenAI mode uses embeddings and a language model. Only a matching embedding index is eligible for search. Reindexing is required when switching modes.

## 5. Evaluation and limitations

The [evaluation procedure](portfolio.md) distinguishes local tests, external integrations and field research. Seventeen backend tests, two frontend tests and three browser journeys exercise the implementation. The final-seat test submits two requests concurrently and checks for one success and one conflict. The signed event test rejects an altered amount and confirms that duplicate deliveries create one payment notice. Cross-channel testing uses a simulated Telegram adapter.

The offline classifier matched 24 labelled intents and extracted all 16 labelled fields in four complete requests. The expected guide appeared among the first five results for nine policy queries. A corpus of five guides makes this an easy retrieval task. These examples are useful for regression detection. They cannot establish general language accuracy, generated answer quality, end-to-end speed with external providers or correct financial settlement on a real network.

## 6. Proposed field study and conclusion

Recruit consenting staff and guardians for a paired trial using fictional records. Alternate the order of the manual and self-service tasks to reduce learning effects. Give each participant comparable examples, including a full class and a changed package. Record the start, confirmation or abandonment time, staff minutes, errors and developer interventions. Exclude names and contact details from the measurement sheet. Report the number of attempts, completion rates, median differences and reasons for failure. Separate waiting for payment from active staff time.

EduFlow demonstrates how a parent can review a proposed booking, approve it and see a consistent outcome across family and staff screens. The next research question is whether those controls reduce rework in real intake. That conclusion depends on the field study, provider tests and centre approval.
