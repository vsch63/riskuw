-- ============================================================================
-- V058__fix_demo_premium_rate_units.sql
--
-- V046's demonstration formula is documented as:
--     (Face Amount / 1000) * Rate
-- but its SUM_ASSURED step was seeded with factor 1.  That multiplied the
-- full face amount by the rate-per-1000 value and could overflow
-- uw_decision.approved_premium.  Correct the deployed demo formula without
-- changing tenant-created formulas.
-- ============================================================================

UPDATE public.uw_formula_step s
SET factor = 0.001
FROM public.uw_formula f
WHERE s.formula_id = f.id
  AND f.tenant_id = '00000000-0000-0000-0000-000000000001'::uuid
  AND f.formula_name = 'PREMIUM_BASE_DEMO'
  AND f.formula_type = 'BASE_PREMIUM'
  AND s.seq_no = 2
  AND s.parameter_type IN ('SUM_ASSURED', 'FACE_AMOUNT')
  AND s.factor = 1;
