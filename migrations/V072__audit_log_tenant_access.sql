-- V072__audit_log_tenant_access.sql
-- Add audit logging for sensitive data access and cross-tenant access attempts
-- This migration creates the audit_service function and trigger infrastructure

-- 1. Create function to log audit events from application layer
CREATE OR REPLACE FUNCTION log_audit_event(
    p_tenant_id uuid,
    p_event_type text,
    p_event_category text,
    p_entity_type text,
    p_entity_id uuid,
    p_actor_type text,
    p_actor_id text,
    p_actor_ip inet,
    p_before_state jsonb,
    p_after_state jsonb,
    p_metadata jsonb
) RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
BEGIN
    INSERT INTO audit_event (
        tenant_id, event_type, event_category, entity_type, entity_id,
        actor_type, actor_id, actor_ip, before_state, after_state, event_metadata
    ) VALUES (
        p_tenant_id, p_event_type, p_event_category, p_entity_type, p_entity_id,
        p_actor_type, p_actor_id, p_actor_ip, p_before_state, p_after_state, p_metadata
    );
EXCEPTION WHEN OTHERS THEN
    -- Never fail the main operation due to audit logging issues
    -- Log to server log instead
    RAISE NOTICE 'Audit logging failed: %', SQLERRM;
END;
$$;

-- 2. Create function to log cross-tenant access attempts
CREATE OR REPLACE FUNCTION log_cross_tenant_attempt(
    p_requesting_tenant_id uuid,
    p_target_tenant_id uuid,
    p_actor_type text,
    p_actor_id text,
    p_endpoint text,
    p_method text,
    p_actor_ip inet
) RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
BEGIN
    INSERT INTO audit_event (
        tenant_id, event_type, event_category, entity_type, entity_id,
        actor_type, actor_id, actor_ip, event_metadata
    ) VALUES (
        p_requesting_tenant_id, 'CROSS_TENANT_ACCESS_ATTEMPT', 'SECURITY', 'tenant', p_target_tenant_id,
        p_actor_type, p_actor_id, p_actor_ip,
        jsonb_build_object(
            'endpoint', p_endpoint,
            'method', p_method,
            'target_tenant_id', p_target_tenant_id::text,
            'requesting_tenant_id', p_requesting_tenant_id::text
        )
    );
EXCEPTION WHEN OTHERS THEN
    RAISE NOTICE 'Cross-tenant audit logging failed: %', SQLERRM;
END;
$$;

-- 3. Create function to log sensitive data access (HIGHLY_RESTRICTED tables)
CREATE OR REPLACE FUNCTION log_sensitive_access(
    p_tenant_id uuid,
    p_table_name text,
    p_record_id uuid,
    p_actor_type text,
    p_actor_id text,
    p_actor_ip inet,
    p_operation text  -- SELECT, INSERT, UPDATE, DELETE
) RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
BEGIN
    INSERT INTO audit_event (
        tenant_id, event_type, event_category, entity_type, entity_id,
        actor_type, actor_id, actor_ip, event_metadata
    ) VALUES (
        p_tenant_id, 'SENSITIVE_DATA_ACCESS', 'SECURITY', p_table_name, p_record_id,
        p_actor_type, p_actor_id, p_actor_ip,
        jsonb_build_object(
            'table_name', p_table_name,
            'operation', p_operation,
            'sensitivity', 'HIGHLY_RESTRICTED'
        )
    );
EXCEPTION WHEN OTHERS THEN
    RAISE NOTICE 'Sensitive access audit logging failed: %', SQLERRM;
END;
$$;

-- 4. Create a trigger function for automatic sensitive table access logging
-- This can be attached to HIGHLY_RESTRICTED tables (claim_documents, claim_evidence, etc.)
CREATE OR REPLACE FUNCTION trg_log_sensitive_access()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE
    v_tenant_id uuid;
    v_actor_id text := current_setting('app.current_user_id', true)::text;
    v_actor_type text := 'user';
    v_actor_ip inet := current_setting('app.current_client_ip', true)::inet;
BEGIN
    -- Get tenant_id from NEW or OLD record
    IF TG_OP = 'DELETE' THEN
        v_tenant_id := OLD.tenant_id;
    ELSE
        v_tenant_id := NEW.tenant_id;
    END IF;

    -- Log the access
    PERFORM log_sensitive_access(
        v_tenant_id,
        TG_TABLE_NAME,
        COALESCE(NEW.id, OLD.id),
        v_actor_type,
        v_actor_id,
        v_actor_ip,
        TG_OP
    );

    RETURN COALESCE(NEW, OLD);
END;
$$;

-- 5. Attach trigger to claim_documents (HIGHLY_RESTRICTED)
DROP TRIGGER IF EXISTS trg_claim_documents_audit ON claim_documents;
CREATE TRIGGER trg_claim_documents_audit
    AFTER INSERT OR UPDATE OR DELETE ON claim_documents
    FOR EACH ROW EXECUTE FUNCTION trg_log_sensitive_access();

-- 6. Attach trigger to claim_evidence (HIGHLY_RESTRICTED)
DROP TRIGGER IF EXISTS trg_claim_evidence_audit ON claim_evidence;
CREATE TRIGGER trg_claim_evidence_audit
    AFTER INSERT OR UPDATE OR DELETE ON claim_evidence
    FOR EACH ROW EXECUTE FUNCTION trg_log_sensitive_access();

-- 7. Attach trigger to uw_decision (sensitive underwriting decisions)
DROP TRIGGER IF EXISTS trg_uw_decision_audit ON uw_decision;
CREATE TRIGGER trg_uw_decision_audit
    AFTER INSERT OR UPDATE ON uw_decision
    FOR EACH ROW EXECUTE FUNCTION trg_log_sensitive_access();

-- 8. Note: SELECT triggers are not supported in PostgreSQL.
-- For SELECT auditing on PII tables like applicant_master, use application-layer logging instead.
-- The audit_service.py will provide a function to log SELECT access.

-- Note: SELECT triggers require PostgreSQL 14+ and special setup.
-- For SELECT auditing, we'll use application-layer logging instead.

-- 9. Grant execute permissions to riskuw_app role
GRANT EXECUTE ON FUNCTION log_audit_event TO riskuw_app;
GRANT EXECUTE ON FUNCTION log_cross_tenant_attempt TO riskuw_app;
GRANT EXECUTE ON FUNCTION log_sensitive_access TO riskuw_app;
GRANT EXECUTE ON FUNCTION trg_log_sensitive_access TO riskuw_app;