-- ============================================================
-- V046__seed_example_formulas_new_operators.sql
-- Example formulas demonstrating all new operators added in V045
-- Run on fresh CI database or dev database to see operators in action
-- ============================================================

-- This seed uses the DEMO tenant (00000000-0000-0000-0000-000000000001)
-- Formula types: PREMIUM, FCL, SAR
-- Operators demonstrated:
--   Arithmetic: + - * / % (legacy)
--   Comparison: >= <= > < != == (new V045 - Premium Engine)
--   String/Condition: IN, NOT_IN, CONTAINS_ANY, NOT_CONTAINS_ANY, STARTS_WITH, ENDS_WITH, BETWEEN (new V045 - SAR Engine)
--   Flow: IF ELSE ENDIF GOTO (V030/V045)

DO $$
DECLARE
  v_tenant UUID := '00000000-0000-0000-0000-000000000001';
  v_formula_id UUID;
  v_ref_table_id UUID;
BEGIN

-- ============================================================
-- 1. PREMIUM formula: "Base Premium Calculation with Comparison Operators"
-- ============================================================
-- Business rule: Base premium = (Face Amount / 1000) * Rate
--   If age >= 50, apply loading factor of 1.25
--   If age < 30, apply discount factor of 0.90
--   If smoker != 0, apply loading of 1.50
--   If gender == 1 (male), apply 1.10; else 1.05

INSERT INTO public.uw_formula (tenant_id, formula_name, description, formula_type, product_code, is_active, effective_date, version, created_by, updated_by)
SELECT v_tenant, 'PREMIUM_BASE_DEMO',
       'Demo: Base premium with comparison operators (>=, <, !=, ==)',
       'BASE_PREMIUM', NULL, true, CURRENT_DATE, 1, 'seed', 'seed'
WHERE NOT EXISTS (SELECT 1 FROM public.uw_formula WHERE tenant_id = v_tenant AND formula_name = 'PREMIUM_BASE_DEMO');

SELECT id INTO v_formula_id FROM public.uw_formula WHERE tenant_id = v_tenant AND formula_name = 'PREMIUM_BASE_DEMO';

INSERT INTO public.uw_formula_step (formula_id, seq_no, description, operator, factor, parameter_type, user_value, user_label, scale_id, reference_table_id, condition)
SELECT v_formula_id, s.seq_no, s.description, s.operator, s.factor, s.parameter_type, s.user_value, s.user_label, NULL, NULL, s.condition::jsonb
FROM (VALUES
  (1, 'Start with 0', '+', 1.0, 'USER_VALUE', 0.0, NULL, '{"logic":"AND","clauses":[]}'::jsonb),
  (2, 'Add face_amount/1000', '+', 0.001, 'SUM_ASSURED', NULL, NULL, '{"logic":"AND","clauses":[]}'::jsonb),
  (3, 'Multiply by base rate (per 1000)', '*', 1.0, 'USER_VALUE', 2.50, NULL, '{"logic":"AND","clauses":[]}'::jsonb),
  (4, 'IF age >= 50', 'IF', 1.0, 'USER_VALUE', NULL, NULL, '{"logic":"AND","clauses":[{"field":"age","op":"GTE","value":50}]}'::jsonb),
  (5, 'Apply age 50+ loading (x1.25)', '*', 1.25, 'PREVIOUS_RESULT', NULL, NULL, '{"logic":"AND","clauses":[]}'::jsonb),
  (6, 'ENDIF age loading', 'ENDIF', 1.0, 'USER_VALUE', NULL, NULL, '{"logic":"AND","clauses":[]}'::jsonb),
  (7, 'IF age < 30', 'IF', 1.0, 'USER_VALUE', NULL, NULL, '{"logic":"AND","clauses":[{"field":"age","op":"LT","value":30}]}'::jsonb),
  (8, 'Apply age <30 discount (x0.90)', '*', 0.90, 'PREVIOUS_RESULT', NULL, NULL, '{"logic":"AND","clauses":[]}'::jsonb),
  (9, 'ENDIF age discount', 'ENDIF', 1.0, 'USER_VALUE', NULL, NULL, '{"logic":"AND","clauses":[]}'::jsonb),
  (10, 'IF smoker != 0', 'IF', 1.0, 'USER_VALUE', NULL, NULL, '{"logic":"AND","clauses":[{"field":"smoker","op":"NEQ","value":0}]}'::jsonb),
  (11, 'Apply smoker loading (x1.50)', '*', 1.50, 'PREVIOUS_RESULT', NULL, NULL, '{"logic":"AND","clauses":[]}'::jsonb),
  (12, 'ENDIF smoker', 'ENDIF', 1.0, 'USER_VALUE', NULL, NULL, '{"logic":"AND","clauses":[]}'::jsonb),
  (13, 'IF gender == 1 (male)', 'IF', 1.0, 'USER_VALUE', NULL, NULL, '{"logic":"AND","clauses":[{"field":"gender","op":"EQ","value":1}]}'::jsonb),
  (14, 'Male factor (x1.10)', '*', 1.10, 'PREVIOUS_RESULT', NULL, NULL, '{"logic":"AND","clauses":[]}'::jsonb),
  (15, 'ELSE female', 'ELSE', 1.0, 'USER_VALUE', NULL, NULL, '{"logic":"AND","clauses":[]}'::jsonb),
  (16, 'Female factor (x1.05)', '*', 1.05, 'PREVIOUS_RESULT', NULL, NULL, '{"logic":"AND","clauses":[]}'::jsonb),
  (17, 'ENDIF gender', 'ENDIF', 1.0, 'USER_VALUE', NULL, NULL, '{"logic":"AND","clauses":[]}'::jsonb)
) AS s(seq_no, description, operator, factor, parameter_type, user_value, user_label, condition)
WHERE NOT EXISTS (SELECT 1 FROM public.uw_formula_step WHERE formula_id = v_formula_id AND seq_no = s.seq_no);

-- ============================================================
-- 2. FCL formula: "Free Cover Limit with IN / NOT_IN operators"
-- ============================================================
-- Business rule: FCL varies by occupation class
--   White collar (1,2) -> FCL = 5,000,000
--   Blue collar (3,4) -> FCL = 2,000,000
--   High risk (5,6,7) -> FCL = 500,000
--   If employer_code IN ('CORP001','CORP002') -> override to 10,000,000
--   If employer_code NOT_IN ('EXCLUDED001','EXCLUDED002') -> standard FCL

INSERT INTO public.uw_formula (tenant_id, formula_name, description, formula_type, product_code, is_active, effective_date, version, created_by, updated_by)
SELECT v_tenant, 'FCL_OCCUPATION_DEMO',
       'Demo: FCL with IN / NOT_IN occupation and employer checks',
       'FCL', NULL, true, CURRENT_DATE, 1, 'seed', 'seed'
WHERE NOT EXISTS (SELECT 1 FROM public.uw_formula WHERE tenant_id = v_tenant AND formula_name = 'FCL_OCCUPATION_DEMO');

SELECT id INTO v_formula_id FROM public.uw_formula WHERE tenant_id = v_tenant AND formula_name = 'FCL_OCCUPATION_DEMO';

-- Reference table for occupation class FCL
INSERT INTO public.uw_reference_table (tenant_id, table_code, table_name, description, key_field, is_active, created_by, updated_by)
SELECT v_tenant, 'FCL_OCCUPATION_TABLE',
       'FCL by Occupation Class',
       'EXACT match on occupation_class (1-7)',
       'occupation_class', true, 'seed', 'seed'
WHERE NOT EXISTS (SELECT 1 FROM public.uw_reference_table WHERE tenant_id = v_tenant AND table_code = 'FCL_OCCUPATION_TABLE');

SELECT id INTO v_ref_table_id FROM public.uw_reference_table WHERE tenant_id = v_tenant AND table_code = 'FCL_OCCUPATION_TABLE';

INSERT INTO public.uw_reference_table_row (reference_table_id, match_type, match_value, output_value, is_active, sort_order)
SELECT v_ref_table_id, 'EXACT', v.occ_class, v.fcl, true, v.ord
FROM (VALUES
  (1, '1', 5000000), (2, '2', 5000000),
  (3, '3', 2000000), (4, '4', 2000000),
  (5, '5', 500000),  (6, '6', 500000),  (7, '7', 500000)
) AS v(ord, occ_class, fcl)
WHERE NOT EXISTS (SELECT 1 FROM public.uw_reference_table_row WHERE reference_table_id = v_ref_table_id AND match_value = v.occ_class);

INSERT INTO public.uw_formula_step (formula_id, seq_no, description, operator, factor, parameter_type, user_value, user_label, scale_id, reference_table_id, condition)
SELECT v_formula_id, s.seq_no, s.description, s.operator, s.factor, s.parameter_type, s.user_value, s.user_label, NULL, s.ref_table_id, s.condition::jsonb
FROM (VALUES
  (1, 'Base FCL from occupation table', '+', 1.0, 'REFERENCE_TABLE', NULL, 'occupation_class', v_ref_table_id, '{"logic":"AND","clauses":[]}'::jsonb),
  (2, 'IF employer IN (CORP001,CORP002) THEN 10000000 override', 'IF', 1.0, 'USER_VALUE', NULL, NULL, NULL, '{"logic":"AND","clauses":[{"field":"employer_code","op":"IN","value":["CORP001","CORP002"]}]}'::jsonb),
  (3, 'Override FCL to 10000000', '+', 10000000, 'USER_VALUE', 10000000, NULL, NULL, '{"logic":"AND","clauses":[]}'::jsonb),
  (4, 'ELSE check exclusions', 'ELSE', 1.0, 'USER_VALUE', NULL, NULL, NULL, '{"logic":"AND","clauses":[]}'::jsonb),
  (5, 'IF employer NOT_IN excluded list', 'IF', 1.0, 'USER_VALUE', NULL, NULL, NULL, '{"logic":"AND","clauses":[{"field":"employer_code","op":"NOT_IN","value":["EXCLUDED001","EXCLUDED002"]}]}'::jsonb),
  (6, 'Keep base FCL (no change)', '+', 0, 'PREVIOUS_RESULT', NULL, NULL, NULL, '{"logic":"AND","clauses":[]}'::jsonb),
  (7, 'ENDIF not excluded', 'ENDIF', 1.0, 'USER_VALUE', NULL, NULL, NULL, '{"logic":"AND","clauses":[]}'::jsonb),
  (8, 'ENDIF employer override', 'ENDIF', 1.0, 'USER_VALUE', NULL, NULL, NULL, '{"logic":"AND","clauses":[]}'::jsonb)
) AS s(seq_no, description, operator, factor, parameter_type, user_value, user_label, ref_table_id, condition)
WHERE NOT EXISTS (SELECT 1 FROM public.uw_formula_step WHERE formula_id = v_formula_id AND seq_no = s.seq_no);

-- ============================================================
-- 3. SAR formula: "Sum at Risk with CONTAINS_ANY / STARTS_WITH / ENDS_WITH"
-- ============================================================
-- Business rule: SAR calculation with medical condition checks
--   Base SAR = Face Amount - Policy Reserve
--   If hazard_types CONTAINS_ANY ('AVIATION','SCUBA','MOUNTAINEERING') -> reduce SAR by 20%
--   If diagnosis_codes STARTS_WITH 'C' (cancer ICD-10) -> require medical exam
--   If diagnosis_codes ENDS_WITH '9' (unspecified) -> flag for review
--   If risk_group BETWEEN 1 AND 3 -> standard aggregation

INSERT INTO public.uw_formula (tenant_id, formula_name, description, formula_type, product_code, is_active, effective_date, version, created_by, updated_by)
SELECT v_tenant, 'SAR_MEDICAL_DEMO',
       'Demo: SAR with CONTAINS_ANY, STARTS_WITH, ENDS_WITH, BETWEEN',
       'SAR', NULL, true, CURRENT_DATE, 1, 'seed', 'seed'
WHERE NOT EXISTS (SELECT 1 FROM public.uw_formula WHERE tenant_id = v_tenant AND formula_name = 'SAR_MEDICAL_DEMO');

SELECT id INTO v_formula_id FROM public.uw_formula WHERE tenant_id = v_tenant AND formula_name = 'SAR_MEDICAL_DEMO';

INSERT INTO public.uw_formula_step (formula_id, seq_no, description, operator, factor, parameter_type, user_value, user_label, scale_id, reference_table_id, condition)
SELECT v_formula_id, s.seq_no, s.description, s.operator, s.factor, s.parameter_type, s.user_value, s.user_label, NULL, NULL, s.condition::jsonb
FROM (VALUES
  (1, 'Start with face amount', '+', 1.0, 'SUM_ASSURED', NULL, NULL, '{"logic":"AND","clauses":[]}'::jsonb),
  (2, 'Subtract policy reserve', '-', 1.0, 'POLICY_RESERVE', NULL, NULL, '{"logic":"AND","clauses":[]}'::jsonb),
  (3, 'IF hazard CONTAINS_ANY (AVIATION,SCUBA,MOUNTAINEERING)', 'IF', 1.0, 'USER_VALUE', NULL, NULL, '{"logic":"AND","clauses":[{"field":"hazard_types","op":"CONTAINS_ANY","value":["AVIATION","SCUBA","MOUNTAINEERING"]}]}'::jsonb),
  (4, 'Reduce SAR by 20% (x0.80)', '*', 0.80, 'PREVIOUS_RESULT', NULL, NULL, '{"logic":"AND","clauses":[]}'::jsonb),
  (5, 'ENDIF hazard', 'ENDIF', 1.0, 'USER_VALUE', NULL, NULL, '{"logic":"AND","clauses":[]}'::jsonb),
  (6, 'IF diagnosis STARTS_WITH C (cancer)', 'IF', 1.0, 'USER_VALUE', NULL, NULL, '{"logic":"AND","clauses":[{"field":"diagnosis_codes","op":"STARTS_WITH","value":"C"}]}'::jsonb),
  (7, 'Add medical exam requirement flag', '+', 1.0, 'USER_VALUE', 1, NULL, '{"logic":"AND","clauses":[]}'::jsonb),
  (8, 'ENDIF cancer', 'ENDIF', 1.0, 'USER_VALUE', NULL, NULL, '{"logic":"AND","clauses":[]}'::jsonb),
  (9, 'IF diagnosis ENDS_WITH 9 (unspecified)', 'IF', 1.0, 'USER_VALUE', NULL, NULL, '{"logic":"AND","clauses":[{"field":"diagnosis_codes","op":"ENDS_WITH","value":"9"}]}'::jsonb),
  (10, 'Add review flag', '+', 1.0, 'USER_VALUE', 1, NULL, '{"logic":"AND","clauses":[]}'::jsonb),
  (11, 'ENDIF unspecified', 'ENDIF', 1.0, 'USER_VALUE', NULL, NULL, '{"logic":"AND","clauses":[]}'::jsonb),
  (12, 'IF risk_group BETWEEN 1 AND 3', 'IF', 1.0, 'USER_VALUE', NULL, NULL, '{"logic":"AND","clauses":[{"field":"risk_group","op":"BETWEEN","min":1,"max":3}]}'::jsonb),
  (13, 'Standard aggregation factor', '*', 1.0, 'PREVIOUS_RESULT', NULL, NULL, '{"logic":"AND","clauses":[]}'::jsonb),
  (14, 'ENDIF risk group', 'ENDIF', 1.0, 'USER_VALUE', NULL, NULL, '{"logic":"AND","clauses":[]}'::jsonb)
) AS s(seq_no, description, operator, factor, parameter_type, user_value, user_label, condition)
WHERE NOT EXISTS (SELECT 1 FROM public.uw_formula_step WHERE formula_id = v_formula_id AND seq_no = s.seq_no);

-- ============================================================
-- 4. GOTO example: "Premium with Jump Logic"
-- ============================================================
-- Business rule: Skip loading steps for preferred risks
--   Step 1-3: Calculate base premium
--   Step 4: IF preferred_risk == 1 GOTO step 10 (skip all loadings)
--   Step 5-9: Various loadings (age, smoker, BMI, etc.)
--   Step 10: Apply final modal factor

INSERT INTO public.uw_formula (tenant_id, formula_name, description, formula_type, product_code, is_active, effective_date, version, created_by, updated_by)
SELECT v_tenant, 'PREMIUM_GOTO_DEMO',
       'Demo: GOTO jump operator for preferred risk fast-path',
       'BASE_PREMIUM', NULL, true, CURRENT_DATE, 1, 'seed', 'seed'
WHERE NOT EXISTS (SELECT 1 FROM public.uw_formula WHERE tenant_id = v_tenant AND formula_name = 'PREMIUM_GOTO_DEMO');

SELECT id INTO v_formula_id FROM public.uw_formula WHERE tenant_id = v_tenant AND formula_name = 'PREMIUM_GOTO_DEMO';

INSERT INTO public.uw_formula_step (formula_id, seq_no, description, operator, factor, parameter_type, user_value, user_label, scale_id, reference_table_id, condition)
SELECT v_formula_id, s.seq_no, s.description, s.operator, s.factor, s.parameter_type, s.user_value, s.user_label, NULL, NULL, s.condition::jsonb
FROM (VALUES
  (1, 'Base: face_amount / 1000', '+', 1.0, 'SUM_ASSURED', NULL, NULL, '{"logic":"AND","clauses":[]}'::jsonb),
  (2, 'Multiply by rate 2.50', '*', 2.50, 'USER_VALUE', 1.0, NULL, '{"logic":"AND","clauses":[]}'::jsonb),
  (3, 'IF preferred_risk == 1 GOTO step 10', 'IF', 1.0, 'USER_VALUE', NULL, NULL, '{"logic":"AND","clauses":[{"field":"preferred_risk","op":"EQ","value":1}]}'::jsonb),
  (4, 'Jump to final modal (step 10)', 'GOTO', 10.0, 'USER_VALUE', NULL, NULL, '{"logic":"AND","clauses":[]}'::jsonb),
  (5, 'ENDIF preferred', 'ENDIF', 1.0, 'USER_VALUE', NULL, NULL, '{"logic":"AND","clauses":[]}'::jsonb),
  (6, 'Age loading: IF age >= 45 * 1.15', 'IF', 1.0, 'USER_VALUE', NULL, NULL, '{"logic":"AND","clauses":[{"field":"age","op":"GTE","value":45}]}'::jsonb),
  (7, 'Age loading factor', '*', 1.15, 'PREVIOUS_RESULT', NULL, NULL, '{"logic":"AND","clauses":[]}'::jsonb),
  (8, 'ENDIF age', 'ENDIF', 1.0, 'USER_VALUE', NULL, NULL, '{"logic":"AND","clauses":[]}'::jsonb),
  (9, 'Smoker loading: IF smoker == 1 * 1.50', 'IF', 1.0, 'USER_VALUE', NULL, NULL, '{"logic":"AND","clauses":[{"field":"smoker","op":"EQ","value":1}]}'::jsonb),
  (10, 'Smoker loading factor', '*', 1.50, 'PREVIOUS_RESULT', NULL, NULL, '{"logic":"AND","clauses":[]}'::jsonb),
  (11, 'ENDIF smoker', 'ENDIF', 1.0, 'USER_VALUE', NULL, NULL, '{"logic":"AND","clauses":[]}'::jsonb),
  (12, 'Final modal factor (monthly)', '*', 0.09, 'USER_VALUE', 1.0, NULL, '{"logic":"AND","clauses":[]}'::jsonb)
) AS s(seq_no, description, operator, factor, parameter_type, user_value, user_label, condition)
WHERE NOT EXISTS (SELECT 1 FROM public.uw_formula_step WHERE formula_id = v_formula_id AND seq_no = s.seq_no);

END $$;

-- ============================================================
-- Summary of Operators Demonstrated
-- ============================================================
-- Premium Engine (arithmetic/comparison on accumulated result):
--   + - * / % >= <= > < != ==
--
-- SAR Engine (condition tree ops in IF steps):
--   EQ NEQ GT GTE LT LTE BETWEEN
--   IN NOT_IN CONTAINS_ANY NOT_CONTAINS_ANY
--   STARTS_WITH ENDS_WITH
--
-- Flow Control (both engines):
--   IF ELSE ENDIF GOTO
--
-- To view in UI: Go to Formula Engine page, filter by formula_type (PREMIUM/FCL/SAR)
-- and open each formula to see the step-by-step logic.
