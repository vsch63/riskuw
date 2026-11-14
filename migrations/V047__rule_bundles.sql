-- ════════════════════════════════════════════════════════════════════════════
-- V047__rule_bundles.sql
-- Rule Bundles: reusable rule collections for one-click product assignment.
-- ════════════════════════════════════════════════════════════════════════════

-- ── 1. Rule Bundle header ──────────────────────────────────────────────────────────
CREATE TABLE public.rule_bundle (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       UUID NOT NULL,
    bundle_name     VARCHAR(100) NOT NULL,
    description     TEXT,
    is_active       BOOLEAN NOT NULL DEFAULT true,
    created_by      VARCHAR(80) NOT NULL DEFAULT 'system',
    updated_by      VARCHAR(80) NOT NULL DEFAULT 'system',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, bundle_name)
);
CREATE INDEX idx_rule_bundle_tenant ON public.rule_bundle(tenant_id);

-- ── 2. Bundle → Rule mapping (supports both library rules and custom rules) ────────
CREATE TABLE public.rule_bundle_rule (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    bundle_id       UUID NOT NULL REFERENCES public.rule_bundle(id) ON DELETE CASCADE,
    rule_id         VARCHAR(50) NOT NULL,       -- rule_id from uw_rule (library) or custom_rules.rule_code
    source_type     VARCHAR(20) NOT NULL        -- 'LIBRARY' or 'CUSTOM'
                        CHECK (source_type IN ('LIBRARY', 'CUSTOM')),
    sort_order      INTEGER NOT NULL DEFAULT 0,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (bundle_id, rule_id, source_type)
);
CREATE INDEX idx_rule_bundle_rule_bundle ON public.rule_bundle_rule(bundle_id);

-- ── 3. updated_at triggers ─────────────────────────────────────────────────────────
DROP TRIGGER IF EXISTS trg_rule_bundle_updated ON public.rule_bundle;
CREATE TRIGGER trg_rule_bundle_updated
    BEFORE UPDATE ON public.rule_bundle
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ── 4. Comments ────────────────────────────────────────────────────────────────────
COMMENT ON TABLE public.rule_bundle IS
    'Named, reusable rule collections for bulk assignment to products.';
COMMENT ON TABLE public.rule_bundle_rule IS
    'Bundle members. source_type disambiguates LIBRARY (uw_rule.rule_id) vs CUSTOM (custom_rules.rule_code).';
COMMENT ON COLUMN public.rule_bundle_rule.source_type IS
    'LIBRARY = uw_rule.rule_id, CUSTOM = custom_rules.rule_code';