#!/usr/bin/env python3
"""
seed_uw_scales_credit_life.py
Creates industry-standard credit life insurance underwriting scales.
Run after individual, rating system, and group scales are seeded.
"""

import os
import sys
import uuid
import psycopg2
import psycopg2.extras
from datetime import date

# Add project root to path
sys.path.insert(0, '/opt/riskuw')

# Database connection - use environment variable or default
DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://uw_user:GenStrongPassHere123!@localhost:5433/uw_platform")

# ─── Credit Life Scale Definitions ────────────────────────────────────────────

CREDIT_LIFE_SCALES = [
    # 1. Credit Life - Age Based Premium Rates
    {
        "name": "Credit Life Age-Based Premium Rate per 1000",
        "description": "Base premium rates per $1000 initial insured balance by age for credit life",
        "scale_type": "PREMIUM",
        "insurance_category": "CREDIT_LIFE",
        "applicable_product_types": ["CREDIT_LIFE", "CREDIT_DISABILITY", "CREDIT_INVOLUNTARY_UNEMPLOYMENT"],
        "rating_system": "STANDARD",
        "premium_output_type": "RATE_PER_THOUSAND",
        "tranches": [
            {"description": "Ages 18-24: $0.25 per $1000 per month", "age_from": 18, "age_to": 24, "value": 0.25, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Ages 25-29: $0.30 per $1000 per month", "age_from": 25, "age_to": 29, "value": 0.30, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Ages 30-34: $0.35 per $1000 per month", "age_from": 30, "age_to": 34, "value": 0.35, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Ages 35-39: $0.45 per $1000 per month", "age_from": 35, "age_to": 39, "value": 0.45, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Ages 40-44: $0.60 per $1000 per month", "age_from": 40, "age_to": 44, "value": 0.60, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Ages 45-49: $0.80 per $1000 per month", "age_from": 45, "age_to": 49, "value": 0.80, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Ages 50-54: $1.10 per $1000 per month", "age_from": 50, "age_to": 54, "value": 1.10, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Ages 55-59: $1.50 per $1000 per month", "age_from": 55, "age_to": 59, "value": 1.50, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Ages 60-64: $2.10 per $1000 per month", "age_from": 60, "age_to": 64, "value": 2.10, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Ages 65-69: $3.00 per $1000 per month", "age_from": 65, "age_to": 69, "value": 3.00, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Ages 70-74: $4.50 per $1000 per month", "age_from": 70, "age_to": 74, "value": 4.50, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Ages 75+: $6.50 per $1000 per month", "age_from": 75, "age_to": 85, "value": 6.50, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
        ]
    },
    # 2. Credit Disability - Age Based Premium Rates
    {
        "name": "Credit Disability Age-Based Premium Rate per 1000",
        "description": "Base premium rates per $1000 monthly benefit by age for credit disability",
        "scale_type": "PREMIUM",
        "insurance_category": "CREDIT_LIFE",
        "applicable_product_types": ["CREDIT_DISABILITY"],
        "rating_system": "STANDARD",
        "premium_output_type": "RATE_PER_THOUSAND",
        "tranches": [
            {"description": "Ages 18-24: $0.50 per $1000 monthly benefit", "age_from": 18, "age_to": 24, "value": 0.50, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Ages 25-29: $0.60 per $1000 monthly benefit", "age_from": 25, "age_to": 29, "value": 0.60, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Ages 30-34: $0.75 per $1000 monthly benefit", "age_from": 30, "age_to": 34, "value": 0.75, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Ages 35-39: $1.00 per $1000 monthly benefit", "age_from": 35, "age_to": 39, "value": 1.00, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Ages 40-44: $1.40 per $1000 monthly benefit", "age_from": 40, "age_to": 44, "value": 1.40, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Ages 45-49: $1.90 per $1000 monthly benefit", "age_from": 45, "age_to": 49, "value": 1.90, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Ages 50-54: $2.70 per $1000 monthly benefit", "age_from": 50, "age_to": 54, "value": 2.70, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Ages 55-59: $3.80 per $1000 monthly benefit", "age_from": 55, "age_to": 59, "value": 3.80, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Ages 60-64: $5.50 per $1000 monthly benefit", "age_from": 60, "age_to": 64, "value": 5.50, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Ages 65-69: $8.00 per $1000 monthly benefit", "age_from": 65, "age_to": 69, "value": 8.00, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
        ]
    },
    # 3. Credit Involuntary Unemployment - Premium Rates
    {
        "name": "Credit Involuntary Unemployment Premium Rate",
        "description": "Premium rates for credit involuntary unemployment coverage",
        "scale_type": "PREMIUM",
        "insurance_category": "CREDIT_LIFE",
        "applicable_product_types": ["CREDIT_INVOLUNTARY_UNEMPLOYMENT"],
        "rating_system": "STANDARD",
        "premium_output_type": "RATE_PER_THOUSAND",
        "tranches": [
            {"description": "All Ages: $1.50 per $1000 monthly benefit", "age_from": 18, "age_to": 65, "value": 1.50, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
        ]
    },
    # 4. Credit Life - Loan Amount Band Pricing
    {
        "name": "Credit Life Loan Amount Band Scale",
        "description": "Premium rate adjustments based on original loan amount",
        "scale_type": "PREMIUM",
        "insurance_category": "CREDIT_LIFE",
        "applicable_product_types": ["CREDIT_LIFE", "CREDIT_DISABILITY"],
        "rating_system": "STANDARD",
        "premium_output_type": "MULTIPLIER",
        "tranches": [
            {"description": "Loan Amount < $5,000", "age_from": 0, "age_to": 100, "value": 1.20, "rating_category": "LOAN_SMALL", "rating_factor": 1.20, "underwriting_outcome": "STANDARD"},
            {"description": "Loan Amount $5,000 - $15,000", "age_from": 0, "age_to": 100, "value": 1.10, "rating_category": "LOAN_MED_SMALL", "rating_factor": 1.10, "underwriting_outcome": "STANDARD"},
            {"description": "Loan Amount $15,000 - $50,000", "age_from": 0, "age_to": 100, "value": 1.00, "rating_category": "LOAN_MED", "rating_factor": 1.00, "underwriting_outcome": "STANDARD"},
            {"description": "Loan Amount $50,000 - $100,000", "age_from": 0, "age_to": 100, "value": 0.90, "rating_category": "LOAN_LARGE", "rating_factor": 0.90, "underwriting_outcome": "PREFERRED"},
            {"description": "Loan Amount > $100,000", "age_from": 0, "age_to": 100, "value": 0.80, "rating_category": "LOAN_VLARGE", "rating_factor": 0.80, "underwriting_outcome": "PREFERRED"},
        ]
    },
    # 5. Credit Life - Loan Term Band
    {
        "name": "Credit Life Loan Term Scale",
        "description": "Premium rate adjustments based on loan term duration",
        "scale_type": "PREMIUM",
        "insurance_category": "CREDIT_LIFE",
        "applicable_product_types": ["CREDIT_LIFE", "CREDIT_DISABILITY", "CREDIT_INVOLUNTARY_UNEMPLOYMENT"],
        "rating_system": "STANDARD",
        "premium_output_type": "MULTIPLIER",
        "tranches": [
            {"description": "Term 12 months or less", "age_from": 0, "age_to": 100, "value": 0.85, "rating_category": "TERM_SHORT", "rating_factor": 0.85, "underwriting_outcome": "PREFERRED"},
            {"description": "Term 13-36 months", "age_from": 0, "age_to": 100, "value": 1.00, "rating_category": "TERM_MED", "rating_factor": 1.00, "underwriting_outcome": "STANDARD"},
            {"description": "Term 37-60 months", "age_from": 0, "age_to": 100, "value": 1.10, "rating_category": "TERM_LONG", "rating_factor": 1.10, "underwriting_outcome": "TABLE_1"},
            {"description": "Term 61-84 months", "age_from": 0, "age_to": 100, "value": 1.25, "rating_category": "TERM_VLONG", "rating_factor": 1.25, "underwriting_outcome": "TABLE_2"},
            {"description": "Term > 84 months", "age_from": 0, "age_to": 100, "value": 1.40, "rating_category": "TERM_EXTENDED", "rating_factor": 1.40, "underwriting_outcome": "TABLE_3"},
        ]
    },
    # 6. Credit Life - Loan Type Risk
    {
        "name": "Credit Life Loan Type Risk Scale",
        "description": "Risk adjustment based on type of loan/credit product",
        "scale_type": "UW",
        "insurance_category": "CREDIT_LIFE",
        "applicable_product_types": ["CREDIT_LIFE", "CREDIT_DISABILITY", "CREDIT_INVOLUNTARY_UNEMPLOYMENT"],
        "rating_system": "SUBSTANDARD",
        "tranches": [
            {"description": "Auto Loan (Secured, depreciating asset)", "age_from": 0, "age_to": 100, "value": 0, "rating_category": "LOAN_AUTO", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Personal Loan (Unsecured)", "age_from": 0, "age_to": 100, "value": 15, "rating_category": "LOAN_PERSONAL", "rating_factor": 1.15, "underwriting_outcome": "TABLE_1"},
            {"description": "Credit Card / Revolving Credit", "age_from": 0, "age_to": 100, "value": 25, "rating_category": "LOAN_CC", "rating_factor": 1.25, "underwriting_outcome": "TABLE_2"},
            {"description": "Mortgage / Home Equity (Secured, appreciating)", "age_from": 0, "age_to": 100, "value": -10, "rating_category": "LOAN_MORTGAGE", "rating_factor": 0.90, "underwriting_outcome": "PREFERRED"},
            {"description": "Student Loan", "age_from": 0, "age_to": 100, "value": 5, "rating_category": "LOAN_STUDENT", "rating_factor": 1.05, "underwriting_outcome": "STANDARD"},
            {"description": "Business / Commercial Loan", "age_from": 0, "age_to": 100, "value": 30, "rating_category": "LOAN_BUSINESS", "rating_factor": 1.30, "underwriting_outcome": "TABLE_3", "referral_condition": {"condition": "manual_review", "reason": "commercial_credit"}},
        ]
    },
    # 7. Credit Life - Borrower Health Simplified UW
    {
        "name": "Credit Life Simplified Health Assessment",
        "description": "Simplified health questions for credit life eligibility",
        "scale_type": "UW",
        "insurance_category": "CREDIT_LIFE",
        "applicable_product_types": ["CREDIT_LIFE", "CREDIT_DISABILITY"],
        "rating_system": "STANDARD",
        "tranches": [
            {"description": "All Health Questions Answered 'No' - Eligible", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "HEALTH_CLEAR", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "One 'Yes' Answer - Review Required", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "HEALTH_REVIEW_1", "rating_factor": 1.0, "underwriting_outcome": "REFERRAL_MEDICAL", "referral_condition": {"condition": "medical_review_required", "reason": "health_question_yes"}},
            {"description": "Multiple 'Yes' Answers - Decline", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "HEALTH_DECLINE", "rating_factor": 0, "underwriting_outcome": "DECLINE", "referral_condition": {"condition": "decline", "reason": "multiple_health_issues"}},
            {"description": "Age > 70 - Not Eligible", "age_from": 71, "age_to": 100, "value": 0, "rating_category": "AGE_INELIGIBLE", "rating_factor": 0, "underwriting_outcome": "DECLINE", "referral_condition": {"condition": "decline", "reason": "age_over_limit"}},
        ]
    },
    # 8. Credit Life - Pre-existing Condition Exclusion
    {
        "name": "Credit Life Pre-existing Condition Scale",
        "description": "Pre-existing condition exclusion periods for credit disability",
        "scale_type": "UW",
        "insurance_category": "CREDIT_LIFE",
        "applicable_product_types": ["CREDIT_DISABILITY"],
        "rating_system": "POSTPONE",
        "tranches": [
            {"description": "No Pre-existing Conditions", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "NO_PREEX", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Pre-existing Condition - 12 Month Exclusion", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "PREEX_12M", "rating_factor": 1.0, "underwriting_outcome": "POSTPONE", "referral_condition": {"condition": "exclusion", "reason": "preex_12_month", "exclusion_months": 12}},
            {"description": "Pre-existing Condition - 24 Month Exclusion", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "PREEX_24M", "rating_factor": 1.0, "underwriting_outcome": "POSTPONE", "referral_condition": {"condition": "exclusion", "reason": "preex_24_month", "exclusion_months": 24}},
            {"description": "Pre-existing Condition - Permanent Exclusion", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "PREEX_PERM", "rating_factor": 1.0, "underwriting_outcome": "POSTPONE", "referral_condition": {"condition": "exclusion", "reason": "preex_permanent", "exclusion_months": 999}},
        ]
    },
    # 9. Credit Life - Maximum Coverage Limits
    {
        "name": "Credit Life Maximum Coverage Limits",
        "description": "Maximum insurable loan amounts by age and product",
        "scale_type": "UW",
        "insurance_category": "CREDIT_LIFE",
        "applicable_product_types": ["CREDIT_LIFE", "CREDIT_DISABILITY", "CREDIT_INVOLUNTARY_UNEMPLOYMENT"],
        "rating_system": "STANDARD",
        "tranches": [
            {"description": "Credit Life Max: $250,000 (Age < 65)", "age_from": 18, "age_to": 64, "value": 250000, "rating_category": "MAX_CL_U65", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Credit Life Max: $100,000 (Age 65-70)", "age_from": 65, "age_to": 70, "value": 100000, "rating_category": "MAX_CL_65_70", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Credit Life Max: $50,000 (Age > 70)", "age_from": 71, "age_to": 85, "value": 50000, "rating_category": "MAX_CL_O70", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Credit Disability Max Monthly Benefit: $5,000", "age_from": 18, "age_to": 65, "value": 5000, "rating_category": "MAX_CD_BENEFIT", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Credit Unemployment Max Monthly Benefit: $3,000", "age_from": 18, "age_to": 65, "value": 3000, "rating_category": "MAX_CUI_BENEFIT", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
        ]
    },
    # 10. Credit Life - Waiting Period (Elimination Period)
    {
        "name": "Credit Disability Waiting Period Scale",
        "description": "Elimination period options and premium impact for credit disability",
        "scale_type": "PREMIUM",
        "insurance_category": "CREDIT_LIFE",
        "applicable_product_types": ["CREDIT_DISABILITY"],
        "rating_system": "STANDARD",
        "premium_output_type": "MULTIPLIER",
        "tranches": [
            {"description": "7-Day Elimination Period", "age_from": 0, "age_to": 100, "value": 1.40, "rating_category": "EP_7DAY", "rating_factor": 1.40, "underwriting_outcome": "STANDARD"},
            {"description": "14-Day Elimination Period", "age_from": 0, "age_to": 100, "value": 1.20, "rating_category": "EP_14DAY", "rating_factor": 1.20, "underwriting_outcome": "STANDARD"},
            {"description": "30-Day Elimination Period (Standard)", "age_from": 0, "age_to": 100, "value": 1.00, "rating_category": "EP_30DAY", "rating_factor": 1.00, "underwriting_outcome": "STANDARD"},
            {"description": "60-Day Elimination Period", "age_from": 0, "age_to": 100, "value": 0.80, "rating_category": "EP_60DAY", "rating_factor": 0.80, "underwriting_outcome": "PREFERRED"},
            {"description": "90-Day Elimination Period", "age_from": 0, "age_to": 100, "value": 0.65, "rating_category": "EP_90DAY", "rating_factor": 0.65, "underwriting_outcome": "PREFERRED"},
        ]
    },
    # 11. Credit Life - Benefit Duration
    {
        "name": "Credit Disability Benefit Duration Scale",
        "description": "Maximum benefit duration options and premium impact",
        "scale_type": "PREMIUM",
        "insurance_category": "CREDIT_LIFE",
        "applicable_product_types": ["CREDIT_DISABILITY"],
        "rating_system": "STANDARD",
        "premium_output_type": "MULTIPLIER",
        "tranches": [
            {"description": "12 Month Maximum Benefit Duration", "age_from": 0, "age_to": 100, "value": 0.70, "rating_category": "BD_12M", "rating_factor": 0.70, "underwriting_outcome": "PREFERRED"},
            {"description": "24 Month Maximum Benefit Duration", "age_from": 0, "age_to": 100, "value": 0.85, "rating_category": "BD_24M", "rating_factor": 0.85, "underwriting_outcome": "PREFERRED"},
            {"description": "36 Month Maximum Benefit Duration (Standard)", "age_from": 0, "age_to": 100, "value": 1.00, "rating_category": "BD_36M", "rating_factor": 1.00, "underwriting_outcome": "STANDARD"},
            {"description": "60 Month Maximum Benefit Duration", "age_from": 0, "age_to": 100, "value": 1.30, "rating_category": "BD_60M", "rating_factor": 1.30, "underwriting_outcome": "TABLE_2"},
            {"description": "To Age 65 / Loan Payoff (Lifetime)", "age_from": 0, "age_to": 100, "value": 1.60, "rating_category": "BD_LIFETIME", "rating_factor": 1.60, "underwriting_outcome": "TABLE_4"},
        ]
    },
    # 12. Credit Life - Single vs Joint Coverage
    {
        "name": "Credit Life Coverage Type Scale",
        "description": "Premium adjustments for single vs joint borrower coverage",
        "scale_type": "PREMIUM",
        "insurance_category": "CREDIT_LIFE",
        "applicable_product_types": ["CREDIT_LIFE", "CREDIT_DISABILITY"],
        "rating_system": "STANDARD",
        "premium_output_type": "MULTIPLIER",
        "tranches": [
            {"description": "Single Borrower Coverage", "age_from": 0, "age_to": 100, "value": 1.00, "rating_category": "COV_SINGLE", "rating_factor": 1.00, "underwriting_outcome": "STANDARD"},
            {"description": "Joint Coverage (Primary + Co-borrower)", "age_from": 0, "age_to": 100, "value": 1.50, "rating_category": "COV_JOINT", "rating_factor": 1.50, "underwriting_outcome": "STANDARD"},
            {"description": "Joint Coverage - First Death Only", "age_from": 0, "age_to": 100, "value": 1.25, "rating_category": "COV_JOINT_FD", "rating_factor": 1.25, "underwriting_outcome": "STANDARD"},
        ]
    },
    # 13. Credit Life - Refund/Non-refund Premium
    {
        "name": "Credit Life Premium Refund Type Scale",
        "description": "Premium type: level non-refundable vs decreasing refundable",
        "scale_type": "PREMIUM",
        "insurance_category": "CREDIT_LIFE",
        "applicable_product_types": ["CREDIT_LIFE", "CREDIT_DISABILITY"],
        "rating_system": "STANDARD",
        "premium_output_type": "MULTIPLIER",
        "tranches": [
            {"description": "Single Premium - Non-refundable (Level)", "age_from": 0, "age_to": 100, "value": 1.00, "rating_category": "SP_NONREFUND", "rating_factor": 1.00, "underwriting_outcome": "STANDARD"},
            {"description": "Single Premium - Refundable (Rule of 78)", "age_from": 0, "age_to": 100, "value": 1.15, "rating_category": "SP_REFUND_78", "rating_factor": 1.15, "underwriting_outcome": "STANDARD"},
            {"description": "Single Premium - Refundable (Pro-rata)", "age_from": 0, "age_to": 100, "value": 1.25, "rating_category": "SP_REFUND_PRORATA", "rating_factor": 1.25, "underwriting_outcome": "TABLE_1"},
            {"description": "Monthly Premium - Non-refundable", "age_from": 0, "age_to": 100, "value": 1.05, "rating_category": "MP_NONREFUND", "rating_factor": 1.05, "underwriting_outcome": "STANDARD"},
        ]
    },
    # 14. Credit Life - Regulatory Maximum Rate Compliance
    {
        "name": "Credit Life Regulatory Rate Cap Scale",
        "description": "State regulatory maximum premium rate caps for credit insurance",
        "scale_type": "PREMIUM",
        "insurance_category": "CREDIT_LIFE",
        "applicable_product_types": ["CREDIT_LIFE", "CREDIT_DISABILITY", "CREDIT_INVOLUNTARY_UNEMPLOYMENT"],
        "rating_system": "STANDARD",
        "premium_output_type": "RATE_PER_THOUSAND",
        "tranches": [
            {"description": "Credit Life Max Rate: $0.50/$1000/mo (Typical State Cap)", "age_from": 18, "age_to": 65, "value": 0.50, "rating_category": "REG_CAP_CL", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Credit Disability Max Rate: $1.50/$1000/mo (Typical State Cap)", "age_from": 18, "age_to": 65, "value": 1.50, "rating_category": "REG_CAP_CD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Credit Unemployment Max Rate: $2.00/$1000/mo (Typical State Cap)", "age_from": 18, "age_to": 65, "value": 2.00, "rating_category": "REG_CAP_CUI", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
        ]
    },
]

# ─── Database Operations ───────────────────────────────────────────────────────

def get_db_connection():
    return psycopg2.connect(DATABASE_URL, cursor_factory=psycopg2.extras.RealDictCursor)

def insert_scale(conn, scale_data, tenant_id, created_by):
    """Insert a scale with its tranches, parameters, and details."""
    cur = conn.cursor()

    # Insert scale
    scale_id = str(uuid.uuid4())
    cur.execute("""
        INSERT INTO uw_rate_scale
        (id, tenant_id, name, description, scale_type, insurance_category,
         applicable_product_types, rating_system, premium_output_type, version, is_active,
         created_by, updated_by, created_at, updated_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW(), NOW())
        RETURNING id
    """, (
        scale_id, tenant_id, scale_data["name"], scale_data["description"],
        scale_data["scale_type"], scale_data["insurance_category"],
        psycopg2.extras.Json(scale_data["applicable_product_types"]),
        scale_data["rating_system"],
        scale_data.get("premium_output_type", "MULTIPLIER"),
        1, True, created_by, created_by
    ))

    # Insert tranches
    for i, tranche in enumerate(scale_data["tranches"]):
        tranche_id = str(uuid.uuid4())
        cur.execute("""
            INSERT INTO uw_scale_tranche
            (id, scale_id, description, effective_date, expiry_date,
             parameter_logic, sort_order, rating_category, rating_factor,
             underwriting_outcome, referral_condition, created_at, updated_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW(), NOW())
            RETURNING id
        """, (
            tranche_id, scale_id, tranche["description"],
            date(2026, 1, 1), None, 'AND', i,
            tranche["rating_category"], tranche["rating_factor"],
            tranche["underwriting_outcome"],
            psycopg2.extras.Json(tranche.get("referral_condition")) if tranche.get("referral_condition") else psycopg2.extras.Json({})
        ))

        # Insert tranche detail
        detail_id = str(uuid.uuid4())
        cur.execute("""
            INSERT INTO uw_tranche_detail
            (id, tranche_id, age_from, age_to, value, sort_order, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, NOW())
        """, (
            detail_id, tranche_id, tranche["age_from"], tranche["age_to"],
            tranche["value"], i
        ))

        # Insert parameter
        param_id = str(uuid.uuid4())
        param_name = "rating_factor" if scale_data.get("premium_output_type") == "MULTIPLIER" else "rate_per_thousand"
        cur.execute("""
            INSERT INTO uw_tranche_parameter
            (id, tranche_id, parameter_name, parameter_type, min_value, max_value, sort_order, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, NOW())
        """, (
            param_id, tranche_id, param_name, 'DISCRETE',
            tranche["value"], tranche["value"], i
        ))

    conn.commit()
    cur.close()
    return scale_id

def main():
    tenant_id = "00000000-0000-0000-0000-000000000001"
    created_by = "enhancement_seed"

    conn = get_db_connection()
    try:
        print(f"Seeding {len(CREDIT_LIFE_SCALES)} credit life insurance scales...")

        for scale in CREDIT_LIFE_SCALES:
            scale_id = insert_scale(conn, scale, tenant_id, created_by)
            print(f"  ✓ Created: {scale['name']} ({scale_id})")

        print(f"\n✅ Successfully seeded {len(CREDIT_LIFE_SCALES)} credit life scales!")

        # Verify
        cur = conn.cursor()
        cur.execute("""
            SELECT name, scale_type, insurance_category, rating_system, premium_output_type, version
            FROM uw_rate_scale
            WHERE tenant_id = %s AND created_by_override = %s AND insurance_category = 'CREDIT_LIFE'
            ORDER BY name
        """, (tenant_id, created_by))

        rows = cur.fetchall()
        print(f"\nVerification - {len(rows)} credit life scales in database:")
        for r in rows:
            print(f"  - {r['name']}: type={r['scale_type']}, rating={r['rating_system']}, output={r['premium_output_type']}, v={r['version']}")

        # Check tranche counts
        cur.execute("""
            SELECT s.name, COUNT(t.id) as tranche_count
            FROM uw_rate_scale s
            LEFT JOIN uw_scale_tranche t ON t.scale_id = s.id
            WHERE s.tenant_id = %s AND s.created_by_override = %s AND s.insurance_category = 'CREDIT_LIFE'
            GROUP BY s.id, s.name
            ORDER BY s.name
        """, (tenant_id, created_by))

        tranche_rows = cur.fetchall()
        print(f"\nTranche counts:")
        for r in tranche_rows:
            print(f"  - {r['name']}: {r['tranche_count']} tranches")

        cur.close()

    except Exception as e:
        conn.rollback()
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        conn.close()

if __name__ == "__main__":
    main()