-- Read-only inspection queries for the application tables. Each result lists every column and row.
-- Run only when the operator intends to inspect the selected database contents.
-- Alembic tracks which schema revision is currently installed.
SELECT * FROM public.alembic_version;

-- Staff actions and booking-related changes recorded for audit.
SELECT * FROM public.audit_logs;

-- Weekly lesson slots, tutor assignments, and seat capacity.
SELECT * FROM public.classes;

-- Knowledge-base folders owned by staff or a family account.
SELECT * FROM public.collections;

-- Persisted assistant conversations and their current workflow state.
SELECT * FROM public.conversations;

-- Individual class slots reserved by each enrolment.
SELECT * FROM public.enrolment_items;

-- Family booking records, including their price and class snapshot.
SELECT * FROM public.enrolments;

-- In-app notifications and their delivery/read status.
SELECT * FROM public.notifications;

-- Searchable text passages linked to a source document.
SELECT * FROM public.passages;

-- Provider event identifiers used to make payment callbacks idempotent.
SELECT * FROM public.payment_events;

-- Payment records and their current settlement state.
SELECT * FROM public.payments;

-- Subject eligibility links between plans and catalogue subjects.
SELECT * FROM public.plan_subjects;

-- Monthly pricing and class-count limits.
SELECT * FROM public.plans;

-- Uploaded or staff-authored knowledge sources.
SELECT * FROM public.sources;

-- Student profiles and the parent accounts that own them.
SELECT * FROM public.students;

-- Available school subjects in English and Malay.
SELECT * FROM public.subjects;

-- Parent support requests and staff replies.
SELECT * FROM public.tickets;

-- Assistant transcript turns, citations, and latency metadata.
SELECT * FROM public.turns;

-- Account identity, roles, and authentication metadata.
SELECT * FROM public.users;
