/*
 * V060__claims_underwriting_transparency.sql
 * Claims Underwriting Transparency — core entities for evidence-led claim decisions
 * and underwriting traceability per design doc.
 *
 * Entities:
 *   1. underwriting_snapshots    — immutable snapshot of UW decision at policy issue
 *   2. policy_declarations       — individual applicant declarations (Q&A)
 *   3. rule_results              — structured rule evaluation results
 *   4. claim_documents           — claim documents with metadata & provenance
 *   5. claim_evidence            — extracted facts from claim documents
 *   6. evidence_comparisons      — declaration vs claim evidence comparisons
 *   7. claim_review_cases        — discrepancy review workflow
 *   8. claim_audit_events        — append-only audit trail
 */

-- 1. UNDERWRITING SNAPSHOTS (immutable after policy issue)
CREATE TABLE underwriting_snapshots (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id           UUID NOT NULL REFERENCES tenant(id),
    policy_id           UUID NOT NULL,                        -- FK to policy administration (external)
    application_id      UUID NOT NULL REFERENCES application(id),
    uw_case_id          UUID REFERENCES uw_case(id),
    uw_decision_id      UUID REFERENCES uw_decision(id),

    -- Decision context
    product_code        VARCHAR(50) NOT NULL,
    product_version     VARCHAR(20),                          -- product config version at issue
    rule_bundle_id      UUID REFERENCES rule_bundle(id),
    rule_bundle_version VARCHAR(20),                          -- bundle version at issue

    -- Outcome snapshot
    outcome             VARCHAR(30) NOT NULL,                 -- APPROVED_STP, APPROVED, REFERRED, DECLINED
    risk_class          VARCHAR(30),
    premium_loading_pct NUMERIC(6,2),
    exclusions          JSONB DEFAULT '[]',
    conditions          JSONB DEFAULT '[]',

    -- Inputs hash for integrity verification
    input_hash          VARCHAR(64) NOT NULL,                 -- SHA-256 of canonical input payload

    -- Timing
    issue_date          DATE NOT NULL,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_by          VARCHAR(100) NOT NULL,                -- system or underwriter username

    -- Immutability enforcement
    is_immutable        BOOLEAN NOT NULL DEFAULT true,
    corrected_at        TIMESTAMPTZ,
    corrected_by        VARCHAR(100),
    correction_reason   TEXT,

    CONSTRAINT uq_snapshot_policy UNIQUE (tenant_id, policy_id)
);

CREATE INDEX ix_snapshot_tenant_policy ON underwriting_snapshots (tenant_id, policy_id);
CREATE INDEX ix_snapshot_application ON underwriting_snapshots (application_id);
CREATE INDEX ix_snapshot_issue_date ON underwriting_snapshots (issue_date);

-- 2. POLICY DECLARATIONS (individual Q&A from application)
CREATE TABLE policy_declarations (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id               UUID NOT NULL REFERENCES tenant(id),
    snapshot_id             UUID NOT NULL REFERENCES underwriting_snapshots(id) ON DELETE CASCADE,
    application_id          UUID NOT NULL REFERENCES application(id),

    -- Question identification
    question_id             VARCHAR(100) NOT NULL,            -- e.g. "tobacco_use", "height_cm"
    question_text           TEXT NOT NULL,                    -- exact text shown to applicant
    question_version        VARCHAR(20) NOT NULL,             -- version of question at policy issue
    question_category       VARCHAR(50),                      -- medical, financial, lifestyle, etc.

    -- Response
    response_value          JSONB NOT NULL,                   -- typed response (bool, string, number, date)
    response_display        TEXT,                             -- human-readable display
    captured_at             TIMESTAMPTZ NOT NULL,
    capture_channel         VARCHAR(30),                      -- AGENT_PORTAL, DIRECT, BATCH_UPLOAD, etc.
    confirmation_ref        VARCHAR(100),                     -- e-signature ref, checkbox ID, etc.

    -- Source evidence at policy time
    source_document_id      UUID,                             -- FK to document_management (external)
    source_page_ref         VARCHAR(50),
    source_excerpt          TEXT,

    created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT uq_declaration_snapshot_question UNIQUE (snapshot_id, question_id)
);

CREATE INDEX ix_declaration_snapshot ON policy_declarations (snapshot_id);
CREATE INDEX ix_declaration_question ON policy_declarations (question_id);
CREATE INDEX ix_declaration_captured ON policy_declarations (captured_at);

-- 3. RULE RESULTS (structured rule evaluation for traceability)
CREATE TABLE rule_results (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id               UUID NOT NULL REFERENCES tenant(id),
    snapshot_id             UUID NOT NULL REFERENCES underwriting_snapshots(id) ON DELETE CASCADE,

    -- Rule identification
    rule_id                 VARCHAR(100) NOT NULL,            -- e.g. "SMOKER_LOADING", "BMI_RATING"
    rule_version            VARCHAR(20) NOT NULL,
    rule_bundle_id          UUID REFERENCES rule_bundle(id),
    rule_category           VARCHAR(50),                      -- loading, rating, exclusion, referral, decline

    -- Inputs & output
    inputs_json             JSONB NOT NULL,                   -- structured inputs used
    result_json             JSONB NOT NULL,                   -- structured result (pass/fail, value, etc.)
    rationale               TEXT,                             -- human-readable explanation

    -- Execution context
    evaluated_at            TIMESTAMPTZ NOT NULL DEFAULT now(),
    evaluated_by            VARCHAR(100),                     -- engine version or underwriter

    -- For manual overrides
    is_override             BOOLEAN NOT NULL DEFAULT false,
    override_reason         TEXT,
    override_by             VARCHAR(100),
    override_at             TIMESTAMPTZ,

    CONSTRAINT uq_rule_result_snapshot_rule UNIQUE (snapshot_id, rule_id)
);

CREATE INDEX ix_rule_result_snapshot ON rule_results (snapshot_id);
CREATE INDEX ix_rule_result_rule ON rule_results (rule_id);

-- 4. CLAIM DOCUMENTS (documents submitted at claim time)
CREATE TABLE claim_documents (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id               UUID NOT NULL REFERENCES tenant(id),
    claim_id                UUID NOT NULL,                    -- FK to claims platform (external)
    policy_id               UUID NOT NULL,                    -- FK to policy administration (external)

    -- Document metadata
    document_type           VARCHAR(50) NOT NULL,             -- PHYSICIAN_NOTE, DEATH_CERT, LAB_REPORT, etc.
    document_subtype        VARCHAR(50),
    original_filename       VARCHAR(255),
    mime_type               VARCHAR(100),
    file_size_bytes         BIGINT,

    -- Storage reference (encrypted at rest)
    storage_bucket          VARCHAR(100) NOT NULL,
    storage_key             VARCHAR(500) NOT NULL,
    storage_region          VARCHAR(50),

    -- Provenance
    received_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
    received_from           VARCHAR(100),                     -- claimant, provider, broker, etc.
    uploaded_by             VARCHAR(100),                     -- claims user who uploaded

    -- Processing status
    processing_status       VARCHAR(30) NOT NULL DEFAULT 'PENDING', -- PENDING, PROCESSING, COMPLETED, FAILED
    processing_error        TEXT,
    processed_at            TIMESTAMPTZ,

    -- Access control
    sensitivity_level       VARCHAR(20) NOT NULL DEFAULT 'RESTRICTED', -- PUBLIC, INTERNAL, RESTRICTED, HIGHLY_RESTRICTED
    allowed_roles           TEXT[] DEFAULT ARRAY['claims_user','claims_supervisor','medical_reviewer','underwriter'],

    created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_by              VARCHAR(100) NOT NULL,

    CONSTRAINT uq_claim_doc_storage UNIQUE (storage_bucket, storage_key)
);

CREATE INDEX ix_claim_doc_claim ON claim_documents (claim_id);
CREATE INDEX ix_claim_doc_policy ON claim_documents (policy_id);
CREATE INDEX ix_claim_doc_status ON claim_documents (processing_status);
CREATE INDEX ix_claim_doc_received ON claim_documents (received_at);

-- 5. CLAIM EVIDENCE (extracted facts from claim documents)
CREATE TABLE claim_evidence (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id               UUID NOT NULL REFERENCES tenant(id),
    claim_id                UUID NOT NULL,
    document_id             UUID NOT NULL REFERENCES claim_documents(id) ON DELETE CASCADE,

    -- Fact identification
    fact_type               VARCHAR(50) NOT NULL,             -- SMOKING_STATUS, DIAGNOSIS, MEDICATION, etc.
    fact_subtype            VARCHAR(50),                      -- CURRENT_SMOKER, FORMER_SMOKER, etc.
    fact_value              JSONB NOT NULL,                   -- structured value
    fact_display            TEXT,                             -- human-readable

    -- Source location
    page_number             INTEGER,
    section_reference       VARCHAR(200),                     -- e.g. "History of Present Illness"
    excerpt_text            TEXT,                             -- relevant excerpt

    -- Extraction metadata
    extraction_method       VARCHAR(30) NOT NULL,             -- OCR_LLM, MANUAL_ENTRY, STRUCTURED_IMPORT
    extraction_model        VARCHAR(100),                     -- e.g. "gpt-4o-2024-08-06", "gemini-1.5-pro"
    confidence_score        NUMERIC(4,3),                     -- 0.000 - 1.000
    is_verified             BOOLEAN NOT NULL DEFAULT false,
    verified_by             VARCHAR(100),
    verified_at             TIMESTAMPTZ,

    -- Document date (when the clinical event occurred per the document)
    document_date           DATE,                             -- date of service, note date, etc.
    date_confidence         VARCHAR(20),                      -- EXPLICIT, INFERRED, UNKNOWN

    created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_by              VARCHAR(100) NOT NULL,

    CONSTRAINT chk_confidence CHECK (confidence_score IS NULL OR (confidence_score >= 0 AND confidence_score <= 1))
);

CREATE INDEX ix_claim_evidence_claim ON claim_evidence (claim_id);
CREATE INDEX ix_claim_evidence_document ON claim_evidence (document_id);
CREATE INDEX ix_claim_evidence_fact_type ON claim_evidence (fact_type);
CREATE INDEX ix_claim_evidence_doc_date ON claim_evidence (document_date);

-- 6. EVIDENCE COMPARISONS (declaration vs claim evidence)
CREATE TABLE evidence_comparisons (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id               UUID NOT NULL REFERENCES tenant(id),
    claim_id                UUID NOT NULL,
    snapshot_id             UUID NOT NULL REFERENCES underwriting_snapshots(id),
    declaration_id          UUID NOT NULL REFERENCES policy_declarations(id),
    evidence_id             UUID NOT NULL REFERENCES claim_evidence(id),

    -- Comparison result (automated proposal)
    comparison_result       VARCHAR(30) NOT NULL,             -- MATCH, NEEDS_REVIEW, CONFIRMED_DISCREPANCY, NOT_MATERIAL
    confidence_score        NUMERIC(4,3),

    -- Timing analysis
    timing_category         VARCHAR(30),                      -- BEFORE_APPLICATION, AT_APPLICATION, AFTER_ISSUE, UNKNOWN_TIMING
    timing_rationale        TEXT,

    -- Materiality factors (populated during review)
    evidence_reliability    VARCHAR(20),                      -- HIGH, MEDIUM, LOW, UNVERIFIED
    question_relevance      BOOLEAN,                          -- was this question asked at policy time?
    underwriting_impact     VARCHAR(20),                      -- WOULD_CHANGE_TERMS, NO_CHANGE, UNKNOWN
    impact_details          JSONB,                            -- premium change, exclusion, decline, etc.

    -- Reviewer conclusion (separate from automated proposal)
    reviewer_status         VARCHAR(30),                      -- PENDING, CONFIRMED, DISMISSED, ESCALATED
    reviewer_rationale      TEXT,
    reviewed_by             VARCHAR(100),
    reviewed_at             TIMESTAMPTZ,

    created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT uq_comparison_decl_evidence UNIQUE (declaration_id, evidence_id)
);

CREATE INDEX ix_comparison_claim ON evidence_comparisons (claim_id);
CREATE INDEX ix_comparison_snapshot ON evidence_comparisons (snapshot_id);
CREATE INDEX ix_comparison_result ON evidence_comparisons (comparison_result);
CREATE INDEX ix_comparison_reviewer ON evidence_comparisons (reviewer_status);

-- 7. CLAIM REVIEW CASES (discrepancy review workflow)
CREATE TABLE claim_review_cases (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id               UUID NOT NULL REFERENCES tenant(id),
    claim_id                UUID NOT NULL,
    policy_id               UUID NOT NULL,

    -- Case context
    case_number             VARCHAR(50) NOT NULL,             -- human-readable: CR-2024-00123
    title                   VARCHAR(200) NOT NULL,
    description             TEXT,

    -- Workflow state
    status                  VARCHAR(30) NOT NULL DEFAULT 'OPEN', -- OPEN, IN_REVIEW, PENDING_APPROVAL, APPROVED, RETURNED, CLOSED
    priority                VARCHAR(20) NOT NULL DEFAULT 'NORMAL', -- LOW, NORMAL, HIGH, URGENT

    -- Assignment
    assigned_to             VARCHAR(100),                     -- claims user
    assigned_at             TIMESTAMPTZ,
    specialist_reviewers    TEXT[] DEFAULT '{}',              -- underwriter, medical_reviewer usernames

    -- Materiality assessment (structured)
    materiality_factors     JSONB DEFAULT '{}',               -- timing, reliability, relevance, impact, jurisdiction, claimant_explanation
    materiality_conclusion  VARCHAR(30),                      -- MATERIAL, NOT_MATERIAL, INCONCLUSIVE
    materiality_rationale   TEXT,
    assessed_by             VARCHAR(100),
    assessed_at             TIMESTAMPTZ,

    -- Recommendation
    recommendation          VARCHAR(30),                      -- PAY, INVESTIGATE_FURTHER, APPLY_REMEDY, DECLINE
    recommendation_rationale TEXT,
    recommended_by          VARCHAR(100),
    recommended_at          TIMESTAMPTZ,

    -- Approval workflow
    approval_required       BOOLEAN NOT NULL DEFAULT true,
    approval_threshold      VARCHAR(30),                      -- CLAIMS_SUPERVISOR, LEGAL, CHIEF_UW, etc.
    approved_by             VARCHAR(100),
    approved_at             TIMESTAMPTZ,
    approval_rationale      TEXT,
    approval_decision       VARCHAR(30),                      -- APPROVED_RECOMMENDATION, RETURNED, INVESTIGATE_MORE

    -- Final outcome
    final_outcome           VARCHAR(30),                      -- PAID, DENIED, WITHDRAWN, SETTLED
    outcome_rationale       TEXT,
    outcome_by              VARCHAR(100),
    outcome_at              TIMESTAMPTZ,

    -- Contestability tracking
    contestability_months   INTEGER,                          -- from product config
    is_within_contestability BOOLEAN,

    -- Timestamps
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_by              VARCHAR(100) NOT NULL,
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    closed_at               TIMESTAMPTZ,

    CONSTRAINT uq_review_case_number UNIQUE (tenant_id, case_number)
);

CREATE INDEX ix_review_claim ON claim_review_cases (claim_id);
CREATE INDEX ix_review_policy ON claim_review_cases (policy_id);
CREATE INDEX ix_review_status ON claim_review_cases (status);
CREATE INDEX ix_review_assigned ON claim_review_cases (assigned_to);
CREATE INDEX ix_review_created ON claim_review_cases (created_at);

-- Link review cases to comparisons
CREATE TABLE claim_review_comparisons (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    review_case_id          UUID NOT NULL REFERENCES claim_review_cases(id) ON DELETE CASCADE,
    comparison_id           UUID NOT NULL REFERENCES evidence_comparisons(id) ON DELETE CASCADE,
    added_at                TIMESTAMPTZ NOT NULL DEFAULT now(),
    added_by                VARCHAR(100) NOT NULL,
    CONSTRAINT uq_review_comparison UNIQUE (review_case_id, comparison_id)
);

CREATE INDEX ix_rc_comparison ON claim_review_comparisons (comparison_id);

-- 8. CLAIM AUDIT EVENTS (append-only immutable audit trail)
CREATE TABLE claim_audit_events (
    id                      BIGSERIAL PRIMARY KEY,
    tenant_id               UUID NOT NULL REFERENCES tenant(id),
    claim_id                UUID NOT NULL,

    -- Actor
    actor_id                VARCHAR(100) NOT NULL,            -- user ID or system identifier
    actor_role              VARCHAR(50),
    actor_ip                INET,

    -- Action
    action                  VARCHAR(50) NOT NULL,             -- VIEW, DOWNLOAD, COMPARE, OVERRIDE, DECIDE, APPROVE, etc.
    object_type             VARCHAR(50) NOT NULL,             -- SNAPSHOT, DECLARATION, EVIDENCE, COMPARISON, REVIEW_CASE, DOCUMENT
    object_id               UUID NOT NULL,

    -- State change
    before_hash             VARCHAR(64),                      -- SHA-256 of object state before
    after_hash              VARCHAR(64),                      -- SHA-256 of object state after
    change_summary          TEXT,                             -- human-readable description

    -- Context
    reason                  TEXT,                             -- required for DECIDE, APPROVE, OVERRIDE
    correlation_id          UUID,                             -- link related events (e.g. review workflow)

    -- Timestamp
    occurred_at             TIMESTAMPTZ NOT NULL DEFAULT now(),

    -- Immutability: no UPDATE/DELETE allowed via RLS policy
    CONSTRAINT chk_audit_action CHECK (action IN (
        'VIEW', 'DOWNLOAD', 'COMPARE', 'OVERRIDE', 'DECIDE', 'APPROVE',
        'RETURN', 'ESCALATE', 'CREATE', 'UPDATE', 'EXTRACT', 'VERIFY',
        'ASSIGN', 'NOTE_ADD', 'EXPORT', 'REDACT'
    ))
);

CREATE INDEX ix_audit_claim ON claim_audit_events (claim_id);
CREATE INDEX ix_audit_actor ON claim_audit_events (actor_id);
CREATE INDEX ix_audit_action ON claim_audit_events (action);
CREATE INDEX ix_audit_object ON claim_audit_events (object_type, object_id);
CREATE INDEX ix_audit_occurred ON claim_audit_events (occurred_at);
CREATE INDEX ix_audit_correlation ON claim_audit_events (correlation_id);

-- RLS POLICIES FOR SENSITIVE DATA ACCESS

-- Enable RLS on sensitive tables
ALTER TABLE claim_documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE claim_evidence ENABLE ROW LEVEL SECURITY;
ALTER TABLE evidence_comparisons ENABLE ROW LEVEL SECURITY;
ALTER TABLE claim_review_cases ENABLE ROW LEVEL SECURITY;
ALTER TABLE claim_audit_events ENABLE ROW LEVEL SECURITY;

-- Policy: users can only access their tenant's data
CREATE POLICY claim_docs_tenant_isolation ON claim_documents
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);

CREATE POLICY claim_evidence_tenant_isolation ON claim_evidence
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);

CREATE POLICY evidence_comparisons_tenant_isolation ON evidence_comparisons
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);

CREATE POLICY claim_review_cases_tenant_isolation ON claim_review_cases
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);

CREATE POLICY claim_audit_events_tenant_isolation ON claim_audit_events
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);

-- Policy: sensitivity-based access for documents/evidence
-- Users with 'medical_reviewer' or 'underwriter' role can see RESTRICTED/HIGHLY_RESTRICTED
-- Others see only PUBLIC/INTERNAL (enforced at application layer via sensitivity_level check)

-- Function to check if user has sensitive data access
CREATE OR REPLACE FUNCTION has_sensitive_access() RETURNS BOOLEAN
LANGUAGE plpgsql SECURITY DEFINER AS $$
DECLARE
    user_roles TEXT[];
BEGIN
    user_roles := current_setting('app.current_user_roles', true)::TEXT[];
    RETURN user_roles && ARRAY['medical_reviewer', 'underwriter', 'claims_supervisor', 'compliance_auditor'];
END;
$$;

-- Trigger to prevent updates/deletes on audit events
CREATE OR REPLACE FUNCTION prevent_audit_mutation() RETURNS TRIGGER
LANGUAGE plpgsql SECURITY DEFINER AS $$
BEGIN
    RAISE EXCEPTION 'Audit events are immutable - cannot %', TG_OP;
END;
$$;

CREATE TRIGGER trg_audit_immutable
    BEFORE UPDATE OR DELETE ON claim_audit_events
    FOR EACH ROW EXECUTE FUNCTION prevent_audit_mutation();

-- Auto-update updated_at on review cases
CREATE OR REPLACE FUNCTION update_updated_at() RETURNS TRIGGER
LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_review_case_updated
    BEFORE UPDATE ON claim_review_cases
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();

-- Grant permissions
GRANT SELECT, INSERT ON underwriting_snapshots TO riskuw_app;
GRANT SELECT, INSERT ON policy_declarations TO riskuw_app;
GRANT SELECT, INSERT ON rule_results TO riskuw_app;
GRANT SELECT, INSERT, UPDATE ON claim_documents TO riskuw_app;
GRANT SELECT, INSERT, UPDATE ON claim_evidence TO riskuw_app;
GRANT SELECT, INSERT, UPDATE ON evidence_comparisons TO riskuw_app;
GRANT SELECT, INSERT, UPDATE ON claim_review_cases TO riskuw_app;
GRANT SELECT, INSERT ON claim_review_comparisons TO riskuw_app;
GRANT SELECT, INSERT ON claim_audit_events TO riskuw_app;