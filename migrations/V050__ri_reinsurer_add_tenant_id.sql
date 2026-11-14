-- V050__ri_reinsurer_add_tenant_id.sql
-- Add tenant_id to ri_reinsurer table for multi-tenancy support.
-- The trigger functions in V002 already expect this column.
-- Backfill using tenant from related products or default to first tenant.

-- 1. Add tenant_id column
ALTER TABLE public.ri_reinsurer
    ADD COLUMN IF NOT EXISTS tenant_id uuid REFERENCES public.tenant(id) ON DELETE CASCADE;

-- 2. Backfill tenant_id from products table (product_codes array matches products.product_code)
-- Since product_codes is an array, we need to join on unnested product_codes
UPDATE public.ri_reinsurer r
SET tenant_id = p.tenant_id
FROM public.products p
WHERE r.tenant_id IS NULL
  AND p.product_code = ANY(r.product_codes)
  AND r.tenant_id IS NULL;

-- 3. For any remaining rows without tenant_id, assign to the first tenant
UPDATE public.ri_reinsurer r
SET tenant_id = (SELECT id FROM public.tenant ORDER BY created_at LIMIT 1)
WHERE r.tenant_id IS NULL;

-- 4. Make tenant_id NOT NULL now that all rows have a value
ALTER TABLE public.ri_reinsurer
    ALTER COLUMN tenant_id SET NOT NULL;

-- 5. Add index for performance
CREATE INDEX IF NOT EXISTS idx_ri_reinsurer_tenant ON public.ri_reinsurer(tenant_id);

-- 6. Add unique constraint on (tenant_id, reinsurer_code)
ALTER TABLE public.ri_reinsurer
    DROP CONSTRAINT IF EXISTS ri_reinsurer_reinsurer_code_key;
ALTER TABLE public.ri_reinsurer
    ADD CONSTRAINT ri_reinsurer_tenant_code_key UNIQUE (tenant_id, reinsurer_code);

-- 7. Update the trigger function get_ri_retention_limit to include tenant_id in query
-- (it already does, but the table now has the column)

-- 8. Add updated_at trigger
DROP TRIGGER IF EXISTS trg_ri_reinsurer_updated ON public.ri_reinsurer;
CREATE TRIGGER trg_ri_reinsurer_updated
    BEFORE UPDATE ON public.ri_reinsurer
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

COMMENT ON COLUMN public.ri_reinsurer.tenant_id IS 'Owning tenant for multi-tenant isolation';