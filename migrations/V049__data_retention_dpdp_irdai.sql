-- ════════════════════════════════════════════════════════════════════════════
-- V049__data_retention_dpdp_irdai.sql
-- Data retention policies + PII registry for DPDP Act 2023 + IRDAI compliance.
-- Per-country, per-entity-type. IRDAI (India) overrides enforce minimum retention.
-- ════════════════════════════════════════════════════════════════════════════

-- ── 1. Data Retention Policy (per country, per entity type) ──────────────────────
CREATE TABLE public.data_retention_policy (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    country_code        VARCHAR(3)  NOT NULL,          -- ISO 3166-1 alpha-3
    entity_type         VARCHAR(60) NOT NULL,          -- e.g. 'uw_decision', 'audit_trail', 'applicant'
    retention_years     INTEGER     NOT NULL,          -- required retention period
    legal_basis         VARCHAR(100),                  -- 'IRDAI', 'DPDP', 'GDPR', 'LOCAL_LAW', 'CONTRACT'
    is_mandatory        BOOLEAN     NOT NULL DEFAULT true,  -- if true, cannot be shortened by tenant
    description         TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (country_code, entity_type)
);
CREATE INDEX idx_retention_policy_country ON public.data_retention_policy(country_code);

-- Seed IRDAI minimum retentions (India = 'IND')
-- IRDAI requires 5-7 years for policy records; we default to 7 for core entities
INSERT INTO public.data_retention_policy (country_code, entity_type, retention_years, legal_basis, is_mandatory, description) VALUES
-- Core underwriting entities (IRDAI)
('IND', 'uw_decision',        7, 'IRDAI', true, 'Underwriting decision records — IRDAI 5-7yr minimum'),
('IND', 'applicant',          7, 'IRDAI', true, 'Applicant PII + medical/financial data — IRDAI minimum'),
('IND', 'policy_record',      7, 'IRDAI', true, 'Issued policy records — IRDAI 7yr'),
('IND', 'reinsurance_slip',   7, 'IRDAI', true, 'Reinsurance cession slips — IRDAI'),
('IND', 'claim_record',       7, 'IRDAI', true, 'Claim records — IRDAI'),

-- Audit trail (IRDAI + general compliance)
('IND', 'audit_trail',        7, 'IRDAI', true, 'Audit trail — IRDAI + DPDP accountability'),

-- Config / admin entities (shorter, but IRDAI may require longer)
('IND', 'custom_rules',       7, 'IRDAI', true, 'Custom underwriting rules — IRDAI'),
('IND', 'formula',            7, 'IRDAI', true, 'Formula engine definitions — IRDAI'),
('IND', 'product_config',     7, 'IRDAI', true, 'Product rule assignments — IRDAI'),

-- Non-India defaults (GDPR-style: shorter, configurable)
('GBR', 'audit_trail',        6, 'GDPR', false, 'UK audit trail — UK GDPR accountability'),
('USA', 'audit_trail',        7, 'LOCAL_LAW', false, 'US audit trail — SOX/state requirements'),
('CAN', 'audit_trail',        7, 'LOCAL_LAW', false, 'Canada audit trail — PIPEDA'),
('AUS', 'audit_trail',        7, 'LOCAL_LAW', false, 'Australia audit trail — Privacy Act'),

-- Generic fallback (applied if no country-specific rule exists)
('XXX', 'audit_trail',        3, 'CONTRACT', false, 'Default audit retention'),
('XXX', 'uw_decision',        3, 'CONTRACT', false, 'Default decision retention'),
('XXX', 'applicant',          3, 'CONTRACT', false, 'Default applicant retention')
ON CONFLICT (country_code, entity_type) DO NOTHING;

-- ── 2. PII Field Registry (what fields are personal data, per table) ──────────────
CREATE TABLE public.pii_field_registry (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    table_name          VARCHAR(60) NOT NULL,
    column_name         VARCHAR(60) NOT NULL,
    pii_category        VARCHAR(40) NOT NULL,        -- 'IDENTITY', 'CONTACT', 'HEALTH', 'FINANCIAL', 'BIOMETRIC', 'LOCATION'
    sensitivity         VARCHAR(20) NOT NULL DEFAULT 'HIGH',  -- 'HIGH', 'MEDIUM', 'LOW'
    is_direct_identifier BOOLEAN    NOT NULL DEFAULT false,  -- can directly identify a person
    description         TEXT,
    applies_to_countries VARCHAR(3)[],               -- NULL = all countries; else list of ISO codes
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (table_name, column_name)
);
CREATE INDEX idx_pii_registry_table ON public.pii_field_registry(table_name);

-- Seed PII fields for core tables
INSERT INTO public.pii_field_registry (table_name, column_name, pii_category, sensitivity, is_direct_identifier, description, applies_to_countries) VALUES
-- uw_decision / applicant
('uw_decision',      'applicant_name',    'IDENTITY',   'HIGH', true,  'Full legal name',           NULL),
('uw_decision',      'applicant_email',   'CONTACT',    'HIGH', true,  'Email address',             NULL),
('uw_decision',      'applicant_phone',   'CONTACT',    'HIGH', true,  'Phone number',              NULL),
('uw_decision',      'pan_number',        'IDENTITY',   'HIGH', true,  'PAN (India tax ID)',        ARRAY['IND']),
('uw_decision',      'aadhaar_hash',      'IDENTITY',   'HIGH', true,  'Aadhaar hash (India)',      ARRAY['IND']),
('uw_decision',      'passport_number',   'IDENTITY',   'HIGH', true,  'Passport number',           NULL),
('uw_decision',      'date_of_birth',     'IDENTITY',   'HIGH', true,  'Date of birth',             NULL),
('uw_decision',      'gender',            'IDENTITY',   'MEDIUM', false, 'Gender',                   NULL),
('uw_decision',      'address_line1',     'LOCATION',   'HIGH', false, 'Residential address',       NULL),
('uw_decision',      'address_city',      'LOCATION',   'MEDIUM', false, 'City',                     NULL),
('uw_decision',      'address_state',     'LOCATION',   'MEDIUM', false, 'State/province',           NULL),
('uw_decision',      'address_pincode',   'LOCATION',   'MEDIUM', false, 'Postal code',              NULL),
('uw_decision',      'address_country',   'LOCATION',   'MEDIUM', false, 'Country',                  NULL),

-- Health / medical (HIGH sensitivity)
('uw_decision',      'bmi',               'HEALTH',     'HIGH', false, 'Body mass index',           NULL),
('uw_decision',      'diabetes_type',     'HEALTH',     'HIGH', false, 'Diabetes diagnosis',        NULL),
('uw_decision',      'heart_condition',   'HEALTH',     'HIGH', false, 'Cardiac condition',         NULL),
('uw_decision',      'cancer_status',     'HEALTH',     'HIGH', false, 'Cancer history',            NULL),
('uw_decision',      'hiv_positive',      'HEALTH',     'HIGH', false, 'HIV status',                NULL),
('uw_decision',      'systolic_bp',       'HEALTH',     'HIGH', false, 'Blood pressure',            NULL),
('uw_decision',      'diastolic_bp',      'HEALTH',     'HIGH', false, 'Blood pressure',            NULL),
('uw_decision',      'cholesterol',       'HEALTH',     'HIGH', false, 'Cholesterol level',         NULL),
('uw_decision',      'hdl',               'HEALTH',     'HIGH', false, 'HDL cholesterol',           NULL),
('uw_decision',      'ldl',               'HEALTH',     'HIGH', false, 'LDL cholesterol',           NULL),
('uw_decision',      'egfr',              'HEALTH',     'HIGH', false, 'Kidney function (eGFR)',    NULL),
('uw_decision',      'a1c',               'HEALTH',     'HIGH', false, 'HbA1c (diabetes marker)',   NULL),

-- Financial
('uw_decision',      'annual_income',     'FINANCIAL',  'HIGH', false, 'Annual income',             NULL),
('uw_decision',      'existing_coverage', 'FINANCIAL',  'MEDIUM', false, 'Existing insurance coverage', NULL),
('uw_decision',      'face_amount',       'FINANCIAL',  'MEDIUM', false, 'Sum assured / face amount', NULL),
('uw_decision',      'occupation_class',  'FINANCIAL',  'MEDIUM', false, 'Occupation class',          NULL),

-- Lifestyle / behavioral
('uw_decision',      'tobacco_status',    'HEALTH',     'HIGH', false, 'Tobacco use',               NULL),
('uw_decision',      'alcohol_use',       'HEALTH',     'HIGH', false, 'Alcohol consumption',       NULL),
('uw_decision',      'hazardous_activity','HEALTH',     'MEDIUM', false, 'Hazardous hobbies/activities', NULL),
('uw_decision',      'dui_count',         'LEGAL',      'HIGH', false, 'DUI convictions',           NULL),
('uw_decision',      'major_violation_count','LEGAL',  'HIGH', false, 'Major driving violations',  NULL),

-- audit_trail (contains PII in entity_ref, before_state, after_state)
('audit_trail',      'entity_ref',        'IDENTITY',   'HIGH', true,  'References applicant/entity', NULL),
('audit_trail',      'before_state',      'IDENTITY',   'HIGH', false, 'JSON may contain PII',      NULL),
('audit_trail',      'after_state',       'IDENTITY',   'HIGH', false, 'JSON may contain PII',      NULL),
('audit_trail',      'actor_username',    'IDENTITY',   'MEDIUM', true,  'Acting user',              NULL),
('audit_trail',      'actor_ip',          'LOCATION',   'MEDIUM', false, 'Actor IP address',         NULL),

-- uw_user (platform users)
('uw_user',          'username',          'IDENTITY',   'HIGH', true,  'Login username',             NULL),
('uw_user',          'email',             'CONTACT',    'HIGH', true,  'Email address',              NULL),
('uw_user',          'phone',             'CONTACT',    'HIGH', true,  'Phone number',               NULL),
('uw_user',          'full_name',         'IDENTITY',   'HIGH', true,  'Full name',                  NULL),

-- product_config / custom_rules (may embed applicant data in conditions)
('product_rules',    'overrides',         'FINANCIAL',  'MEDIUM', false, 'Rule overrides (may contain PII)', NULL),
('custom_rules',     'conditions',        'HEALTH',     'HIGH', false, 'Rule conditions (may contain PII)', NULL)
ON CONFLICT (table_name, column_name) DO NOTHING;

-- ── 3. Retention Job Log (track automated cleanup runs) ───────────────────────────
CREATE TABLE public.retention_job_log (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id           UUID NOT NULL,
    entity_type         VARCHAR(60) NOT NULL,
    country_code        VARCHAR(3)  NOT NULL,
    retention_years     INTEGER     NOT NULL,
    records_affected    INTEGER     NOT NULL DEFAULT 0,
    status              VARCHAR(20) NOT NULL,          -- 'SUCCESS', 'PARTIAL', 'FAILED', 'SKIPPED_MANDATORY'
    error_message       TEXT,
    started_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at        TIMESTAMPTZ
);
CREATE INDEX idx_retention_job_log_tenant ON public.retention_job_log(tenant_id, started_at DESC);

-- ── 4. Right-to-Erasure Requests (DPDP Section 12 / GDPR Article 17) ────────────
CREATE TABLE public.erasure_request (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id           UUID NOT NULL,
    applicant_ref       VARCHAR(100) NOT NULL,         -- the data subject reference
    requestor_email     VARCHAR(200) NOT NULL,
    requestor_role      VARCHAR(40),                   -- 'DATA_SUBJECT', 'AUTHORIZED_REP', 'AUTHORITY'
    status              VARCHAR(20) NOT NULL DEFAULT 'PENDING',  -- 'PENDING', 'REVIEWING', 'APPROVED', 'REJECTED', 'EXECUTED', 'BLOCKED_IRDAI'
    country_code        VARCHAR(3)  NOT NULL,
    legal_basis         VARCHAR(100),                  -- 'DPDP_S12', 'GDPR_A17', 'OTHER'
    irdai_override      BOOLEAN     NOT NULL DEFAULT false,  -- if true, IRDAI retention blocked erasure
    irdai_reason        TEXT,                          -- why IRDAI blocks this request
    requested_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    reviewed_at         TIMESTAMPTZ,
    reviewed_by         VARCHAR(100),
    executed_at         TIMESTAMPTZ,
    executed_by         VARCHAR(100),
    notes               TEXT
);
CREATE INDEX idx_erasure_request_tenant ON public.erasure_request(tenant_id, requested_at DESC);
CREATE INDEX idx_erasure_request_status ON public.erasure_request(status);

-- ── 5. Tenant Compliance Config (per-tenant overrides / opt-ins) ──────────────────
CREATE TABLE public.tenant_compliance_config (
    tenant_id           UUID PRIMARY KEY REFERENCES tenant(id) ON DELETE CASCADE,
    -- DPDP / GDPR
    dpdp_enabled        BOOLEAN     NOT NULL DEFAULT true,    -- honor erasure requests
    gdpr_enabled        BOOLEAN     NOT NULL DEFAULT false,   -- honor GDPR rights if EU data subjects
    -- IRDAI (India-specific)
    irdai_mode          VARCHAR(20) NOT NULL DEFAULT 'AUTO',  -- 'AUTO' (by country), 'ENABLED', 'DISABLED'
    -- Retention overrides (can only EXTEND, never shorten mandatory minimums)
    retention_override_years JSONB,          -- {"audit_trail": 10, "uw_decision": 10}
    -- Encryption
    encryption_at_rest  BOOLEAN     NOT NULL DEFAULT true,    -- documented posture
    encryption_in_transit BOOLEAN    NOT NULL DEFAULT true,
    -- Consent
    consent_required    BOOLEAN     NOT NULL DEFAULT true,    -- require consent for processing
    consent_version     VARCHAR(20) NOT NULL DEFAULT '1.0',
    -- Metadata
    updated_by          VARCHAR(100),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ── 6. Triggers ───────────────────────────────────────────────────────────────────
DROP TRIGGER IF EXISTS trg_retention_policy_updated ON public.data_retention_policy;
CREATE TRIGGER trg_retention_policy_updated
    BEFORE UPDATE ON public.data_retention_policy
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_tenant_compliance_updated ON public.tenant_compliance_config;
CREATE TRIGGER trg_tenant_compliance_updated
    BEFORE UPDATE ON public.tenant_compliance_config
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ── 7. Comments ───────────────────────────────────────────────────────────────────
COMMENT ON TABLE public.data_retention_policy IS
    'Per-country, per-entity retention minimums. IRDAI (IND) rows are mandatory (is_mandatory=true).';
COMMENT ON TABLE public.pii_field_registry IS
    'Catalog of PII fields per table. Used for DPDP/GDPR transparency and erasure targeting.';
COMMENT ON TABLE public.erasure_request IS
    'Data subject erasure requests (DPDP Sec 12 / GDPR Art 17). IRDAI mandatory retention blocks execution.';
COMMENT ON TABLE public.tenant_compliance_config IS
    'Per-tenant compliance posture. IRDAI mode AUTO = derives from tenant.default_country=IND.';
COMMENT ON COLUMN public.data_retention_policy.is_mandatory IS
    'If true, tenant cannot reduce retention below this value (IRDAI statutory minimum).';
COMMENT ON COLUMN public.erasure_request.irdai_override IS
    'If true, request was blocked because IRDAI mandatory retention applies to this entity.';
