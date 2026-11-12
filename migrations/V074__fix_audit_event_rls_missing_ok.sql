-- V074__fix_audit_event_rls_missing_ok.sql
-- Fix audit_event RLS policy to handle missing session variables gracefully
-- Use current_setting(..., true) to return NULL instead of erroring when variable is unset

-- Drop and recreate the policy with missing_ok = true
DROP POLICY IF EXISTS audit_event_tenant_isolation ON audit_event;

CREATE POLICY audit_event_tenant_isolation ON audit_event
    USING (
        tenant_id = (current_setting('app.current_tenant_id', true))::uuid
    );