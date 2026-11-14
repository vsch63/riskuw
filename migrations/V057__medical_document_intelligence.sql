-- V057__medical_document_intelligence.sql
-- Medical Document Intelligence Service (MDIS).
-- Extraction remains separate from the authoritative applicant profile and
-- underwriting decision until an authorised reviewer verifies it.

CREATE TABLE IF NOT EXISTS public.medical_documents (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id uuid NOT NULL,
    applicant_id varchar(100) NOT NULL,
    document_type varchar(60) NOT NULL,
    document_date date,
    filename varchar(300) NOT NULL,
    mime_type varchar(120) NOT NULL,
    file_sha256 varchar(64) NOT NULL,
    storage_reference varchar(500) NOT NULL,
    processing_status varchar(40) NOT NULL DEFAULT 'UPLOADED',
    page_count integer,
    error_message text,
    created_by varchar(100) NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT chk_medical_document_status CHECK (
        processing_status IN ('UPLOADED', 'PROCESSING', 'PENDING_VERIFICATION',
                              'VERIFIED', 'FAILED', 'REJECTED', 'DUPLICATE_REVIEW')
    )
);

CREATE INDEX IF NOT EXISTS idx_medical_documents_tenant_applicant
    ON public.medical_documents (tenant_id, applicant_id, created_at DESC);
CREATE UNIQUE INDEX IF NOT EXISTS uq_medical_documents_tenant_hash
    ON public.medical_documents (tenant_id, file_sha256);

CREATE TABLE IF NOT EXISTS public.medical_extractions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id uuid NOT NULL,
    document_id uuid NOT NULL REFERENCES public.medical_documents(id) ON DELETE CASCADE,
    extracted_json jsonb NOT NULL DEFAULT '{}'::jsonb,
    corrected_json jsonb,
    extraction_model varchar(120) NOT NULL,
    prompt_version varchar(80) NOT NULL,
    verification_status varchar(30) NOT NULL DEFAULT 'PENDING',
    reviewed_by varchar(100),
    reviewed_at timestamptz,
    review_notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT chk_medical_extraction_status CHECK (
        verification_status IN ('PENDING', 'VERIFIED', 'REJECTED')
    )
);

CREATE INDEX IF NOT EXISTS idx_medical_extractions_tenant_document
    ON public.medical_extractions (tenant_id, document_id, created_at DESC);

ALTER TABLE public.applicant_master
    ADD COLUMN IF NOT EXISTS medical_profile jsonb NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN IF NOT EXISTS medical_profile_status varchar(30) NOT NULL DEFAULT 'UNVERIFIED',
    ADD COLUMN IF NOT EXISTS medical_profile_document_id uuid,
    ADD COLUMN IF NOT EXISTS medical_profile_verified_by varchar(100),
    ADD COLUMN IF NOT EXISTS medical_profile_verified_at timestamptz;

COMMENT ON TABLE public.medical_documents IS
    'Encrypted original medical documents; never an authoritative underwriting decision input by itself.';
COMMENT ON TABLE public.medical_extractions IS
    'Schema-validated extraction and separate reviewer corrections; original extraction is immutable by convention.';
