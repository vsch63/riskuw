-- ════════════════════════════════════════════════════════════════════════════
-- V081__consent_management.sql
-- Consent Management for DPDP/IRDAI/GDPR Compliance (Task 8)
-- Tracks granular consent per applicant, per purpose, with versioning and audit trail
-- ════════════════════════════════════════════════════════════════════════════

-- ── 1. Consent Purpose Registry (defines valid consent purposes) ─────────────────────
CREATE TABLE public.consent_purpose (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code                VARCHAR(40) NOT NULL UNIQUE,          -- e.g., 'UNDERWRITING', 'MARKETING', 'CLAIMS', 'ANALYTICS', 'REGULATORY'
    name                VARCHAR(100) NOT NULL,
    description         TEXT,
    legal_basis         VARCHAR(40),                          -- 'CONSENT', 'CONTRACT', 'LEGAL_OBLIGATION', 'VITAL_INTERESTS', 'PUBLIC_TASK', 'LEGITIMATE_INTEREST'
    is_required         BOOLEAN NOT NULL DEFAULT false,       -- if true, cannot be withdrawn (e.g., regulatory)
    display_order       INTEGER NOT NULL DEFAULT 0,
    is_active           BOOLEAN NOT NULL DEFAULT true,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_consent_purpose_active ON public.consent_purpose(is_active) WHERE is_active = true;

-- Seed standard consent purposes
INSERT INTO public.consent_purpose (code, name, description, legal_basis, is_required, display_order) VALUES
('UNDERWRITING',   'Underwriting & Risk Assessment', 'Process health, financial, and lifestyle data for insurance underwriting decisions', 'CONTRACT', true, 10),
('CLAIMS',         'Claims Processing', 'Process data for claims adjudication and settlement', 'CONTRACT', true, 20),
('REGULATORY',     'Regulatory Reporting', 'Share data with IRDAI and other regulators as legally required', 'LEGAL_OBLIGATION', true, 30),
('MARKETING',      'Marketing Communications', 'Send promotional offers, product updates, and newsletters', 'CONSENT', false, 40),
('ANALYTICS',      'Analytics & Product Improvement', 'Use anonymized data for product development and risk modeling', 'LEGITIMATE_INTEREST', false, 50),
('THIRD_PARTY',    'Third-Party Data Sharing', 'Share data with reinsurers, service providers, and partners', 'CONSENT', false, 60),
('PROFILING',      'Automated Profiling', 'Automated decision-making including risk scoring and premium calculation', 'CONSENT', false, 70)
ON CONFLICT (code) DO NOTHING;

-- ── 2. Consent Request (individual consent grants/withdrawals per applicant) ───────────
CREATE TABLE public.consent_request (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id           UUID NOT NULL REFERENCES tenant(id) ON DELETE CASCADE,
    applicant_ref       VARCHAR(100) NOT NULL,                -- applicant reference
    purpose_code        VARCHAR(40) NOT NULL REFERENCES consent_purpose(code),
    status              VARCHAR(20) NOT NULL DEFAULT 'GRANTED', -- 'GRANTED', 'WITHDRAWN', 'EXPIRED', 'PENDING'
    consent_version     VARCHAR(20) NOT NULL DEFAULT '1.0',   -- version of consent form/policy
    method              VARCHAR(30) NOT NULL DEFAULT 'WEB_FORM', -- 'WEB_FORM', 'API', 'PAPER', 'VOICE', 'IMPLIED'
    granted_at          TIMESTAMPTZ,
    withdrawn_at        TIMESTAMPTZ,
    expires_at          TIMESTAMPTZ,                          -- optional expiry
    ip_address          INET,
    user_agent          TEXT,
    evidence_ref        VARCHAR(200),                         -- reference to signed document, recording, etc.
    notes               TEXT,
    created_by          VARCHAR(100),                         -- who recorded this (applicant, agent, admin)
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_consent_request_tenant_applicant ON public.consent_request(tenant_id, applicant_ref);
CREATE INDEX idx_consent_request_purpose ON public.consent_request(purpose_code);
CREATE INDEX idx_consent_request_status ON public.consent_request(status);

-- ── 3. Consent Log (immutable audit trail of all consent changes) ────────────────────
CREATE TABLE public.consent_log (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    consent_request_id  UUID NOT NULL REFERENCES consent_request(id) ON DELETE CASCADE,
    tenant_id           UUID NOT NULL REFERENCES tenant(id) ON DELETE CASCADE,
    applicant_ref       VARCHAR(100) NOT NULL,
    purpose_code        VARCHAR(40) NOT NULL,
    previous_status     VARCHAR(20),
    new_status          VARCHAR(20) NOT NULL,
    changed_by          VARCHAR(100) NOT NULL,
    change_reason       TEXT,
    change_method       VARCHAR(30),                          -- how the change was made
    ip_address          INET,
    user_agent          TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_consent_log_request ON public.consent_log(consent_request_id);
CREATE INDEX idx_consent_log_tenant_applicant ON public.consent_log(tenant_id, applicant_ref, created_at DESC);

-- ── 4. Consent Policy Version (tracks consent form/policy versions) ───────────────────
CREATE TABLE public.consent_policy_version (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id           UUID NOT NULL REFERENCES tenant(id) ON DELETE CASCADE,
    version             VARCHAR(20) NOT NULL,
    title               VARCHAR(200) NOT NULL,
    content             TEXT NOT NULL,                        -- full consent text (HTML/Markdown)
    purposes            VARCHAR(40)[],                        -- array of purpose codes this version covers
    effective_from      DATE NOT NULL DEFAULT CURRENT_DATE,
    effective_to        DATE,                                 -- null = current
    is_active           BOOLEAN NOT NULL DEFAULT true,
    created_by          VARCHAR(100),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX uq_consent_policy_version_tenant_version ON public.consent_policy_version(tenant_id, version);
CREATE INDEX idx_consent_policy_version_active ON public.consent_policy_version(tenant_id, is_active) WHERE is_active = true;

-- ── 5. Triggers ───────────────────────────────────────────────────────────────────────
DROP TRIGGER IF EXISTS trg_consent_purpose_updated ON public.consent_purpose;
CREATE TRIGGER trg_consent_purpose_updated
    BEFORE UPDATE ON public.consent_purpose
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_consent_request_updated ON public.consent_request;
CREATE TRIGGER trg_consent_request_updated
    BEFORE UPDATE ON public.consent_request
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_consent_policy_version_updated ON public.consent_policy_version;
CREATE TRIGGER trg_consent_policy_version_updated
    BEFORE UPDATE ON public.consent_policy_version
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ── 6. RLS Policies ───────────────────────────────────────────────────────────────────
ALTER TABLE public.consent_purpose ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.consent_request ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.consent_log ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.consent_policy_version ENABLE ROW LEVEL SECURITY;

-- consent_purpose: global read for authenticated users
DROP POLICY IF EXISTS pol_consent_purpose_read ON public.consent_purpose;
CREATE POLICY pol_consent_purpose_read ON public.consent_purpose
    FOR SELECT USING (true);

-- consent_request: tenant isolation
DROP POLICY IF EXISTS pol_consent_request_tenant_isolation ON public.consent_request;
CREATE POLICY pol_consent_request_tenant_isolation ON public.consent_request
    FOR ALL USING (tenant_id = (current_setting('app.current_tenant_id'::text))::uuid)
    WITH CHECK (tenant_id = (current_setting('app.current_tenant_id'::text))::uuid);

-- consent_log: tenant isolation
DROP POLICY IF EXISTS pol_consent_log_tenant_isolation ON public.consent_log;
CREATE POLICY pol_consent_log_tenant_isolation ON public.consent_log
    FOR ALL USING (tenant_id = (current_setting('app.current_tenant_id'::text))::uuid)
    WITH CHECK (tenant_id = (current_setting('app.current_tenant_id'::text))::uuid);

-- consent_policy_version: tenant isolation
DROP POLICY IF EXISTS pol_consent_policy_version_tenant_isolation ON public.consent_policy_version;
CREATE POLICY pol_consent_policy_version_tenant_isolation ON public.consent_policy_version
    FOR ALL USING (tenant_id = (current_setting('app.current_tenant_id'::text))::uuid)
    WITH CHECK (tenant_id = (current_setting('app.current_tenant_id'::text))::uuid);

-- ── 7. Comments ───────────────────────────────────────────────────────────────────────
COMMENT ON TABLE public.consent_purpose IS
    'Registry of valid consent purposes. is_required=true means consent cannot be withdrawn (legal obligation).';
COMMENT ON TABLE public.consent_request IS
    'Individual consent grants/withdrawals per applicant per purpose. Supports DPDP Sec 6, GDPR Art 7.';
COMMENT ON TABLE public.consent_log IS
    'Immutable audit trail of all consent status changes. Required for DPDP/GDPR accountability.';
COMMENT ON TABLE public.consent_policy_version IS
    'Versioned consent forms/policies per tenant. Applicants consent to a specific version.';
COMMENT ON COLUMN public.consent_request.method IS
    'How consent was obtained: WEB_FORM, API, PAPER, VOICE, IMPLIED.';
COMMENT ON COLUMN public.consent_request.consent_version IS
    'Version of the consent policy/form the applicant agreed to.';