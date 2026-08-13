-- ============================================================
-- V045__add_formula_operators.sql
-- Add new arithmetic and comparison operators to formula engines
-- ============================================================
--
-- This migration:
-- 1. Widens operator VARCHAR to accommodate new operators
-- 2. Updates uw_formula_step operator CHECK constraint with new operators
-- 3. Adds STARTS_WITH, ENDS_WITH to condition clause op types (handled in code)
-- 4. Adds GOTO as a structural operator for formula flow control
-- ============================================================

-- 1. Widen operator column if needed (should already be VARCHAR(10) from V030)
ALTER TABLE public.uw_formula_step
    ALTER COLUMN operator TYPE VARCHAR(10);

-- 2. Update operator CHECK constraint to include new operators
ALTER TABLE public.uw_formula_step
    DROP CONSTRAINT IF EXISTS premium_formula_step_operator_check;

ALTER TABLE public.uw_formula_step
    ADD CONSTRAINT premium_formula_step_operator_check
    CHECK (operator::text = ANY (ARRAY[
        '+', '-', '*', '/', '%',
        '>=', '<=', '>', '<', '!=', '==',
        'IF', 'ELSE', 'ENDIF',
        'GOTO'
    ]::text[]));

-- 3. Note: Condition tree op types (EQ, NEQ, GT, GTE, LT, LTE, BETWEEN,
--    IN, NOT_IN, CONTAINS_ANY, NOT_CONTAINS_ANY, STARTS_WITH, ENDS_WITH)
--    are validated in application code (services/sar_engine.py), not DB.
--    No schema change needed for conditions — they live in JSONB.

-- 4. Comments
COMMENT ON CONSTRAINT premium_formula_step_operator_check ON public.uw_formula_step IS
    'Arithmetic: + - * / % ; Comparison: >= <= > < != == ; Structural: IF ELSE ENDIF GOTO';