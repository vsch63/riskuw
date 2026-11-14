import dayjs from 'dayjs'
import type { EvaluatePayload } from '../types'

type ApplicantPayload = Omit<EvaluatePayload,
  'product_type' | 'product_code' | 'face_amount' | 'coverage_term_yrs'> & {
  annual_income: number
  existing_coverage: number
}

interface ApplicantOptions {
  icd10Codes?: { code: string }[]
  icd10Debits?: number
  userLabels?: { label_key: string }[]
}

/** Shared intake contract for single evaluations and every benefit in a proposal.
 * Read the form store, not watched values (which can lag or be unmounted).
 * Optional medical sections retain their explicit opt-out behavior.
 */
export function serializeApplicant(
  v: Record<string, any>,
  { icd10Codes = [], icd10Debits = 0, userLabels = [] }: ApplicantOptions = {},
): ApplicantPayload {
  const payload: ApplicantPayload = {
    applicant_ref: v.applicant_ref ?? 'APP-001',
    premium_mode: v.premium_mode ?? 'ANNUAL',
    first_name: v.first_name ?? '',
    middle_name: v.middle_name ?? '',
    last_name: v.last_name ?? '',
    email: v.email ?? '',
    mobile: v.mobile ?? '',
    address_line1: v.address_line1 ?? '',
    city: v.city ?? '',
    pincode: v.pincode ?? '',
    age: v.age,
    gender: v.gender,
    state: v.state ?? 'MH',
    policy_effective_date: v.policy_eff ? dayjs(v.policy_eff).format('YYYY-MM-DD') : undefined,
    policy_expire_date: v.policy_exp ? dayjs(v.policy_exp).format('YYYY-MM-DD') : undefined,
    tobacco_status: v.tobacco_status ?? 'NEVER',
    tobacco_quit_years: v.tobacco_status === 'NON_SMOKER' ? v.tobacco_quit ?? null : null,
    heart_condition: v.heart_condition ?? 'NONE',
    heart_event_years_ago: (v.heart_condition ?? 'NONE') !== 'NONE' ? v.heart_yrs ?? null : null,
    diabetes_type: v.diabetes_type ?? 'NONE',
    diabetes_dx_age: (v.diabetes_type ?? 'NONE') !== 'NONE' ? v.diabetes_dx_age ?? null : null,
    a1c: (v.diabetes_type ?? 'NONE') !== 'NONE' ? v.a1c ?? null : null,
    icd10_codes: icd10Codes.map(c => c.code),
    extra_debit_points: icd10Debits,
    hiv_positive: v.hiv_positive ?? false,
    cirrhosis: v.cirrhosis ?? false,
    stroke_history: v.stroke_history ?? false,
    kidney_disease: v.kidney_disease ?? false,
    depression_history: v.depression_history ?? false,
    depression_hospitalized: v.dep_hosp ?? false,
    epilepsy: v.epilepsy ?? false,
    copd: v.copd ?? false,
    occupation_class: String(v.occ_class ?? '1'),
    occupation_title: v.occ_title ?? '',
    alcohol_drinks_week: v.alcohol_drinks_week ?? 0,
    hazardous_activity: v.hazardous_activity ?? false,
    hazard_types: v.hazard_types ?? [],
    // The proposal/SAR flow consumes the flat financial fields; the rules
    // engine also consumes the nested EvaluateRequest representation.
    annual_income: v.annual_income ?? 100_000,
    existing_coverage: v.existing_coverage ?? 0,
    financial: {
      annual_income: v.annual_income ?? 100_000,
      existing_life_coverage: v.existing_coverage ?? 0,
    },
    family_history: {
      cardiovascular_before_60: v.fh_cardio ?? false,
      stroke_before_65: v.fh_stroke ?? false,
      cancer_history: false,
      diabetes_history: false,
    },
    driving_record: {
      dui_dwi_count_5yr: v.dui_count ?? 0,
      major_violations_3yr: v.major_vio ?? 0,
      minor_violations_3yr: 0,
      at_fault_accidents_3yr: 0,
      license_suspended: false,
    },
  }

  if ((v.use_build ?? true) && v.height_inches != null && v.weight_lbs != null) {
    payload.build = { height_inches: v.height_inches, weight_lbs: v.weight_lbs }
  }
  if ((v.use_bp ?? true) && v.systolic != null) {
    payload.blood_pressure = {
      systolic: v.systolic,
      diastolic: v.diastolic ?? 80,
      on_medication: v.bp_on_med ?? false,
      medication_count: v.bp_med_cnt ?? 0,
    }
  }
  if (v.use_labs) {
    payload.lab_values = {
      total_cholesterol: v.total_chol,
      hdl: v.hdl, ldl: v.ldl, egfr: v.egfr,
    }
  }
  for (const { label_key } of userLabels) {
    const value = v[`ul_${label_key}`]
    if (value !== undefined && value !== null && value !== '') {
      ;(payload as Record<string, unknown>)[label_key] = value
    }
  }
  return payload
}
