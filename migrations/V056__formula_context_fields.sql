-- ============================================================================
-- V056__formula_context_fields.sql
-- Typed, canonical application context fields for formula steps.
-- ============================================================================

ALTER TABLE public.uw_formula_step
    ADD COLUMN IF NOT EXISTS context_key VARCHAR(100);

ALTER TABLE public.uw_formula_step
    DROP CONSTRAINT IF EXISTS uw_formula_step_parameter_type_check;

ALTER TABLE public.uw_formula_step
    ADD CONSTRAINT uw_formula_step_parameter_type_check
    CHECK (parameter_type::text = ANY (ARRAY[
        'USER_VALUE'::text,
        'USER_LABEL'::text,
        'SUM_ASSURED'::text,
        'FACE_AMOUNT'::text,
        'RATE_SCALE'::text,
        'REFERENCE_TABLE'::text,
        'DEBIT_POINTS'::text,
        'POLICY_TERM'::text,
        'ANNUAL_INCOME'::text,
        'ANNUAL_SALARY'::text,
        'SCHEME_MEMBER_COUNT'::text,
        'EMPLOYER_CODE'::text,
        'POLICY_RESERVE'::text,
        'FUND_VALUE'::text,
        'AGE'::text,
        'PREVIOUS_RESULT'::text,
        'CONTEXT_FIELD'::text
    ]));

ALTER TABLE public.uw_formula_step
    DROP CONSTRAINT IF EXISTS chk_uw_formula_step_context_key;

ALTER TABLE public.uw_formula_step
    ADD CONSTRAINT chk_uw_formula_step_context_key
    CHECK (
        (parameter_type::text <> 'CONTEXT_FIELD' AND context_key IS NULL)
        OR context_key IN (
            'applicant.bmi',
            'financial.existing_coverage',
            'financial.total_coverage',
            'financial.coverage_multiple',
            'applicant.systolic_bp',
            'applicant.diastolic_bp',
            'applicant.a1c'
        )
    );

CREATE INDEX IF NOT EXISTS idx_uw_formula_step_context_key
    ON public.uw_formula_step(formula_id, context_key)
    WHERE context_key IS NOT NULL;

COMMENT ON COLUMN public.uw_formula_step.context_key IS
    'Canonical key in services.formula_context for CONTEXT_FIELD steps';
