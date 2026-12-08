# RiskUW Industry-Standard Underwriting Scales, Premium Formulas and Benefit Formulas Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Enhance the existing RiskUW platform with a comprehensive, configurable library of 25+ industry-standard underwriting scales, premium calculation formulas (base rate, substandard loading, flat extra, GST, modal factors), benefit formulas, FCL formulas, SAR formulas, and reference table management — all integrated with existing products and workflows.

**Architecture:** Build on existing RiskUW architecture — PostgreSQL RLS with session variables, uw_rate_scale/uw_scale_tranche for UW/PREMIUM scales, uw_formula/uw_formula_step for formula engine (formula types: BASE_PREMIUM, SUBSTANDARD_LOADING, FLAT_EXTRA, GST, PREMIUM, BENEFIT, FCL, SAR, MEDICAL, FINANCIAL, REINSURANCE, DECISION), uw_reference_table for lookup tables, uw_product_scale for product attachments, modal_factor_config and premium_gst_config for premium components. Extend rather than replace. All new configurations are tenant-scoped and versioned.

**Tech Stack:** FastAPI (Python 3.10), PostgreSQL 16 with pgvector, React/TypeScript frontend (Ant Design), Docker Compose, Redis, Vault for secrets.

**Spec:** 10-phase specification provided in pasted content (RiskUW Industry-Standard Underwriting Scales, Premium Formulas and Benefit Formulas).

## Global Constraints

- Do not create duplicate products; use existing 5 products (GRP_LIFE_001, IND-TERM-10, IND-TERM-20, TEST-NEW-001, TEST-TERM-20)
- Do not introduce parallel calculation engines; extend existing uw_formula/uw_rate_scale engine
- Do not replace existing underwriting logic; add configurable scales/formulas
- Do not change existing product identifiers
- Do not modify existing customer or tenant configurations
- Do not introduce breaking database migrations; additive only
- Do not hardcode product-specific calculations in application code
- All scales/formulas must be configurable, not embedded in code
- Maintain tenant isolation via RLS (app.current_tenant_id)
- Use existing navigation, styling, authentication, authorization mechanisms
- Export/import must be additive, idempotent, never drop/truncate/recreate production tables

## Review Focus

| Input / Failure Mode | Expected Behavior | Owner Task |
|----------------------|-------------------|------------|
| Scale with missing tranche for applicant age | Returns "No tranche matched" with clear error, not 500 | Phase 2 |
| Premium formula with circular reference (PREVIOUS_RESULT) | Detects cycle, returns validation error | Phase 3 |
| Benefit formula referencing non-existent uw_benefit_master | Fails gracefully with missing dependency error | Phase 4 |
| Product missing required BASE_PREMIUM formula | API returns formula_found=false with error message | Phase 5 |
| Export includes production user data | Export script filters to only enhancement configs | Phase 8 |
| Import detects duplicate identifier with different content | Dry-run reports conflict, apply stops transaction | Phase 8 |

---

## Phase 1 – Architecture Review & Gap Analysis (Week 1)

### Task 1.1: Document Current Architecture

**Files:**
- Create: `docs/architecture/current_architecture.md`
- Read: `backend/routers/uw_scales.py`, `backend/routers/formula.py`, `backend/routers/premium_formula.py`, `backend/services/uw_engine.py`, `backend/services/premium_engine.py`, `backend/services/formula_registry.py`, `backend/services/formula_context.py`

- [ ] **Step 1:** Map existing tables: products, uw_rate_scale, uw_scale_tranche, uw_tranche_detail, uw_tranche_parameter, uw_product_scale, uw_formula, uw_formula_step, uw_reference_table, uw_reference_table_row, modal_factor_config, premium_gst_config, uw_medical_standard, uw_benefit_master, uw_fcl_config
- [ ] **Step 2:** Document API endpoints: `/api/uw-scales/*`, `/api/formulas/*`, `/api/premium-formula/*`, `/api/products/*`, `/api/underwriting/*`
- [ ] **Step 3:** Document frontend pages: ProductConfigPage, FormulaEnginePage, EvaluatePage, QueuePage
- [ ] **Step 4:** Identify gaps vs. 10-phase spec (create gap analysis table)

### Task 1.2: Gap Analysis Report

**Files:**
- Create: `docs/architecture/gap_analysis.md`

- [ ] **Step 1:** Compare 25 required UW scale categories (Phase 2A) vs existing scales (7 scales: 4 UW + 3 PREMIUM, mostly test/duplicate)
- [ ] **Step 2:** Compare premium formula categories (Phase 3A-D) vs existing formulas (3 products have BASE_PREMIUM+BENEFIT+PREMIUM; missing: SUBSTANDARD_LOADING, FLAT_EXTRA, GST per product, modal factors)
- [ ] **Step 3:** Compare benefit formula categories (Phase 4A-C) vs existing (uw_benefit_master empty)
- [ ] **Step 4:** Compare product attachments (Phase 5) — only 2 of 5 products have UW+PREMIUM scales; no modal factors; no GST config
- [ ] **Step 5:** Document FCL/SAR formula support (uw_fcl_config exists but minimal)

---

## Phase 2 – Industry-Standard Underwriting Scales (Week 2-3)

### Task 2.1: Database Migration for Scale Enhancements

**Files:**
- Create: `migrations/V102__uw_scales_enhancement.sql`
- Modify: `backend/routers/uw_scales.py` (validation)

- [ ] **Step 1:** Add columns to `uw_rate_scale`: `insurance_category` (INDIVIDUAL/GROUP/CREDIT_LIFE), `applicable_product_types` (jsonb), `rating_system` (STANDARD/PREFERRED/SUBSTANDARD/TABLE_RATED/FLAT_EXTRA/PERCENTAGE_EXTRA/TEMP_EXTRA/PERM_EXTRA/POSTPONE/DECLINE/REFERRAL_MANUAL), `version` (integer, default 1), `insurer_overrides` (jsonb), `audit_history` (jsonb)
- [ ] **Step 2:** Add columns to `uw_scale_tranche`: `rating_category`, `rating_factor` (numeric), `underwriting_outcome` (STANDARD/SUBSTANDARD/TABLE_1..TABLE_16/FLAT_EXTRA/POSTPONE/DECLINE/REFERRAL_MANUAL), `referral_condition` (jsonb)
- [ ] **Step 3:** Add indexes on insurance_category, applicable_product_types, rating_system
- [ ] **Step 4:** Run migration, verify with `docker exec riskuw_postgres psql -U uw_user -d uw_platform -c "\d uw_rate_scale"`

### Task 2.2: Create 25 Life Insurance Underwriting Scales (Phase 2A)

**Files:**
- Create: `scripts/seed/seed_uw_scales_individual.py`

- [ ] **Step 1:** Create seed script for 25 individual life UW scales:
  1. Age-based underwriting (age bands with debit points)
  2. Height/Weight assessment (build chart)
  3. BMI classification
  4. Build/body composition
  5. Blood pressure assessment (systolic/diastolic bands)
  6. Diabetes underwriting (type 1/2, control level)
  7. HbA1c assessment
  8. Cholesterol/lipid profile (total, LDL, HDL, triglycerides)
  9. Cardiac risk assessment
  10. Respiratory conditions (asthma, COPD)
  11. Kidney function (creatinine, eGFR)
  12. Liver function (ALT, AST, GGT)
  13. Cancer history (type, stage, years since treatment)
  14. Neurological conditions
  15. Musculoskeletal conditions
  16. Smoking/tobacco usage (current/former/never, pack-years)
  17. Alcohol consumption
  18. Family medical history
  19. Occupational risk (hazard class)
  20. Hazardous hobbies/activities
  21. Financial underwriting (income multiple, net worth)
  22. Medical exam requirements
  23. Lab investigation requirements
  24. Previous insurance history
  25. Adverse medical history
- [ ] **Step 2:** Each scale: scale_type='UW', insurance_category='INDIVIDUAL', applicable_product_types=['INDIVIDUAL_TERM','WHOLE_LIFE','ENDOWMENT'], version=1, is_active=true, tranches with age bands and parameter ranges
- [ ] **Step 3:** Run seed script, verify: `SELECT name, scale_type, insurance_category FROM uw_rate_scale WHERE tenant_id='00000000-0000-0000-0000-000000000001' AND scale_type='UW';`

### Task 2.3: Create Underwriting Rating Scales (Phase 2B)

**Files:**
- Create: `scripts/seed/seed_rating_scales.py`

- [ ] **Step 1:** Create rating system scales:
  - Standard (rating_factor=1.0)
  - Preferred (rating_factor=0.85)
  - Substandard Table 1-16 (rating_factor=1.25 to 4.0)
  - Flat Extra (flat_extra_per_mille configurable)
  - Percentage Extra (pct_extra configurable)
  - Temporary Extra (duration_years, extra_per_mille)
  - Permanent Extra
  - Postpone (postpone_months)
  - Decline
  - Medical Referral
  - Financial Referral
  - Manual Underwriter Review
- [ ] **Step 2:** Make table rating nomenclature configurable (not hardcoded to Table 1-16)
- [ ] **Step 3:** Run seed, verify rating_system column populated

### Task 2.4: Create Group Insurance Underwriting Scales (Phase 2C)

**Files:**
- Create: `scripts/seed/seed_uw_scales_group.py`

- [ ] **Step 1:** Create 14 group UW scales:
  1. Employee age distribution
  2. Group size (member count bands)
  3. Industry/occupational classification
  4. Geographic risk
  5. Claims experience (loss ratio bands)
  6. Average sum assured
  7. Member participation rate
  8. Existing coverage
  9. Group medical history
  10. Employer financial profile
  11. Free cover limits
  12. Medical underwriting thresholds
  13. Member-level risk classification
  14. Group-level risk classification
- [ ] **Step 2:** Set insurance_category='GROUP', applicable_product_types=['GROUP_TERM','GROUP_CREDIT_LIFE']
- [ ] **Step 3:** Run seed, verify

### Task 2.5: Create Credit Life Underwriting Scales (Phase 2D)

**Files:**
- Create: `scripts/seed/seed_uw_scales_credit.py`

- [ ] **Step 1:** Create 10 credit life scales:
  1. Loan amount bands
  2. Loan tenure bands
  3. Borrower age bands
  4. Outstanding loan balance
  5. Loan repayment profile
  6. Occupation risk
  7. Medical risk
  8. Sum assured to loan ratio
  9. Single-life vs joint-life
  10. Loan-to-insurance coverage relationship
- [ ] **Step 2:** Set insurance_category='CREDIT_LIFE', applicable_product_types=['CREDIT_LIFE_SINGLE','CREDIT_LIFE_JOINT']
- [ ] **Step 3:** Run seed, verify

### Task 2.6: Scale Configuration API & Validation

**Files:**
- Modify: `backend/routers/uw_scales.py` (add new fields to schemas, validation)
- Test: `tests/test_uw_scales.py`

- [ ] **Step 1:** Update Pydantic schemas in uw_scales.py for new fields
- [ ] **Step 2:** Add validation: age bands don't overlap, parameter ranges valid, rating categories consistent
- [ ] **Step 3:** Add test for scale CRUD with new fields
- [ ] **Step 4:** Test: `pytest tests/test_uw_scales.py -v`

---

## Phase 3 – Premium Calculation Formulas (Week 3-4)

### Task 3.1: Database Migration for Formula Enhancements

**Files:**
- Create: `migrations/V103__premium_formula_enhancement.sql`

- [ ] **Step 1:** Add columns to `uw_formula`: `formula_category` (BASIC_RISK/AGE_BASED/GENDER_BASED/SUM_ASSURED_BASED/TERM_BASED/PPT_BASED/MORTALITY_BASED/MEDICAL_EXTRA/TABLE_RATED_EXTRA/FLAT_EXTRA/OCCUPATIONAL_EXTRA/SMOKING_EXTRA/DISCOUNT_LOADING/POLICY_LEVEL/ADMIN_CHARGES/RIDERS/TAXES/FINAL_PAYABLE), `input_parameters` (jsonb schema), `rounding_rules` (jsonb), `validation_conditions` (jsonb), `calculation_explanation` (text)
- [ ] **Step 2:** Add columns to `uw_formula_step`: `min_limit`, `max_limit`, `rounding_precision`, `conditional_expression` (for IF/ELSE/ENDIF)
- [ ] **Step 3:** Ensure formula_type CHECK constraint includes all Phase 3 categories
- [ ] **Step 4:** Run migration, verify

### Task 3.2: Individual Life Premium Formulas (Phase 3A)

**Files:**
- Create: `scripts/seed/seed_premium_formulas_individual.py`

- [ ] **Step 1:** Create formulas for each existing individual product (IND-TERM-10, IND-TERM-20, TEST-NEW-001, TEST-TERM-20):
  - BASE_PREMIUM: Basic risk premium + age-based + gender-based (where permitted) + sum assured + term
  - SUBSTANDARD_LOADING: Table rating multiplier (1.25-4.0)
  - FLAT_EXTRA: Per mille extra premium
  - GST: First year 18%, renewal 5% (configurable per product)
  - PREMIUM: Final premium = (BASE_PREMIUM + SUBSTANDARD_LOADING + FLAT_EXTRA) * modal_factor + GST
  - Modal factors: ANNUAL=1.0, HALF_YEARLY=0.51, QUARTERLY=0.26, MONTHLY=0.09
- [ ] **Step 2:** Use RATE_SCALE steps referencing PREMIUM scales, USER_LABEL for configurable inputs
- [ ] **Step 3:** Run seed, verify formulas attached to products

### Task 3.3: Group Life Premium Formulas (Phase 3B)

**Files:**
- Create: `scripts/seed/seed_premium_formulas_group.py`

- [ ] **Step 1:** Create formulas for GRP_LIFE_001:
  - BASE_PREMIUM: Per-thousand rate * sum assured / 1000
  - Age-band premium (member-level)
  - Group experience adjustment
  - Occupational risk loading
  - Free cover limit adjustment
  - Total group premium = SUM(member premiums)
- [ ] **Step 2:** Run seed, verify

### Task 3.4: Credit Life Premium Formulas (Phase 3C)

**Files:**
- Create: `scripts/seed/seed_premium_formulas_credit.py`

- [ ] **Step 1:** Create credit life formulas:
  - Single premium (level coverage)
  - Monthly reducing balance premium
  - Reducing sum assured premium
  - Loan tenure-based premium
  - Age-based loading
  - Joint borrower premium
  - Outstanding balance-based premium
- [ ] **Step 2:** Run seed, verify (when credit products exist)

### Task 3.5: Premium Components Configuration (Phase 3D)

**Files:**
- Modify: `backend/routers/premium_formula.py` (ensure modal factor & GST endpoints work)
- Create: `scripts/seed/seed_modal_factors.py`, `scripts/seed/seed_gst_config.py`

- [ ] **Step 1:** Seed modal_factor_config for all 5 products with standard factors
- [ ] **Step 2:** Seed premium_gst_config for all 5 products (first_year=18%, renewal=5%)
- [ ] **Step 3:** Verify endpoints: `GET /api/premium-formula/{product_code}/modal-factors`, `GET /api/premium-formula/{product_code}/gst`

### Task 3.6: Formula Engine Validation & Tests

**Files:**
- Modify: `backend/services/formula_registry.py`, `backend/services/premium_engine.py`
- Test: `tests/test_premium_formulas.py`

- [ ] **Step 1:** Add parameter spec validation for new formula categories
- [ ] **Step 2:** Add circular reference detection for PREVIOUS_RESULT
- [ ] **Step 3:** Add calculation explanation generation
- [ ] **Step 4:** Write tests for each formula category with expected values
- [ ] **Step 5:** Test: `pytest tests/test_premium_formulas.py -v`

---

## Phase 4 – Benefit Calculation Formulas (Week 4-5)

### Task 4.1: Database Migration for Benefit Formulas

**Files:**
- Create: `migrations/V104__benefit_formula_enhancement.sql`

- [ ] **Step 1:** Add columns to `uw_benefit_master`: `benefit_category` (DEATH/ACCIDENTAL_DEATH/PERMANENT_DISABILITY/CRITICAL_ILLNESS/TERMINAL_ILLNESS/WAIVER_OF_PREMIUM/RIDER/MATURITY/SURVIVAL/SURRENDER/GROUP_LIFE/SALARY_MULTIPLE/FIXED_SUM_ASSURED/GRADE_BASED/DESIGNATION_BASED/DEPENDENT_COVERAGE/LOAN_BALANCE/REDUCING_SA/LEVEL_SA/JOINT_BORROWER/LOAN_SETTLEMENT/PARTIAL_REPAYMENT), `input_parameters` (jsonb), `mathematical_expression` (text), `eligibility_conditions` (jsonb), `max_benefit_limit`, `min_benefit_limit`, `waiting_period_days`, `exclusions` (jsonb)
- [ ] **Step 2:** Add `uw_benefit_formula` table linking benefits to uw_formula (formula_type='BENEFIT')
- [ ] **Step 3:** Run migration, verify

### Task 4.2: Individual Life Benefit Formulas (Phase 4A)

**Files:**
- Create: `scripts/seed/seed_benefit_formulas_individual.py`

- [ ] **Step 1:** Create 10 individual benefit formulas per product:
  1. Basic death benefit (face amount)
  2. Accidental death benefit (2x or 3x face amount)
  3. Permanent disability benefit
  4. Critical illness benefit
  5. Terminal illness benefit (accelerated)
  6. Waiver of premium benefit
  7. Rider benefits
  8. Maturity benefit (for endowment)
  9. Survival benefit
  10. Surrender value
- [ ] **Step 2:** Use BENEFIT formula_type with SAR_EXPRESSION or FACE_AMOUNT
- [ ] **Step 3:** Run seed, verify in uw_benefit_master

### Task 4.3: Group Insurance Benefit Formulas (Phase 4B)

**Files:**
- Create: `scripts/seed/seed_benefit_formulas_group.py`

- [ ] **Step 1:** Create 10 group benefit formulas:
  1. Basic group life benefit
  2. Salary multiple-based benefit
  3. Fixed sum assured benefit
  4. Grade-based benefit
  5. Designation-based benefit
  6. Accidental death benefit
  7. Disability benefit
  8. Dependent coverage
  9. Member-level benefit
  10. Total group benefit exposure
- [ ] **Step 2:** Run seed, verify

### Task 4.4: Credit Life Benefit Formulas (Phase 4C)

**Files:**
- Create: `scripts/seed/seed_benefit_formulas_credit.py`

- [ ] **Step 1:** Create 8 credit life benefit formulas:
  1. Outstanding loan balance benefit
  2. Reducing sum assured benefit
  3. Level sum assured benefit
  4. Joint borrower benefit
  5. Loan settlement benefit
  6. Partial repayment adjustment
  7. Maximum coverage limit
  8. Benefit payable on death
- [ ] **Step 2:** Run seed, verify

### Task 4.5: Benefit Formula API & Tests

**Files:**
- Create: `backend/routers/benefit_formula.py`
- Test: `tests/test_benefit_formulas.py`

- [ ] **Step 1:** Create benefit formula CRUD endpoints (mirror premium_formula.py patterns)
- [ ] **Step 2:** Add benefit calculation endpoint
- [ ] **Step 3:** Write tests with expected benefit amounts
- [ ] **Step 4:** Test: `pytest tests/test_benefit_formulas.py -v`

---

## Phase 5 – Product Configuration & Attachments (Week 5)

### Task 5.1: Attach Scales & Formulas to Products

**Files:**
- Create: `scripts/seed/seed_product_attachments.py`

- [ ] **Step 1:** For each of 5 products, attach:
  - IND-TERM-10: 25 individual UW scales + 3 premium formulas (BASE_PREMIUM, BENEFIT, PREMIUM) + SUBSTANDARD_LOADING + FLAT_EXTRA + GST + modal factors + 10 benefit formulas
  - IND-TERM-20: Same as IND-TERM-10
  - TEST-NEW-001: Same
  - TEST-TERM-20: Same
  - GRP_LIFE_001: 14 group UW scales + group premium formulas + group benefit formulas + modal factors + GST
- [ ] **Step 2:** Insert into uw_product_scale for scale attachments
- [ ] **Step 3:** Verify uw_formula records have correct product_code and tenant_id
- [ ] **Step 4:** Verify modal_factor_config and premium_gst_config for all products

### Task 5.2: Product Configuration API Enhancement

**Files:**
- Modify: `backend/routers/products.py` (add scales/formulas/benefits to product detail)
- Modify: `frontend/src/pages/ProductConfigPage.tsx` (display attachments)

- [ ] **Step 1:** Extend product detail response to include attached scales, formulas, benefits
- [ ] **Step 2:** Add "Scales", "Premium Formulas", "Benefit Formulas" tabs in ProductConfigPage
- [ ] **Step 3:** Test: product detail shows all attachments

### Task 5.3: Formula Testing & Simulation Endpoint

**Files:**
- Modify: `backend/routers/premium_formula.py` (enhance calculate endpoint)
- Test: `tests/test_product_integration.py`

- [ ] **Step 1:** Enhance `/calculate` to return breakdown for all formula types
- [ ] **Step 2:** Add underwriting evaluation integration (call uw_scales evaluate)
- [ ] **Step 3:** Write integration tests for each product
- [ ] **Step 4:** Test: `pytest tests/test_product_integration.py -v`

---

## Phase 6 – Frontend & API Integration (Week 6)

### Task 6.1: Underwriting Scale Management UI

**Files:**
- Create: `frontend/src/pages/UWScaleManagementPage.tsx`
- Modify: `frontend/src/api/client.ts` (add uw_scales API)
- Modify: `frontend/src/App.tsx` (add route)

- [ ] **Step 1:** Create scale list view with filters (type, category, active)
- [ ] **Step 2:** Create scale detail view with tranche tree
- [ ] **Step 3:** Create scale create/edit form (tranches, parameters, details inline)
- [ ] **Step 4:** Add product attachment management
- [ ] **Step 5:** Add evaluation test panel

### Task 6.2: Premium Formula Management UI

**Files:**
- Create: `frontend/src/pages/PremiumFormulaManagementPage.tsx`
- Modify: `frontend/src/api/client.ts` (add premium_formula API)

- [ ] **Step 1:** Formula list by product with type badges
- [ ] **Step 2:** Formula builder (steps with parameter_type dropdown, user_label, scale/reference table pickers)
- [ ] **Step 3:** Modal factor & GST config panels
- [ ] **Step 4:** Test calculation panel with applicant data input
- [ ] **Step 5:** Calculation breakdown display

### Task 6.3: Benefit Formula Management UI

**Files:**
- Create: `frontend/src/pages/BenefitFormulaManagementPage.tsx`
- Modify: `frontend/src/api/client.ts` (add benefit_formula API)

- [ ] **Step 1:** Benefit list by product/category
- [ ] **Step 2:** Benefit formula builder
- [ ] **Step 3:** Benefit calculation test panel

### Task 6.4: Product Configuration Integration

**Files:**
- Modify: `frontend/src/pages/ProductConfigPage.tsx`

- [ ] **Step 1:** Add tabs: Scales, Premium Formulas, Benefit Formulas, Mappings
- [ ] **Step 2:** Show attached configurations with status
- [ ] **Step 3:** Add "Missing Configurations" warning panel
- [ ] **Step 4:** Link to management pages

### Task 6.5: Navigation & Permissions

**Files:**
- Modify: `frontend/src/components/Layout/Sidebar.tsx`
- Modify: `frontend/src/hooks/usePermissions.ts`

- [ ] **Step 1:** Add menu items: "Underwriting Scales", "Premium Formulas", "Benefit Formulas"
- [ ] **Step 2:** Restrict to admin/super_admin/underwriter roles
- [ ] **Step 3:** Test all navigation flows

---

## Phase 7 – Comprehensive Testing (Week 7)

### Task 7.1: Underwriting Scale Tests

**Files:**
- Create: `tests/test_uw_scale_evaluation.py`

- [ ] **Step 1:** For each of 25+ individual scales: test min/max boundary, below/above min/max, intermediate values, referral conditions, standard/substandard outcomes, invalid/missing inputs
- [ ] **Step 2:** For each rating scale: test each rating category output
- [ ] **Step 3:** For each of 14 group scales: test with group data
- [ ] **Step 4:** For each of 10 credit scales: test with credit data
- [ ] **Step 5:** Run: `pytest tests/test_uw_scale_evaluation.py -v`

### Task 7.2: Premium Formula Tests

**Files:**
- Create: `tests/test_premium_calculation.py`

- [ ] **Step 1:** For each product's BASE_PREMIUM: test normal calc, min/max age, different terms, different sum assured, additional loadings, discounts, payment frequencies, rounding
- [ ] **Step 2:** Test SUBSTANDARD_LOADING with table ratings 1-16
- [ ] **Step 3:** Test FLAT_EXTRA with various per mille values
- [ ] **Step 4:** Test GST first year vs renewal
- [ ] **Step 5:** Test modal factors all 4 modes
- [ ] **Step 6:** Compare against independently calculated expected values
- [ ] **Step 7:** Run: `pytest tests/test_premium_calculation.py -v`

### Task 7.3: Benefit Formula Tests

**Files:**
- Create: `tests/test_benefit_calculation.py`

- [ ] **Step 1:** For each benefit formula: normal calc, max/min benefit, eligibility, exclusions, waiting periods, partial coverage, invalid inputs
- [ ] **Step 2:** Run: `pytest tests/test_benefit_calculation.py -v`

### Task 7.4: Product-Level Integration Tests

**Files:**
- Create: `tests/test_e2e_product_workflow.py`

- [ ] **Step 1:** For each product: verify all scales/formulas/benefits attached
- [ ] **Step 2:** Execute underwriting calculation → premium calculation → benefit calculation
- [ ] **Step 3:** Verify outputs against expected values
- [ ] **Step 4:** Verify calculation explanations generated
- [ ] **Step 5:** Verify audit trail entries created
- [ ] **Step 6:** Verify tenant isolation (no cross-tenant data leakage)
- [ ] **Step 7:** Run: `pytest tests/test_e2e_product_workflow.py -v`

### Task 7.5: Test Report Generation

**Files:**
- Create: `scripts/generate_test_report.py`
- Output: `docs/testing/test_report_YYYY-MM-DD.md`

- [ ] **Step 1:** Generate report with: total products, total UW scales, total premium formulas, total benefit formulas, total product associations, tests executed, passed, failed, unresolved issues
- [ ] **Step 2:** Include sample calculations (inputs, intermediate values, outputs)

---

## Phase 8 – Export/Import Deployment Mechanism (Week 8)

### Task 8.1: Export Script

**Files:**
- Create: `scripts/export_riskuw_configurations.py`

- [ ] **Step 1:** Connect to local RiskUW database (use DATABASE_URL from .env)
- [ ] **Step 2:** Identify enhancement configurations by:
  - Scales: `insurance_category IN ('INDIVIDUAL','GROUP','CREDIT_LIFE')` AND `version = 1` AND `created_by = 'enhancement_seed'`
  - Formulas: `formula_category IS NOT NULL` AND `version = 1` AND `created_by = 'enhancement_seed'`
  - Benefits: `benefit_category IS NOT NULL` AND `version = 1` AND `created_by = 'enhancement_seed'`
  - Product mappings: `uw_product_scale` for above scales
  - Modal factors/GST: for above products
- [ ] **Step 3:** Export to JSON files:
  - `underwriting_scales.json` (scales + tranches + parameters + details)
  - `premium_formulas.json` (formulas + steps)
  - `benefit_formulas.json` (benefits + formula links)
  - `product_mappings.json` (product_code → scale_ids, formula_ids, benefit_ids)
  - `modal_factors.json`
  - `gst_config.json`
- [ ] **Step 4:** Generate `manifest.json` with record counts, identifiers, timestamps
- [ ] **Step 5:** Generate `validation_report.json` with checksums (SHA256 per file)
- [ ] **Step 6:** Package as timestamped tar.gz: `riskuw_config_export_YYYYMMDD_HHMMSS.tar.gz`
- [ ] **Step 7:** Test export locally, verify package contents

### Task 8.2: Import Script

**Files:**
- Create: `scripts/import_riskuw_configurations.py`

- [ ] **Step 1:** Accept args: `--package`, `--dry-run|--apply|--verify`, `--destination-db`
- [ ] **Step 2:** Validate package: extract, verify checksums, check manifest
- [ ] **Step 3:** Schema compatibility check (table columns exist)
- [ ] **Step 4:** Verify destination product identifiers exist
- [ ] **Step 5:** Detect duplicate identifiers (scale name+category, formula name+product, benefit code)
- [ ] **Step 6:** Validate formula references (scale_id, reference_table_id exist in destination or in package)
- [ ] **Step 7:** Implement modes:
  - `--dry-run`: All validations, report conflicts, no DB changes
  - `--apply`: Insert new records, skip identical, report conflicts, transaction per table
  - `--verify`: Post-import verification queries
- [ ] **Step 8:** Use additive, idempotent inserts (ON CONFLICT DO NOTHING for identical)
- [ ] **Step 9:** Require explicit confirmation prompt for `--apply` on production
- [ ] **Step 10:** Test dry-run against local DB, verify report

### Task 8.3: Production Deployment Documentation

**Files:**
- Create: `docs/deployment/LOCAL_TO_PRODUCTION_DEPLOYMENT.md`
- Create: `docs/deployment/ROLLBACK_RECOVERY_GUIDE.md`

- [ ] **Step 1:** Document 11-step deployment procedure
- [ ] **Step 2:** Document rollback procedure (restore from backup)
- [ ] **Step 3:** Document verification queries post-import

---

## Phase 9 – Documentation (Week 8-9)

### Task 9.1: Technical Catalogs

**Files:**
- Create: `docs/catalogs/underwriting_scales_catalog.md`
- Create: `docs/catalogs/premium_formula_catalog.md`
- Create: `docs/catalogs/benefit_formula_catalog.md`
- Create: `docs/catalogs/product_configuration_mapping.md`

- [ ] **Step 1:** Document each scale: identifier, name, category, tranches, parameters, rating outcomes
- [ ] **Step 2:** Document each formula: ID, name, type, category, expression, inputs, outputs, example calculation
- [ ] **Step 3:** Document each benefit: ID, name, category, formula, conditions, limits, example
- [ ] **Step 4:** Document product → scale/formula/benefit mappings

### Task 9.2: Technical Documentation

**Files:**
- Create: `docs/technical/formula_engine_documentation.md`
- Create: `docs/technical/api_documentation.md`
- Create: `docs/technical/testing_validation_report.md`
- Create: `docs/technical/export_script_documentation.md`
- Create: `docs/technical/import_script_documentation.md`

- [ ] **Step 1:** Formula engine: architecture, parameter types, operators, context fields, reference tables, evaluation flow
- [ ] **Step 2:** API docs: all new endpoints with request/response examples
- [ ] **Step 3:** Test report: link to Phase 7 output
- [ ] **Step 4:** Export/import script usage, options, examples

### Task 9.3: Deployment Guides

**Files:**
- Create: `docs/deployment/local_to_production_deployment_guide.md`
- Create: `docs/deployment/rollback_recovery_guide.md`

---

## Phase 10 – Final Acceptance (Week 9)

### Task 10.1: Acceptance Checklist Verification

**Files:**
- Create: `docs/acceptance/final_checklist.md`

- [ ] **Step 1:** Verify all 25+ UW scales created and evaluable
- [ ] **Step 2:** Verify all premium formula categories created and calculable
- [ ] **Step 3:** Verify all benefit formula categories created and calculable
- [ ] **Step 4:** Verify all 5 existing products have appropriate attachments
- [ ] **Step 4:** Execute formula calculations — all successful
- [ ] **Step 5:** Execute underwriting evaluations — all successful
- [ ] **Step 6:** Execute benefit calculations — all successful
- [ ] **Step 7:** Frontend/backend integrations work (all management pages functional)
- [ ] **Step 8:** Existing functionality operational (regression test)
- [ ] **Step 9:** Automated tests pass (all test suites)
- [ ] **Step 10:** No unintended DB changes (schema diff shows only additive)
- [ ] **Step 11:** Export script generates valid package
- [ ] **Step 12:** Import script passes dry-run validation
- [ ] **Step 13:** Import is idempotent (run twice, no duplicates)
- [ ] **Step 14:** Production safety checks implemented (no DROP/TRUNCATE)
- [ ] **Step 15:** Documentation complete (all 11 docs)

### Task 10.2: Final Deliverables Package

**Files:**
- Create: `docs/acceptance/deliverables_summary.md`

- [ ] **Step 1:** List all files created/modified
- [ ] **Step 2:** List database migrations (V102, V103, V104)
- [ ] **Step 3:** Count: UW scales, premium formulas, benefit formulas
- [ ] **Step 4:** Product association report
- [ ] **Step 5:** Automated testing report
- [ ] **Step 6:** Sample calculations (UW, premium, benefit)
- [ ] **Step 7:** Export script, import script
- [ ] **Step 8:** Deployment instructions
- [ ] **Step 9:** Confirmation: production environment NOT modified

---

## Execution Order & Dependencies

```
Phase 1 (Architecture Review) ──────────────────────────────────►
    │
    ├─► Phase 2 (UW Scales) ──────────────────────────────────►
    │       │
    │       ├─► Phase 3 (Premium Formulas) ──────────────────►
    │       │       │
    │       │       ├─► Phase 4 (Benefit Formulas) ──────────►
    │       │       │       │
    │       │       │       ├─► Phase 5 (Product Attachments) ◄──┘
    │       │       │       │
    │       │       │       └─► Phase 6 (Frontend/API) ◄───────┘
    │       │       │
    │       │       └─► Phase 7 (Testing) ◄────────────────────┘
    │       │
    │       └─► Phase 7 (Testing) ◄────────────────────────────┘
    │
    └─► Phase 8 (Export/Import) ◄──────────────────────────────┘
    │
    ├─► Phase 9 (Documentation) ◄──────────────────────────────┘
    │
    └─► Phase 10 (Acceptance) ◄────────────────────────────────┘
```

**Recommended Execution Approach:** Subagent-driven (each task independently verifiable, clear interfaces between phases). Native execution also viable since tasks are sequential with clear handoffs.

**Estimated Duration:** 9 weeks (1 task/week per phase, some parallelizable within phase)

**Risk Mitigation:** 
- Phase 1 gap analysis must complete before any code changes
- All migrations are additive only — tested on local copy first
- Export/import tested locally before any production consideration
- No production deployment without explicit human approval at each step