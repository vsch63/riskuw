/*
 * V071__remove_rls_from_auth_support_tables.sql
 * Remove RLS from authentication support tables that don't have tenant_id column.
 * These tables use global lookups, not tenant-scoped queries.
 *
 * NOTE: uw_user is NOT included here because it has a UUID tenant_id column
 * and the Tier1 security plan (Task 1) requires RLS on ALL tables with tenant_id.
 * Authentication works because the application connects as superuser (uw_user role)
 * which bypasses RLS. The riskuw_app role is used for testing RLS enforcement.
 */
-- login_attempts (no tenant_id column)
ALTER TABLE public.login_attempts DISABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS login_attempts_tenant_isolation ON public.login_attempts;

-- mfa_config (no tenant_id column)
ALTER TABLE public.mfa_config DISABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS mfa_config_tenant_isolation ON public.mfa_config;

-- audit_trail (no tenant_id column, global audit table)
ALTER TABLE public.audit_trail DISABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS audit_trail_tenant_isolation ON public.audit_trail;