-- ============================================================================
-- V055__benefit_formula_type.sql
-- Add product-attached benefit amount calculation to the business formula engine.
--
-- A BENEFIT formula is attached by setting uw_formula.product_code to the
-- product code. It calculates the benefit/face amount only; modal factors and
-- GST are premium concerns and are not applied to this formula type.
-- ============================================================================

ALTER TABLE public.uw_formula
    DROP CONSTRAINT IF EXISTS uw_formula_formula_type_check;

ALTER TABLE public.uw_formula
    ADD CONSTRAINT uw_formula_formula_type_check
    CHECK (formula_type::text = ANY (ARRAY[
        'BASE_PREMIUM'::text,
        'SUBSTANDARD_LOADING'::text,
        'FLAT_EXTRA'::text,
        'GST'::text,
        'PREMIUM'::text,
        'BENEFIT'::text,
        'FCL'::text,
        'SAR'::text,
        'MEDICAL'::text,
        'FINANCIAL'::text,
        'REINSURANCE'::text,
        'DECISION'::text
    ]));

COMMENT ON COLUMN public.uw_formula.formula_type IS
    'Formula purpose. BENEFIT calculates a product benefit/face amount; product_code attaches it to a product.';
