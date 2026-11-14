/**
 * One client-side view of the persisted formula contract.
 *
 * Both the system Formula Engine and product Premium/Benefit editor import
 * these definitions.  Keep the `value` codes stable: they are persisted in
 * uw_formula_step.parameter_type and are part of the audit history.
 */

export type FormulaParameter = {
  value: string
  label: string
  group: 'Configured inputs' | 'Application values' | 'Calculation values'
  help: string
  requires?: 'context_key' | 'scale_id' | 'reference_table_id' | 'user_label' | 'user_value'
}

export const FORMULA_TYPE_CODES = [
  'BASE_PREMIUM', 'SUBSTANDARD_LOADING', 'FLAT_EXTRA', 'GST', 'PREMIUM',
  'BENEFIT', 'FCL', 'SAR', 'MEDICAL', 'FINANCIAL', 'REINSURANCE', 'DECISION',
] as const

export const FORMULA_TYPE_OPTIONS = [
  { value: 'BASE_PREMIUM', label: 'Base Premium', color: 'cyan' },
  { value: 'SUBSTANDARD_LOADING', label: 'Substandard Loading', color: 'gold' },
  { value: 'FLAT_EXTRA', label: 'Flat Extra', color: 'orange' },
  { value: 'GST', label: 'GST Calculation', color: 'purple' },
  { value: 'PREMIUM', label: 'Premium', color: 'blue' },
  { value: 'BENEFIT', label: 'Benefit Amount', color: 'cyan' },
  { value: 'FCL', label: 'Free Cover Limit', color: 'green' },
  { value: 'SAR', label: 'Sum at Risk', color: 'geekblue' },
  { value: 'MEDICAL', label: 'Medical', color: 'red' },
  { value: 'FINANCIAL', label: 'Financial', color: 'magenta' },
  { value: 'REINSURANCE', label: 'Reinsurance', color: 'purple' },
  { value: 'DECISION', label: 'Decision', color: 'volcano' },
]

export const FORMULA_PARAMETERS: FormulaParameter[] = [
  {
    value: 'USER_VALUE', label: 'Fixed number', group: 'Configured inputs',
    help: 'A number stored in the formula, such as 2.5 or 1000', requires: 'user_value',
  },
  {
    value: 'USER_LABEL', label: 'Proposal input', group: 'Configured inputs',
    help: 'A numeric value entered separately for each proposal', requires: 'user_label',
  },
  {
    value: 'SUM_ASSURED', label: 'Sum assured', group: 'Application values',
    help: 'The applicant face amount / coverage amount',
  },
  {
    value: 'FACE_AMOUNT', label: 'Face amount', group: 'Application values',
    help: 'Alias for the applicant face amount / sum assured',
  },
  {
    value: 'RATE_SCALE', label: 'Rate scale value', group: 'Application values',
    help: 'Rate returned by the selected age/term scale', requires: 'scale_id',
  },
  {
    value: 'REFERENCE_TABLE', label: 'Reference table value', group: 'Application values',
    help: 'Output from a configured BAND or EXACT reference table', requires: 'reference_table_id',
  },
  {
    value: 'DEBIT_POINTS', label: 'Net debit points', group: 'Application values',
    help: 'The underwriting debit-point result',
  },
  {
    value: 'POLICY_TERM', label: 'Policy term', group: 'Application values',
    help: 'Coverage term in years',
  },
  {
    value: 'ANNUAL_INCOME', label: 'Annual income', group: 'Application values',
    help: 'Applicant annual income',
  },
  {
    value: 'ANNUAL_SALARY', label: 'Annual salary', group: 'Application values',
    help: 'Insured member annual salary; useful for group-life benefits',
  },
  {
    value: 'SCHEME_MEMBER_COUNT', label: 'Scheme member count', group: 'Application values',
    help: 'Number of members in the group scheme',
  },
  {
    value: 'EMPLOYER_CODE', label: 'Employer code', group: 'Application values',
    help: 'Text lookup key; use it with a REFERENCE_TABLE, not arithmetic',
  },
  {
    value: 'POLICY_RESERVE', label: 'Policy reserve', group: 'Application values',
    help: 'Policy reserve used by mortality-portion SAR calculations',
  },
  {
    value: 'FUND_VALUE', label: 'Fund value', group: 'Application values',
    help: 'Fund value used by net-amount-at-risk calculations',
  },
  {
    value: 'AGE', label: 'Age', group: 'Application values',
    help: 'Applicant age',
  },
  {
    value: 'CONTEXT_FIELD', label: 'Typed context field', group: 'Application values',
    help: 'A validated underwriting or financial field', requires: 'context_key',
  },
  {
    value: 'PREVIOUS_RESULT', label: 'Previous result', group: 'Calculation values',
    help: 'The result immediately before this step',
  },
]

export const CONTEXT_FIELDS = [
  { key: 'applicant.bmi', label: 'BMI', unit: 'kg/m²' },
  { key: 'financial.existing_coverage', label: 'Existing coverage', unit: 'currency' },
  { key: 'financial.total_coverage', label: 'Total coverage', unit: 'currency' },
  { key: 'financial.coverage_multiple', label: 'Coverage multiple', unit: '× income' },
  { key: 'applicant.systolic_bp', label: 'Systolic BP', unit: 'mmHg' },
  { key: 'applicant.diastolic_bp', label: 'Diastolic BP', unit: 'mmHg' },
  { key: 'applicant.a1c', label: 'HbA1c', unit: '%' },
]

export const LOOKUP_FIELDS = [
  'age', 'annual_income', 'annual_salary', 'scheme_member_count', 'employer_code',
  'policy_term', 'sum_assured', 'face_amount', 'policy_reserve', 'fund_value',
  'bmi', 'existing_coverage', 'total_coverage', 'coverage_multiple',
  'systolic_bp', 'diastolic_bp', 'a1c',
]

export const AUTO_PARAMETER_CODES = new Set(
  FORMULA_PARAMETERS
    .filter(parameter => !['USER_VALUE', 'USER_LABEL', 'RATE_SCALE', 'REFERENCE_TABLE', 'CONTEXT_FIELD'].includes(parameter.value))
    .map(parameter => parameter.value),
)

export const PARAMETER_CODES = FORMULA_PARAMETERS.map(parameter => parameter.value)
