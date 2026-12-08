// ─── Auth ────────────────────────────────────────────────────────
export interface LoginRequest {
  username: string;
  password: string;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  mfa_required?: boolean;
  mfa_enrollment_required?: boolean;
  mfa_session_token?: string;
  username?: string;
  role?: string;
  tenant_id?: string;
  tenant_name?: string;
}

export interface MFAVerifyRequest {
  totp_code: string;
  session_token?: string;
  username?: string;
}

export interface AuthUser {
  username: string;
  role: string;
  full_name?: string;
  token: string;
  tenant_id: string;
  tenant_name?: string;
}

// ─── Products ────────────────────────────────────────────────────
export interface Product {
  product_code: string;
  product_name?: string;
  name?: string;
  product_type?: string;
  category?: string;
  min_age?: number;
  max_age?: number;
  min_face?: number;
  max_face?: number;
  min_face_amount?: number;
  max_face_amount?: number;
  available_terms?: number[] | string | null;
  terms?: number[];
  benefit_term_yrs?: number;
  premium_term_yrs?: number;
  benefit_terms?: number[] | string | null;
  premium_terms?: number[] | string | null;
  uw_method?: string;
  exam_note?: string;
  notes?: string;
  is_gi?: boolean;
}

// ─── Underwriting Evaluate ───────────────────────────────────────
export interface BuildInfo {
  height_inches: number;
  weight_lbs: number;
}

export interface BloodPressure {
  systolic: number;
  diastolic: number;
  on_medication: boolean;
  medication_count: number;
}

export interface FinancialInfo {
  annual_income: number;
  existing_life_coverage: number;
}

export interface FamilyHistory {
  cardiovascular_before_60: boolean;
  stroke_before_65: boolean;
  cancer_history: boolean;
  diabetes_history: boolean;
}

export interface DrivingRecord {
  dui_dwi_count_5yr: number;
  major_violations_3yr: number;
  minor_violations_3yr: number;
  at_fault_accidents_3yr: number;
  license_suspended: boolean;
}

export interface LabValues {
  total_cholesterol?: number;
  hdl?: number;
  ldl?: number;
  egfr?: number;
}

export interface EvaluatePayload {
  applicant_ref: string;
  first_name?: string;
  middle_name?: string;
  last_name?: string;
  email?: string;
  mobile?: string;
  address_line1?: string;
  city?: string;
  pincode?: string;
  age: number;
  gender: 'MALE' | 'FEMALE';
  state: string;
  product_type: string;
  product_code: string;
  face_amount: number;
  coverage_term_yrs: number;
  benefit_term_yrs?: number;
  premium_term_yrs?: number;
  premium_mode?: string; // ANNUAL | HALF_YEARLY | QUARTERLY | MONTHLY
  policy_effective_date?: string;
  policy_expire_date?: string;
  tobacco_status: string;
  tobacco_quit_years?: number | null;
  heart_condition?: string;
  heart_event_years_ago?: number | null;
  diabetes_type?: string;
  diabetes_dx_age?: number | null;
  a1c?: number | null;
  hiv_positive?: boolean;
  cirrhosis?: boolean;
  stroke_history?: boolean;
  kidney_disease?: boolean;
  depression_history?: boolean;
  depression_hospitalized?: boolean;
  epilepsy?: boolean;
  copd?: boolean;
  icd10_codes?: string[];
  extra_debit_points?: number;
  occupation_class?: string;
  occupation_title?: string;
  alcohol_drinks_week?: number;
  hazardous_activity?: boolean;
  hazard_types?: string[];
  build?: BuildInfo;
  blood_pressure?: BloodPressure;
  lab_values?: LabValues;
  financial?: FinancialInfo;
  family_history?: FamilyHistory;
  driving_record?: DrivingRecord;
}

// ─── Decision Result ─────────────────────────────────────────────
export type OutcomeType = 'APPROVED' | 'DECLINED' | 'POSTPONED' | 'REFERRED' | string;

export interface RuleFired {
  rule_id?: string;
  rule_code?: string;
  rule_name?: string;
  name?: string;
  debit_points?: number;
  severity?: string;
  description?: string;
  category?: string;
}

export interface UWDecision {
  outcome: OutcomeType;
  risk_class?: string;
  net_debit_points?: number;
  total_debits?: number;
  approved_premium?: number;
  table_rating?: number;
  flat_extra_per_thou?: number;
  adverse_action_text?: string;
  rules_fired?: RuleFired[];
  pathway?: string;
  is_stp?: boolean;
  application_id?: string;
  case_id?: string;
  decision_id?: string;
  rules_version?: string;
  evaluated_at?: string;
  applicant_name?: string;
  case_number?: string;
  product_code?: string;
  face_amount?: number;
  submitted_face_amount?: number;
  benefit_amount?: number;
  benefit_detail?: { formula_name?: string; benefit_amount?: number; error?: string } | null;
  policy_effective_date?: string;
  policy_expire_date?: string;
  benefit_term_yrs?: number;
  premium_term_yrs?: number;
  error_codes?: string[];
  error?: string;
  detail?: string;
}

// ─── Queue / Cases ───────────────────────────────────────────────
export interface QueueCase {
  id: string;
  applicant_ref?: string;
  applicant_name?: string;
  product_code?: string;
  face_amount?: number;
  outcome?: string;
  risk_class?: string;
  net_debit_points?: number;
  status?: string;
  created_at?: string;
  assigned_to?: string;
  case_id?: string; // uw_case UUID for policy issuance
}

// ─── Claims Transparency ──────────────────────────────────────────
export interface UnderwritingSnapshot {
  id: string;
  tenant_id: string;
  policy_id: string;
  application_id: string;
  uw_case_id?: string;
  uw_decision_id?: string;
  product_code: string;
  product_version?: string;
  rule_bundle_id?: string;
  rule_bundle_version?: string;
  outcome: string;
  risk_class?: string;
  premium_loading_pct?: number;
  exclusions: any[];
  conditions: any[];
  input_hash: string;
  issue_date: string;
  created_at: string;
  created_by: string;
  is_immutable: boolean;
  corrected_at?: string;
  corrected_by?: string;
  correction_reason?: string;
}

export interface PolicyDeclaration {
  id: string;
  snapshot_id: string;
  question_id: string;
  question_text: string;
  question_version: string;
  question_category?: string;
  response_value: any;
  response_display?: string;
  captured_at: string;
  capture_channel?: string;
  confirmation_ref?: string;
  source_document_id?: string;
  source_page_ref?: string;
  source_excerpt?: string;
}

export interface RuleResult {
  id: string;
  snapshot_id: string;
  rule_id: string;
  rule_version: string;
  rule_bundle_id?: string;
  rule_category?: string;
  inputs_json: any;
  result_json: any;
  rationale?: string;
  evaluated_at: string;
  evaluated_by?: string;
  is_override: boolean;
  override_reason?: string;
  override_by?: string;
  override_at?: string;
}

export interface ClaimDocument {
  id: string;
  claim_id: string;
  policy_id: string;
  document_type: string;
  document_subtype?: string;
  original_filename?: string;
  mime_type?: string;
  file_size_bytes?: number;
  storage_bucket: string;
  storage_key: string;
  storage_region?: string;
  received_at: string;
  received_from?: string;
  uploaded_by: string;
  processing_status: string;
  processing_error?: string;
  processed_at?: string;
  sensitivity_level: string;
  allowed_roles: string[];
}

export interface ClaimEvidence {
  id: string;
  claim_id: string;
  document_id: string;
  fact_type: string;
  fact_subtype?: string;
  fact_value: any;
  fact_display?: string;
  page_number?: number;
  section_reference?: string;
  excerpt_text?: string;
  extraction_method: string;
  extraction_model?: string;
  confidence_score?: number;
  is_verified: boolean;
  verified_by?: string;
  verified_at?: string;
  document_date?: string;
  date_confidence?: string;
  sensitivity_level: string;
}

export interface EvidenceComparison {
  id: string;
  claim_id: string;
  snapshot_id: string;
  declaration_id: string;
  evidence_id: string;
  comparison_result: 'MATCH' | 'NEEDS_REVIEW' | 'CONFIRMED_DISCREPANCY' | 'NOT_MATERIAL';
  confidence_score?: number;
  timing_category?: 'BEFORE_APPLICATION' | 'AT_APPLICATION' | 'AFTER_ISSUE' | 'UNKNOWN_TIMING';
  timing_rationale?: string;
  evidence_reliability?: 'HIGH' | 'MEDIUM' | 'LOW' | 'UNVERIFIED';
  question_relevance?: boolean;
  underwriting_impact?: 'WOULD_CHANGE_TERMS' | 'NO_CHANGE' | 'UNKNOWN';
  impact_details?: any;
  reviewer_status?: 'PENDING' | 'CONFIRMED' | 'DISMISSED' | 'ESCALATED';
  reviewer_rationale?: string;
  reviewed_by?: string;
  reviewed_at?: string;
}

export interface ClaimReviewCase {
  id: string;
  claim_id: string;
  policy_id: string;
  case_number: string;
  title: string;
  description?: string;
  status: 'OPEN' | 'IN_REVIEW' | 'PENDING_APPROVAL' | 'APPROVED' | 'RETURNED' | 'CLOSED';
  priority: 'LOW' | 'NORMAL' | 'HIGH' | 'URGENT';
  assigned_to?: string;
  assigned_at?: string;
  specialist_reviewers: string[];
  materiality_factors: any;
  materiality_conclusion?: 'MATERIAL' | 'NOT_MATERIAL' | 'INCONCLUSIVE';
  materiality_rationale?: string;
  recommendation?: 'PAY' | 'INVESTIGATE_FURTHER' | 'APPLY_REMEDY' | 'DECLINE';
  recommendation_rationale?: string;
  recommended_by?: string;
  recommended_at?: string;
  approval_required: boolean;
  approval_threshold?: string;
  approved_by?: string;
  approved_at?: string;
  approval_rationale?: string;
  approval_decision?: 'APPROVED_RECOMMENDATION' | 'RETURNED' | 'INVESTIGATE_MORE';
  final_outcome?: 'PAID' | 'DENIED' | 'WITHDRAWN' | 'SETTLED';
  outcome_rationale?: string;
  outcome_by?: string;
  outcome_at?: string;
  contestability_months?: number;
  is_within_contestability?: boolean;
  created_at: string;
  updated_at: string;
  closed_at?: string;
}

export interface AuditEvent {
  id: number;
  claim_id: string;
  actor_id: string;
  actor_role?: string;
  actor_ip?: string;
  action: string;
  object_type: string;
  object_id: string;
  before_hash?: string;
  after_hash?: string;
  change_summary?: string;
  reason?: string;
  correlation_id?: string;
  occurred_at: string;
}

export interface FullTraceResponse {
  snapshot?: UnderwritingSnapshot;
  declarations: PolicyDeclaration[];
  rule_results: RuleResult[];
  documents: ClaimDocument[];
  evidence: ClaimEvidence[];
  comparisons: EvidenceComparison[];
  review_cases: ClaimReviewCase[];
}

export interface PolicyNumberLookupResponse {
  policy_id: string;
  policy_number: string;
  claim_id: string | null;
  documents: Array<{ claim_id: string; document_type: string; original_filename: string | null; received_at: string }>;
}
