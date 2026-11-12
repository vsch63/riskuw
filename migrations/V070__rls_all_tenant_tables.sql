/*
 * V070__rls_all_tenant_tables.sql
 * Enable Row Level Security on ALL tenant-scoped tables.
 * Extends V040-V043 tenant-scoping sweep and V060/V061 claims RLS.
 *
 * Tables covered:
 *   V001 (20 core tables): aps_request, audit_event, batch_job, batch_record,
 *     custom_rule_history, custom_uw_rule, error_code, letter_template,
 *     premium_rate_table, product, product_build_tables, product_decision_thresholds,
 *     product_rule_config_audit, product_rule_configs, rule_approval,
 *     scheduled_batch_job, system_config, tenant_audit, tenant_rule_config, tenant_usage
 *   V025 (2 formula tables): uw_reference_table, uw_reference_table_row
 *   V039 (3 config tables): config_policy, config_policy_rate, config_formula_drift_column
 *   V040 (2): applicant_master, batch_job_records
 *   V041 (2): policy_admin_queue, member_upload_log
 *   V042 (1): products
 *   V043 (2): sso_provider, sso_flow
 *   V047 (2): rule_bundle, rule_bundle_rule
 *   V049 (4): retention_job_log, erasure_request, tenant_compliance_config, data_retention_policy
 *   V050 (1): ri_reinsurer
 *   V052 (1): uw_submission_idempotency
 *   V053 (1): uw_evidence_capture
 *   V057 (2): medical_documents, medical_extractions
 *   V060/61 (8) - ALREADY HAVE RLS: underwriting_snapshots, policy_declarations,
 *     rule_results, claim_documents, claim_evidence, evidence_comparisons,
 *     claim_review_cases, claim_audit_events, claim_review_comparisons
 *
 * Excluded (no tenant_id or special type): tenant, uw_user, uw_case, uw_decision,
 *   application, batch_jobs, audit_trail, login_attempts, mfa_config, notification_*,
 *   smtp_config, output_interface_config, physicians, state_codes, rate_limit_config,
 *   integration_config (tenant_id is VARCHAR not UUID)
 */

-- ============================================================
-- 1. GLOBAL: has_sensitive_access() function (promoted from V061)
-- ============================================================
CREATE OR REPLACE FUNCTION public.has_sensitive_access() RETURNS BOOLEAN
LANGUAGE plpgsql SECURITY DEFINER AS $$
DECLARE
    user_roles TEXT[];
BEGIN
    user_roles := current_setting('app.current_user_roles', true)::TEXT[];
    RETURN user_roles && ARRAY['medical_reviewer', 'underwriter', 'claims_supervisor', 'compliance_auditor'];
END;
$$;

GRANT EXECUTE ON FUNCTION public.has_sensitive_access() TO riskuw_app;

-- ============================================================
-- 2. ENSURE riskuw_app ROLE EXISTS
-- ============================================================
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'riskuw_app') THEN
        CREATE ROLE riskuw_app NOLOGIN;
    END IF;
END $$;

-- ============================================================
-- 3. GRANT USAGE ON ALL SEQUENCES (for serial/bigserial ID columns)
-- ============================================================
-- This must be done before RLS policies are tested, as INSERT requires sequence access
DO $$
DECLARE
    seq_record RECORD;
BEGIN
    FOR seq_record IN
        SELECT schemaname, sequencename
        FROM pg_sequences
        WHERE schemaname = 'public'
    LOOP
        EXECUTE format('GRANT USAGE, SELECT ON SEQUENCE %I.%I TO riskuw_app', seq_record.schemaname, seq_record.sequencename);
    END LOOP;
END $$;

-- ============================================================
-- 3. V001 CORE TABLES (20 tables)
-- ============================================================

-- aps_request
ALTER TABLE public.aps_request ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS aps_request_tenant_isolation ON public.aps_request;
CREATE POLICY aps_request_tenant_isolation ON public.aps_request
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
GRANT SELECT, INSERT, UPDATE, DELETE ON public.aps_request TO riskuw_app;

-- audit_event
ALTER TABLE public.audit_event ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS audit_event_tenant_isolation ON public.audit_event;
CREATE POLICY audit_event_tenant_isolation ON public.audit_event
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
GRANT SELECT, INSERT, UPDATE, DELETE ON public.audit_event TO riskuw_app;

-- batch_job - DROPPED by V032 (superseded by batch_jobs)
-- batch_jobs table from V001 does not have tenant_id column (tenant scoping via batch_job_records)

-- batch_record
ALTER TABLE public.batch_record ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS batch_record_tenant_isolation ON public.batch_record;
CREATE POLICY batch_record_tenant_isolation ON public.batch_record
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
GRANT SELECT, INSERT, UPDATE, DELETE ON public.batch_record TO riskuw_app;

-- custom_rule_history
ALTER TABLE public.custom_rule_history ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS custom_rule_history_tenant_isolation ON public.custom_rule_history;
CREATE POLICY custom_rule_history_tenant_isolation ON public.custom_rule_history
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
GRANT SELECT, INSERT, UPDATE, DELETE ON public.custom_rule_history TO riskuw_app;

-- custom_uw_rule
ALTER TABLE public.custom_uw_rule ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS custom_uw_rule_tenant_isolation ON public.custom_uw_rule;
CREATE POLICY custom_uw_rule_tenant_isolation ON public.custom_uw_rule
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
GRANT SELECT, INSERT, UPDATE, DELETE ON public.custom_uw_rule TO riskuw_app;

-- error_code
ALTER TABLE public.error_code ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS error_code_tenant_isolation ON public.error_code;
CREATE POLICY error_code_tenant_isolation ON public.error_code
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
GRANT SELECT, INSERT, UPDATE, DELETE ON public.error_code TO riskuw_app;

-- letter_template
ALTER TABLE public.letter_template ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS letter_template_tenant_isolation ON public.letter_template;
CREATE POLICY letter_template_tenant_isolation ON public.letter_template
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
GRANT SELECT, INSERT, UPDATE, DELETE ON public.letter_template TO riskuw_app;

-- premium_rate_table
ALTER TABLE public.premium_rate_table ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS premium_rate_table_tenant_isolation ON public.premium_rate_table;
CREATE POLICY premium_rate_table_tenant_isolation ON public.premium_rate_table
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
GRANT SELECT, INSERT, UPDATE, DELETE ON public.premium_rate_table TO riskuw_app;

-- product (singular, from V001) - DROPPED by V032 (superseded by products)

-- product_build_tables
ALTER TABLE public.product_build_tables ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS product_build_tables_tenant_isolation ON public.product_build_tables;
CREATE POLICY product_build_tables_tenant_isolation ON public.product_build_tables
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
GRANT SELECT, INSERT, UPDATE, DELETE ON public.product_build_tables TO riskuw_app;

-- product_decision_thresholds
ALTER TABLE public.product_decision_thresholds ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS product_decision_thresholds_tenant_isolation ON public.product_decision_thresholds;
CREATE POLICY product_decision_thresholds_tenant_isolation ON public.product_decision_thresholds
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
GRANT SELECT, INSERT, UPDATE, DELETE ON public.product_decision_thresholds TO riskuw_app;

-- product_rule_config_audit
ALTER TABLE public.product_rule_config_audit ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS product_rule_config_audit_tenant_isolation ON public.product_rule_config_audit;
CREATE POLICY product_rule_config_audit_tenant_isolation ON public.product_rule_config_audit
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
GRANT SELECT, INSERT, UPDATE, DELETE ON public.product_rule_config_audit TO riskuw_app;

-- product_rule_configs
ALTER TABLE public.product_rule_configs ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS product_rule_configs_tenant_isolation ON public.product_rule_configs;
CREATE POLICY product_rule_configs_tenant_isolation ON public.product_rule_configs
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
GRANT SELECT, INSERT, UPDATE, DELETE ON public.product_rule_configs TO riskuw_app;

-- rule_approval
ALTER TABLE public.rule_approval ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS rule_approval_tenant_isolation ON public.rule_approval;
CREATE POLICY rule_approval_tenant_isolation ON public.rule_approval
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
GRANT SELECT, INSERT, UPDATE, DELETE ON public.rule_approval TO riskuw_app;

-- scheduled_batch_job
ALTER TABLE public.scheduled_batch_job ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS scheduled_batch_job_tenant_isolation ON public.scheduled_batch_job;
CREATE POLICY scheduled_batch_job_tenant_isolation ON public.scheduled_batch_job
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
GRANT SELECT, INSERT, UPDATE, DELETE ON public.scheduled_batch_job TO riskuw_app;

-- system_config
ALTER TABLE public.system_config ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS system_config_tenant_isolation ON public.system_config;
CREATE POLICY system_config_tenant_isolation ON public.system_config
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
GRANT SELECT, INSERT, UPDATE, DELETE ON public.system_config TO riskuw_app;

-- tenant_audit
ALTER TABLE public.tenant_audit ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_audit_tenant_isolation ON public.tenant_audit;
CREATE POLICY tenant_audit_tenant_isolation ON public.tenant_audit
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
GRANT SELECT, INSERT, UPDATE, DELETE ON public.tenant_audit TO riskuw_app;

-- tenant_rule_config
ALTER TABLE public.tenant_rule_config ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_rule_config_tenant_isolation ON public.tenant_rule_config;
CREATE POLICY tenant_rule_config_tenant_isolation ON public.tenant_rule_config
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
GRANT SELECT, INSERT, UPDATE, DELETE ON public.tenant_rule_config TO riskuw_app;

-- tenant_usage
ALTER TABLE public.tenant_usage ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_usage_tenant_isolation ON public.tenant_usage;
CREATE POLICY tenant_usage_tenant_isolation ON public.tenant_usage
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
GRANT SELECT, INSERT, UPDATE, DELETE ON public.tenant_usage TO riskuw_app;

-- ============================================================
-- 4. V025 FORMULA TABLES (2 tables)
-- ============================================================

-- uw_reference_table
ALTER TABLE public.uw_reference_table ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS uw_reference_table_tenant_isolation ON public.uw_reference_table;
CREATE POLICY uw_reference_table_tenant_isolation ON public.uw_reference_table
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
GRANT SELECT, INSERT, UPDATE, DELETE ON public.uw_reference_table TO riskuw_app;

-- uw_reference_table_row - no tenant_id column (tenant isolation via uw_reference_table FK)

-- uw_formula
ALTER TABLE public.uw_formula ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS uw_formula_tenant_isolation ON public.uw_formula;
CREATE POLICY uw_formula_tenant_isolation ON public.uw_formula
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
GRANT SELECT, INSERT, UPDATE, DELETE ON public.uw_formula TO riskuw_app;

-- ============================================================
-- 5. V039 CONFIG TABLES (3 tables) - conditional if they exist
-- ============================================================

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'config_policy') THEN
        ALTER TABLE public.config_policy ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS config_policy_tenant_isolation ON public.config_policy;
        CREATE POLICY config_policy_tenant_isolation ON public.config_policy
            USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.config_policy TO riskuw_app;
    END IF;
END $$;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'config_policy_rate') THEN
        ALTER TABLE public.config_policy_rate ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS config_policy_rate_tenant_isolation ON public.config_policy_rate;
        CREATE POLICY config_policy_rate_tenant_isolation ON public.config_policy_rate
            USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.config_policy_rate TO riskuw_app;
    END IF;
END $$;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'config_formula_drift_column') THEN
        ALTER TABLE public.config_formula_drift_column ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS config_formula_drift_column_tenant_isolation ON public.config_formula_drift_column;
        CREATE POLICY config_formula_drift_column_tenant_isolation ON public.config_formula_drift_column
            USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.config_formula_drift_column TO riskuw_app;
    END IF;
END $$;

-- ============================================================
-- 6. V040 APPLICANT & BATCH RECORDS (2 tables)
-- ============================================================

-- applicant_master
ALTER TABLE public.applicant_master ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS applicant_master_tenant_isolation ON public.applicant_master;
CREATE POLICY applicant_master_tenant_isolation ON public.applicant_master
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
GRANT SELECT, INSERT, UPDATE, DELETE ON public.applicant_master TO riskuw_app;

-- batch_job_records
ALTER TABLE public.batch_job_records ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS batch_job_records_tenant_isolation ON public.batch_job_records;
CREATE POLICY batch_job_records_tenant_isolation ON public.batch_job_records
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
GRANT SELECT, INSERT, UPDATE, DELETE ON public.batch_job_records TO riskuw_app;

-- ============================================================
-- 7. V041 POLICY ADMIN QUEUE & MEMBER UPLOAD LOG (2 tables)
-- ============================================================

-- policy_admin_queue
ALTER TABLE public.policy_admin_queue ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS policy_admin_queue_tenant_isolation ON public.policy_admin_queue;
CREATE POLICY policy_admin_queue_tenant_isolation ON public.policy_admin_queue
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
GRANT SELECT, INSERT, UPDATE, DELETE ON public.policy_admin_queue TO riskuw_app;

-- member_upload_log
ALTER TABLE public.member_upload_log ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS member_upload_log_tenant_isolation ON public.member_upload_log;
CREATE POLICY member_upload_log_tenant_isolation ON public.member_upload_log
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
GRANT SELECT, INSERT, UPDATE, DELETE ON public.member_upload_log TO riskuw_app;

-- ============================================================
-- 8. V042 PRODUCTS (1 table)
-- ============================================================

-- products
ALTER TABLE public.products ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS products_tenant_isolation ON public.products;
CREATE POLICY products_tenant_isolation ON public.products
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
GRANT SELECT, INSERT, UPDATE, DELETE ON public.products TO riskuw_app;

-- ============================================================
-- 9. V043 SSO PROVIDERS (2 tables)
-- ============================================================

-- sso_provider - has default_tenant_id column (not tenant_id), tenant isolation via default_tenant_id
-- sso_flow - no tenant_id column (short-lived OIDC flow state)

-- ============================================================
-- 10. V047 RULE BUNDLES (2 tables)
-- ============================================================

-- rule_bundle
ALTER TABLE public.rule_bundle ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS rule_bundle_tenant_isolation ON public.rule_bundle;
CREATE POLICY rule_bundle_tenant_isolation ON public.rule_bundle
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
GRANT SELECT, INSERT, UPDATE, DELETE ON public.rule_bundle TO riskuw_app;

-- rule_bundle_rule - conditional: only if tenant_id column exists
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'public' AND table_name = 'rule_bundle_rule' AND column_name = 'tenant_id') THEN
        ALTER TABLE public.rule_bundle_rule ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS rule_bundle_rule_tenant_isolation ON public.rule_bundle_rule;
        CREATE POLICY rule_bundle_rule_tenant_isolation ON public.rule_bundle_rule
            USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.rule_bundle_rule TO riskuw_app;
    END IF;
END $$;

-- ============================================================
-- 11. V049 DATA RETENTION / DPDP / IRDAI (4 tables)
-- ============================================================

-- data_retention_policy - NO tenant_id column (global reference table per country/entity)
-- pii_field_registry - NO tenant_id column (global reference table)

-- retention_job_log
ALTER TABLE public.retention_job_log ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS retention_job_log_tenant_isolation ON public.retention_job_log;
CREATE POLICY retention_job_log_tenant_isolation ON public.retention_job_log
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
GRANT SELECT, INSERT, UPDATE, DELETE ON public.retention_job_log TO riskuw_app;

-- erasure_request
ALTER TABLE public.erasure_request ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS erasure_request_tenant_isolation ON public.erasure_request;
CREATE POLICY erasure_request_tenant_isolation ON public.erasure_request
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
GRANT SELECT, INSERT, UPDATE, DELETE ON public.erasure_request TO riskuw_app;

-- tenant_compliance_config (tenant_id is PRIMARY KEY)
ALTER TABLE public.tenant_compliance_config ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_compliance_config_tenant_isolation ON public.tenant_compliance_config;
CREATE POLICY tenant_compliance_config_tenant_isolation ON public.tenant_compliance_config
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
GRANT SELECT, INSERT, UPDATE, DELETE ON public.tenant_compliance_config TO riskuw_app;

-- ============================================================
-- 12. V050 REINSURER (1 table)
-- ============================================================
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'public' AND table_name = 'ri_reinsurer' AND column_name = 'tenant_id') THEN
        ALTER TABLE public.ri_reinsurer ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS ri_reinsurer_tenant_isolation ON public.ri_reinsurer;
        CREATE POLICY ri_reinsurer_tenant_isolation ON public.ri_reinsurer
            USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.ri_reinsurer TO riskuw_app;
    END IF;
END $$;

-- ============================================================
-- 13. V052 CANONICAL SUBMISSION IDEMPOTENCY (1 table)
-- ============================================================

-- uw_submission_idempotency
ALTER TABLE public.uw_submission_idempotency ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS uw_submission_idempotency_tenant_isolation ON public.uw_submission_idempotency;
CREATE POLICY uw_submission_idempotency_tenant_isolation ON public.uw_submission_idempotency
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
GRANT SELECT, INSERT, UPDATE, DELETE ON public.uw_submission_idempotency TO riskuw_app;

-- ============================================================
-- 14. V053 EVIDENCE CAPTURE PROVENANCE (1 table)
-- ============================================================

-- uw_evidence_capture
ALTER TABLE public.uw_evidence_capture ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS uw_evidence_capture_tenant_isolation ON public.uw_evidence_capture;
CREATE POLICY uw_evidence_capture_tenant_isolation ON public.uw_evidence_capture
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
GRANT SELECT, INSERT, UPDATE, DELETE ON public.uw_evidence_capture TO riskuw_app;

-- ============================================================
-- 15. V057 MEDICAL DOCUMENT INTELLIGENCE (2 tables)
-- ============================================================

-- medical_documents
ALTER TABLE public.medical_documents ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS medical_documents_tenant_isolation ON public.medical_documents;
CREATE POLICY medical_documents_tenant_isolation ON public.medical_documents
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
GRANT SELECT, INSERT, UPDATE, DELETE ON public.medical_documents TO riskuw_app;

-- medical_extractions
ALTER TABLE public.medical_extractions ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS medical_extractions_tenant_isolation ON public.medical_extractions;
CREATE POLICY medical_extractions_tenant_isolation ON public.medical_extractions
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
GRANT SELECT, INSERT, UPDATE, DELETE ON public.medical_extractions TO riskuw_app;

-- ============================================================
-- 16. V060/61 CLAIMS TABLES: Drop old V060 policies, create combined policies
-- ============================================================
DO $$
BEGIN
    -- claim_documents: Drop old V060 policies and create explicit command-type policies
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'claim_documents') THEN
        -- Drop old V060 policies
        DROP POLICY IF EXISTS claim_docs_tenant_isolation ON public.claim_documents;
        DROP POLICY IF EXISTS claim_docs_sensitive ON public.claim_documents;
        DROP POLICY IF EXISTS claim_documents_tenant_isolation ON public.claim_documents;
        DROP POLICY IF EXISTS claim_documents_tenant_isolation_select ON public.claim_documents;
        DROP POLICY IF EXISTS claim_documents_tenant_isolation_insert ON public.claim_documents;
        DROP POLICY IF EXISTS claim_documents_tenant_isolation_update ON public.claim_documents;
        DROP POLICY IF EXISTS claim_documents_tenant_isolation_delete ON public.claim_documents;

        -- Create explicit command-type policies
        ALTER TABLE public.claim_documents ENABLE ROW LEVEL SECURITY;
        CREATE POLICY claim_documents_tenant_isolation_select ON public.claim_documents
            FOR SELECT
            USING (
                tenant_id = current_setting('app.current_tenant_id')::UUID
                AND (
                    sensitivity_level IN ('PUBLIC', 'INTERNAL', 'RESTRICTED')
                    OR has_sensitive_access()
                )
            );
        CREATE POLICY claim_documents_tenant_isolation_insert ON public.claim_documents
            FOR INSERT
            WITH CHECK (
                tenant_id = current_setting('app.current_tenant_id')::UUID
            );
        CREATE POLICY claim_documents_tenant_isolation_update ON public.claim_documents
            FOR UPDATE
            USING (
                tenant_id = current_setting('app.current_tenant_id')::UUID
                AND (
                    sensitivity_level IN ('PUBLIC', 'INTERNAL', 'RESTRICTED')
                    OR has_sensitive_access()
                )
            )
            WITH CHECK (
                tenant_id = current_setting('app.current_tenant_id')::UUID
            );
        CREATE POLICY claim_documents_tenant_isolation_delete ON public.claim_documents
            FOR DELETE
            USING (
                tenant_id = current_setting('app.current_tenant_id')::UUID
            );
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.claim_documents TO riskuw_app;
    END IF;

    -- claim_evidence: Drop old V060 policies and create explicit command-type policies
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'claim_evidence') THEN
        DROP POLICY IF EXISTS claim_evidence_tenant_isolation ON public.claim_evidence;
        DROP POLICY IF EXISTS claim_evidence_sensitive ON public.claim_evidence;
        DROP POLICY IF EXISTS claim_evidence_tenant_isolation_select ON public.claim_evidence;
        DROP POLICY IF EXISTS claim_evidence_tenant_isolation_insert ON public.claim_evidence;
        DROP POLICY IF EXISTS claim_evidence_tenant_isolation_update ON public.claim_evidence;
        DROP POLICY IF EXISTS claim_evidence_tenant_isolation_delete ON public.claim_evidence;

        ALTER TABLE public.claim_evidence ENABLE ROW LEVEL SECURITY;
        CREATE POLICY claim_evidence_tenant_isolation_select ON public.claim_evidence
            FOR SELECT
            USING (
                tenant_id = current_setting('app.current_tenant_id')::UUID
                AND (
                    sensitivity_level IN ('PUBLIC', 'INTERNAL', 'RESTRICTED')
                    OR has_sensitive_access()
                )
            );
        CREATE POLICY claim_evidence_tenant_isolation_insert ON public.claim_evidence
            FOR INSERT
            WITH CHECK (
                tenant_id = current_setting('app.current_tenant_id')::UUID
            );
        CREATE POLICY claim_evidence_tenant_isolation_update ON public.claim_evidence
            FOR UPDATE
            USING (
                tenant_id = current_setting('app.current_tenant_id')::UUID
                AND (
                    sensitivity_level IN ('PUBLIC', 'INTERNAL', 'RESTRICTED')
                    OR has_sensitive_access()
                )
            )
            WITH CHECK (
                tenant_id = current_setting('app.current_tenant_id')::UUID
            );
        CREATE POLICY claim_evidence_tenant_isolation_delete ON public.claim_evidence
            FOR DELETE
            USING (
                tenant_id = current_setting('app.current_tenant_id')::UUID
            );
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.claim_evidence TO riskuw_app;
    END IF;

    -- evidence_comparisons
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'evidence_comparisons') THEN
        ALTER TABLE public.evidence_comparisons ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS evidence_comparisons_tenant_isolation ON public.evidence_comparisons;
        CREATE POLICY evidence_comparisons_tenant_isolation ON public.evidence_comparisons
            USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.evidence_comparisons TO riskuw_app;
    END IF;

    -- claim_review_cases
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'claim_review_cases') THEN
        ALTER TABLE public.claim_review_cases ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS claim_review_cases_tenant_isolation ON public.claim_review_cases;
        CREATE POLICY claim_review_cases_tenant_isolation ON public.claim_review_cases
            USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.claim_review_cases TO riskuw_app;
    END IF;

    -- claim_audit_events
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'claim_audit_events') THEN
        ALTER TABLE public.claim_audit_events ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS claim_audit_events_tenant_isolation ON public.claim_audit_events;
        CREATE POLICY claim_audit_events_tenant_isolation ON public.claim_audit_events
            USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
        GRANT SELECT, INSERT ON public.claim_audit_events TO riskuw_app;  -- audit is append-only
    END IF;

    -- claim_review_comparisons - NO tenant_id column (tenant isolation via FK to claim_review_cases and evidence_comparisons)

    -- underwriting_snapshots
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'underwriting_snapshots') THEN
        ALTER TABLE public.underwriting_snapshots ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS underwriting_snapshots_tenant_isolation ON public.underwriting_snapshots;
        CREATE POLICY underwriting_snapshots_tenant_isolation ON public.underwriting_snapshots
            USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.underwriting_snapshots TO riskuw_app;
    END IF;

    -- policy_declarations
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'policy_declarations') THEN
        ALTER TABLE public.policy_declarations ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS policy_declarations_tenant_isolation ON public.policy_declarations;
        CREATE POLICY policy_declarations_tenant_isolation ON public.policy_declarations
            USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.policy_declarations TO riskuw_app;
    END IF;

    -- rule_results
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'rule_results') THEN
        ALTER TABLE public.rule_results ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS rule_results_tenant_isolation ON public.rule_results;
        CREATE POLICY rule_results_tenant_isolation ON public.rule_results
            USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.rule_results TO riskuw_app;
    END IF;
END $$;

-- ============================================================
-- 18. ADDITIONAL TABLES WITH UUID TENANT_ID (from schema drift)
--     These tables exist in test/dev but may not in all environments.
--     Conditional IF EXISTS blocks ensure idempotency.
-- ============================================================

DO $$
BEGIN
    -- api_keys
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'api_keys') THEN
        ALTER TABLE public.api_keys ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS api_keys_tenant_isolation ON public.api_keys;
        CREATE POLICY api_keys_tenant_isolation ON public.api_keys
            USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.api_keys TO riskuw_app;
    END IF;

    -- api_usage_daily
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'api_usage_daily') THEN
        ALTER TABLE public.api_usage_daily ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS api_usage_daily_tenant_isolation ON public.api_usage_daily;
        CREATE POLICY api_usage_daily_tenant_isolation ON public.api_usage_daily
            USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.api_usage_daily TO riskuw_app;
    END IF;

    -- application
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'application') THEN
        ALTER TABLE public.application ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS application_tenant_isolation ON public.application;
        CREATE POLICY application_tenant_isolation ON public.application
            USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.application TO riskuw_app;
    END IF;

    -- batch_jobs
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'batch_jobs') THEN
        ALTER TABLE public.batch_jobs ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS batch_jobs_tenant_isolation ON public.batch_jobs;
        CREATE POLICY batch_jobs_tenant_isolation ON public.batch_jobs
            USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.batch_jobs TO riskuw_app;
    END IF;

    -- policy
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'policy') THEN
        ALTER TABLE public.policy ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS policy_tenant_isolation ON public.policy;
        CREATE POLICY policy_tenant_isolation ON public.policy
            USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.policy TO riskuw_app;
    END IF;

    -- product_benefit_config
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'product_benefit_config') THEN
        ALTER TABLE public.product_benefit_config ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS product_benefit_config_tenant_isolation ON public.product_benefit_config;
        CREATE POLICY product_benefit_config_tenant_isolation ON public.product_benefit_config
            USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.product_benefit_config TO riskuw_app;
    END IF;

    -- proposal
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'proposal') THEN
        ALTER TABLE public.proposal ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS proposal_tenant_isolation ON public.proposal;
        CREATE POLICY proposal_tenant_isolation ON public.proposal
            USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.proposal TO riskuw_app;
    END IF;

    -- system_user_label
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'system_user_label') THEN
        ALTER TABLE public.system_user_label ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS system_user_label_tenant_isolation ON public.system_user_label;
        CREATE POLICY system_user_label_tenant_isolation ON public.system_user_label
            USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.system_user_label TO riskuw_app;
    END IF;

    -- uw_aggregation_rule
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'uw_aggregation_rule') THEN
        ALTER TABLE public.uw_aggregation_rule ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS uw_aggregation_rule_tenant_isolation ON public.uw_aggregation_rule;
        CREATE POLICY uw_aggregation_rule_tenant_isolation ON public.uw_aggregation_rule
            USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.uw_aggregation_rule TO riskuw_app;
    END IF;

    -- uw_benefit_master
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'uw_benefit_master') THEN
        ALTER TABLE public.uw_benefit_master ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS uw_benefit_master_tenant_isolation ON public.uw_benefit_master;
        CREATE POLICY uw_benefit_master_tenant_isolation ON public.uw_benefit_master
            USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.uw_benefit_master TO riskuw_app;
    END IF;

    -- uw_case
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'uw_case') THEN
        ALTER TABLE public.uw_case ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS uw_case_tenant_isolation ON public.uw_case;
        CREATE POLICY uw_case_tenant_isolation ON public.uw_case
            USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.uw_case TO riskuw_app;
    END IF;

    -- uw_decision
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'uw_decision') THEN
        ALTER TABLE public.uw_decision ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS uw_decision_tenant_isolation ON public.uw_decision;
        CREATE POLICY uw_decision_tenant_isolation ON public.uw_decision
            USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.uw_decision TO riskuw_app;
    END IF;

    -- uw_exposure_group
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'uw_exposure_group') THEN
        ALTER TABLE public.uw_exposure_group ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS uw_exposure_group_tenant_isolation ON public.uw_exposure_group;
        CREATE POLICY uw_exposure_group_tenant_isolation ON public.uw_exposure_group
            USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.uw_exposure_group TO riskuw_app;
    END IF;

    -- uw_fcl_config
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'uw_fcl_config') THEN
        ALTER TABLE public.uw_fcl_config ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS uw_fcl_config_tenant_isolation ON public.uw_fcl_config;
        CREATE POLICY uw_fcl_config_tenant_isolation ON public.uw_fcl_config
            USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.uw_fcl_config TO riskuw_app;
    END IF;

    -- uw_medical_standard
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'uw_medical_standard') THEN
        ALTER TABLE public.uw_medical_standard ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS uw_medical_standard_tenant_isolation ON public.uw_medical_standard;
        CREATE POLICY uw_medical_standard_tenant_isolation ON public.uw_medical_standard
            USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.uw_medical_standard TO riskuw_app;
    END IF;

    -- uw_nml_config
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'uw_nml_config') THEN
        ALTER TABLE public.uw_nml_config ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS uw_nml_config_tenant_isolation ON public.uw_nml_config;
        CREATE POLICY uw_nml_config_tenant_isolation ON public.uw_nml_config
            USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.uw_nml_config TO riskuw_app;
    END IF;

    -- uw_notification
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'uw_notification') THEN
        ALTER TABLE public.uw_notification ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS uw_notification_tenant_isolation ON public.uw_notification;
        CREATE POLICY uw_notification_tenant_isolation ON public.uw_notification
            USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.uw_notification TO riskuw_app;
    END IF;

    -- uw_rate_scale
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'uw_rate_scale') THEN
        ALTER TABLE public.uw_rate_scale ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS uw_rate_scale_tenant_isolation ON public.uw_rate_scale;
        CREATE POLICY uw_rate_scale_tenant_isolation ON public.uw_rate_scale
            USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.uw_rate_scale TO riskuw_app;
    END IF;

    -- uw_risk_group
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'uw_risk_group') THEN
        ALTER TABLE public.uw_risk_group ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS uw_risk_group_tenant_isolation ON public.uw_risk_group;
        CREATE POLICY uw_risk_group_tenant_isolation ON public.uw_risk_group
            USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.uw_risk_group TO riskuw_app;
    END IF;

    -- uw_sar_result
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'uw_sar_result') THEN
        ALTER TABLE public.uw_sar_result ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS uw_sar_result_tenant_isolation ON public.uw_sar_result;
        CREATE POLICY uw_sar_result_tenant_isolation ON public.uw_sar_result
            USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.uw_sar_result TO riskuw_app;
    END IF;

    -- uw_user
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'uw_user') THEN
        ALTER TABLE public.uw_user ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS uw_user_tenant_isolation ON public.uw_user;
        CREATE POLICY uw_user_tenant_isolation ON public.uw_user
            USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.uw_user TO riskuw_app;
    END IF;
END $$;

-- ============================================================
-- 19. COMMENTS
-- ============================================================
COMMENT ON FUNCTION public.has_sensitive_access IS 'Returns true if current user has roles allowing sensitive data access (medical_reviewer, underwriter, claims_supervisor, compliance_auditor). Used in RLS policies.';

-- End of V070