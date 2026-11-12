/*
 * V071__remove_rls_from_uw_user.sql
 * Remove RLS from uw_user table since it's used for authentication
 * which must work before tenant context is established.
 */
ALTER TABLE public.uw_user DISABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS uw_user_tenant_isolation ON public.uw_user;

-- Also remove RLS from login_attempts and mfa_config which are auth-support tables
ALTER TABLE public.login_attempts DISABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS login_attempts_tenant_isolation ON public.login_attempts;

ALTER TABLE public.mfa_config DISABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS mfa_config_tenant_isolation ON public.mfa_config;

-- audit_trail also should not have RLS as it's a global audit table
ALTER TABLE public.audit_trail DISABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS audit_trail_tenant_isolation ON public.audit_trail;