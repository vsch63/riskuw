-- ============================================================================
-- V059__set_group_term_available_term.sql
--
-- GRP-TERM-1 is the annual renewable group-term product. An older import left
-- its TEXT available_terms column as '{}', which made Evaluate fall back to
-- 20 years even though the product configuration is a 1-year product.
-- ============================================================================

UPDATE public.products
SET available_terms = '1', updated_at = now()
WHERE tenant_id = '00000000-0000-0000-0000-000000000001'::uuid
  AND product_code = 'GRP-TERM-1'
  AND (available_terms IS NULL OR btrim(available_terms) IN ('', '{}'));
