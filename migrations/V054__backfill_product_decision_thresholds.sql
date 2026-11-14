-- V054__backfill_product_decision_thresholds.sql
--
-- The live product catalog stores the tenant/product decision thresholds on
-- `products`, while the tenant-scoped underwriting engine reads the dedicated
-- `product_decision_thresholds` table.  Missing rows therefore caused valid
-- evaluations to fail closed as CONFIGURATION_ERROR even when the product was
-- active and had thresholds configured.
--
-- Backfill only missing dedicated rows.  Existing rows remain authoritative and
-- are not overwritten by this repair.

INSERT INTO public.product_decision_thresholds (
    id,
    tenant_id,
    product_code,
    refer_threshold,
    decline_threshold,
    stp_threshold,
    max_table_rating,
    max_flat_extra,
    allow_permanent_flat_extra,
    allow_exclusion_riders,
    max_income_multiple,
    max_net_worth_multiple,
    large_face_threshold,
    version,
    created_by,
    created_at,
    effective_date
)
SELECT
    gen_random_uuid(),
    p.tenant_id,
    p.product_code,
    p.refer_threshold,
    p.decline_threshold,
    p.stp_threshold,
    16,
    10.0,
    false,
    true,
    20,
    5.0,
    10000000,
    1,
    'V054_backfill',
    now(),
    COALESCE(p.effective_date::timestamp, now())
FROM public.products p
WHERE p.is_active = true
  AND p.tenant_id IS NOT NULL
  AND p.stp_threshold IS NOT NULL
  AND p.refer_threshold IS NOT NULL
  AND p.decline_threshold IS NOT NULL
  AND NOT EXISTS (
      SELECT 1
      FROM public.product_decision_thresholds t
      WHERE t.tenant_id = p.tenant_id
        AND t.product_code = p.product_code
  );

COMMENT ON TABLE public.product_decision_thresholds IS
    'Tenant/product decision thresholds. V054 backfills missing rows from active products.';
