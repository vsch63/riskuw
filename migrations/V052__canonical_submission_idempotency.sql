-- ─────────────────────────────────────────────────────────────────────────────
-- V052__canonical_submission_idempotency.sql
--
-- A submission key belongs to a tenant.  It reserves one canonical
-- application/case/queue transaction and stores the exact response returned to
-- the caller so safe retries never create a second underwriting case.
-- ─────────────────────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS public.uw_submission_idempotency (
    id uuid DEFAULT gen_random_uuid() PRIMARY KEY,
    tenant_id uuid NOT NULL,
    idempotency_key varchar(200) NOT NULL,
    request_hash varchar(64) NOT NULL,
    source varchar(30) NOT NULL DEFAULT 'ONLINE',
    status varchar(20) NOT NULL DEFAULT 'PENDING',
    application_id uuid,
    case_id uuid,
    queue_id integer,
    response_json jsonb,
    created_at timestamptz NOT NULL DEFAULT now(),
    committed_at timestamptz,
    CONSTRAINT chk_uw_submission_idempotency_status
        CHECK (status IN ('PENDING', 'COMMITTED')),
    CONSTRAINT uq_uw_submission_idempotency_tenant_key
        UNIQUE (tenant_id, idempotency_key)
);

CREATE INDEX IF NOT EXISTS idx_uw_submission_idempotency_case
    ON public.uw_submission_idempotency (tenant_id, case_id);

COMMENT ON TABLE public.uw_submission_idempotency IS
    'Tenant-scoped idempotency ledger for canonical underwriting submissions.';
