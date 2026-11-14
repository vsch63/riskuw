-- ─────────────────────────────────────────────────────────────────────────────
-- V053__evidence_capture_provenance.sql
--
-- Stores the provenance of document-assisted intake separately from the
-- underwriting decision. Extraction is never treated as verified evidence
-- until a human or an approved downstream workflow reviews it.
-- ─────────────────────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS public.uw_evidence_capture (
    id uuid DEFAULT gen_random_uuid() PRIMARY KEY,
    tenant_id uuid NOT NULL,
    applicant_ref varchar(100),
    case_id uuid,
    filename varchar(300) NOT NULL,
    mime_type varchar(120),
    file_sha256 varchar(64) NOT NULL,
    source_text_sha256 varchar(64),
    char_count integer NOT NULL DEFAULT 0,
    extraction_engine varchar(40) NOT NULL,
    extraction_model varchar(120),
    status varchar(30) NOT NULL DEFAULT 'REVIEW_REQUIRED',
    extracted_fields jsonb NOT NULL DEFAULT '{}'::jsonb,
    field_provenance jsonb NOT NULL DEFAULT '{}'::jsonb,
    review_notes text,
    reviewed_by varchar(100),
    reviewed_at timestamptz,
    created_by varchar(100) NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT chk_uw_evidence_capture_status
        CHECK (status IN ('REVIEW_REQUIRED', 'ACCEPTED', 'REJECTED'))
);

CREATE INDEX IF NOT EXISTS idx_uw_evidence_capture_tenant_applicant
    ON public.uw_evidence_capture (tenant_id, applicant_ref, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_uw_evidence_capture_case
    ON public.uw_evidence_capture (tenant_id, case_id);
