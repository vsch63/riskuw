-- ════════════════════════════════════════════════════════════════════════════
-- V082__rate_limit_quotas.sql
-- Per-tenant rate limit quota overrides (Tier1: security & trust)
-- Allows admins to customize per-endpoint rate limits per tenant
-- ════════════════════════════════════════════════════════════════════════════

CREATE TABLE IF NOT EXISTS public.tenant_rate_limit_quota (
    id                  SERIAL PRIMARY KEY,
    tenant_id           UUID NOT NULL REFERENCES tenant(id) ON DELETE CASCADE,
    endpoint            VARCHAR(200) NOT NULL,
    requests            INTEGER NOT NULL CHECK (requests > 0),
    window_seconds      INTEGER NOT NULL CHECK (window_seconds > 0),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, endpoint)
);
CREATE INDEX IF NOT EXISTS idx_tenant_rate_limit_quota_tenant ON public.tenant_rate_limit_quota(tenant_id);

-- Trigger for updated_at
DROP TRIGGER IF EXISTS trg_tenant_rate_limit_quota_updated ON public.tenant_rate_limit_quota;
CREATE TRIGGER trg_tenant_rate_limit_quota_updated
    BEFORE UPDATE ON public.tenant_rate_limit_quota
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- RLS
ALTER TABLE public.tenant_rate_limit_quota ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS pol_tenant_rate_limit_quota_tenant_isolation ON public.tenant_rate_limit_quota;
CREATE POLICY pol_tenant_rate_limit_quota_tenant_isolation ON public.tenant_rate_limit_quota
    FOR ALL USING (tenant_id = (current_setting('app.current_tenant_id'::text))::uuid)
    WITH CHECK (tenant_id = (current_setting('app.current_tenant_id'::text))::uuid);

COMMENT ON TABLE public.tenant_rate_limit_quota IS
    'Per-tenant rate limit quota overrides. Admins can customize per-endpoint limits.';