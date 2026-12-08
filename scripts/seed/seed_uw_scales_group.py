#!/usr/bin/env python3
"""
seed_uw_scales_group.py
Creates industry-standard group insurance underwriting scales.
Run after individual and rating system scales are seeded.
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

# ─── Group Insurance Scale Definitions ────────────────────────────────────────

GROUP_SCALES = [
    # 1. Group Size / Lives Covered
    {
        "name": "Group Size Experience Rating Scale",
        "description": "Experience rating credibility based on group size (number of lives)",
        "scale_type": "UW",
        "insurance_category": "GROUP",
        "applicable_product_types": ["GROUP_TERM", "GROUP_HEALTH", "GROUP_LIFE", "GROUP_DISABILITY"],
        "rating_system": "STANDARD",
        "tranches": [
            {"description": "Very Small Group (2-9 lives) - No credibility", "age_from": 0, "age_to": 100, "value": 0, "rating_category": "NO_CREDIBILITY", "rating_factor": 1.0, "underwriting_outcome": "STANDARD", "referral_condition": {"condition": "manual_review", "reason": "insufficient_credibility"}},
            {"description": "Small Group (10-49 lives) - Low credibility (10%)", "age_from": 0, "age_to": 100, "value": 10, "rating_category": "LOW_CREDIBILITY", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Medium Group (50-249 lives) - Partial credibility (50%)", "age_from": 0, "age_to": 100, "value": 50, "rating_category": "PARTIAL_CREDIBILITY", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Large Group (250-999 lives) - High credibility (80%)", "age_from": 0, "age_to": 100, "value": 80, "rating_category": "HIGH_CREDIBILITY", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Very Large Group (1000+ lives) - Full credibility (100%)", "age_from": 0, "age_to": 100, "value": 100, "rating_category": "FULL_CREDIBILITY", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
        ]
    },
    # 2. Group Demographics - Age Distribution
    {
        "name": "Group Age Distribution Scale",
        "description": "Risk adjustment based on average age and age distribution of group",
        "scale_type": "UW",
        "insurance_category": "GROUP",
        "applicable_product_types": ["GROUP_TERM", "GROUP_LIFE", "GROUP_HEALTH", "GROUP_DISABILITY"],
        "rating_system": "SUBSTANDARD",
        "tranches": [
            {"description": "Young Group (Avg Age < 30)", "age_from": 0, "age_to": 100, "value": -10, "rating_category": "YOUNG_GROUP", "rating_factor": 0.90, "underwriting_outcome": "PREFERRED"},
            {"description": "Standard Group (Avg Age 30-39)", "age_from": 0, "age_to": 100, "value": 0, "rating_category": "STD_AGE_GROUP", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Mature Group (Avg Age 40-49)", "age_from": 0, "age_to": 100, "value": 15, "rating_category": "MATURE_GROUP", "rating_factor": 1.15, "underwriting_outcome": "TABLE_1"},
            {"description": "Older Group (Avg Age 50-59)", "age_from": 0, "age_to": 100, "value": 35, "rating_category": "OLDER_GROUP", "rating_factor": 1.35, "underwriting_outcome": "TABLE_3"},
            {"description": "Aged Group (Avg Age 60+)", "age_from": 0, "age_to": 100, "value": 60, "rating_category": "AGED_GROUP", "rating_factor": 1.60, "underwriting_outcome": "TABLE_5"},
        ]
    },
    # 3. Group Demographics - Gender Distribution
    {
        "name": "Group Gender Distribution Scale",
        "description": "Risk adjustment based on male/female ratio in group",
        "scale_type": "UW",
        "insurance_category": "GROUP",
        "applicable_product_types": ["GROUP_TERM", "GROUP_LIFE", "GROUP_HEALTH", "GROUP_DISABILITY"],
        "rating_system": "SUBSTANDARD",
        "tranches": [
            {"description": "Predominantly Female (>70% female)", "age_from": 0, "age_to": 100, "value": -5, "rating_category": "PREDOM_FEMALE", "rating_factor": 0.95, "underwriting_outcome": "PREFERRED"},
            {"description": "Balanced (30-70% female)", "age_from": 0, "age_to": 100, "value": 0, "rating_category": "BALANCED_GENDER", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Predominantly Male (>70% male)", "age_from": 0, "age_to": 100, "value": 10, "rating_category": "PREDOM_MALE", "rating_factor": 1.10, "underwriting_outcome": "TABLE_1"},
        ]
    },
    # 4. Industry / SIC Code Risk Classification
    {
        "name": "Industry Risk Classification Scale",
        "description": "Industry-based risk loading using SIC/NAICS codes",
        "scale_type": "UW",
        "insurance_category": "GROUP",
        "applicable_product_types": ["GROUP_TERM", "GROUP_LIFE", "GROUP_HEALTH", "GROUP_DISABILITY", "WORKERS_COMP"],
        "rating_system": "SUBSTANDARD",
        "tranches": [
            {"description": "Class 1 - Low Risk (Office, Professional, Tech, Finance)", "age_from": 0, "age_to": 100, "value": 0, "rating_category": "IND_CLASS_1", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Class 2 - Moderate Risk (Retail, Education, Healthcare Admin)", "age_from": 0, "age_to": 100, "value": 10, "rating_category": "IND_CLASS_2", "rating_factor": 1.10, "underwriting_outcome": "TABLE_1"},
            {"description": "Class 3 - Elevated Risk (Manufacturing, Construction Light, Agriculture)", "age_from": 0, "age_to": 100, "value": 25, "rating_category": "IND_CLASS_3", "rating_factor": 1.25, "underwriting_outcome": "TABLE_2"},
            {"description": "Class 4 - High Risk (Heavy Construction, Mining, Oil/Gas, Trucking)", "age_from": 0, "age_to": 100, "value": 50, "rating_category": "IND_CLASS_4", "rating_factor": 1.50, "underwriting_outcome": "TABLE_4"},
            {"description": "Class 5 - Very High Risk (Logging, Roofing, Demolition, Aviation)", "age_from": 0, "age_to": 100, "value": 100, "rating_category": "IND_CLASS_5", "rating_factor": 2.0, "underwriting_outcome": "TABLE_8", "referral_condition": {"condition": "manual_review", "reason": "high_hazard_industry"}},
        ]
    },
    # 5. Group Health - Medical Claims Experience
    {
        "name": "Group Medical Claims Experience Scale",
        "description": "Experience rating based on prior medical claims loss ratio",
        "scale_type": "UW",
        "insurance_category": "GROUP",
        "applicable_product_types": ["GROUP_HEALTH", "GROUP_DISABILITY"],
        "rating_system": "SUBSTANDARD",
        "tranches": [
            {"description": "Favorable Experience (Loss Ratio < 60%)", "age_from": 0, "age_to": 100, "value": -15, "rating_category": "FAV_EXP", "rating_factor": 0.85, "underwriting_outcome": "PREFERRED"},
            {"description": "Standard Experience (Loss Ratio 60-80%)", "age_from": 0, "age_to": 100, "value": 0, "rating_category": "STD_EXP", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Adverse Experience (Loss Ratio 80-100%)", "age_from": 0, "age_to": 100, "value": 25, "rating_category": "ADV_EXP_1", "rating_factor": 1.25, "underwriting_outcome": "TABLE_2"},
            {"description": "Poor Experience (Loss Ratio 100-120%)", "age_from": 0, "age_to": 100, "value": 50, "rating_category": "POOR_EXP", "rating_factor": 1.50, "underwriting_outcome": "TABLE_4"},
            {"description": "Very Poor Experience (Loss Ratio > 120%)", "age_from": 0, "age_to": 100, "value": 100, "rating_category": "VPOOR_EXP", "rating_factor": 2.0, "underwriting_outcome": "TABLE_8", "referral_condition": {"condition": "manual_review", "reason": "extreme_loss_ratio"}},
        ]
    },
    # 6. Group Life - Mortality Experience
    {
        "name": "Group Life Mortality Experience Scale",
        "description": "Experience rating based on prior life claims mortality ratio",
        "scale_type": "UW",
        "insurance_category": "GROUP",
        "applicable_product_types": ["GROUP_TERM", "GROUP_LIFE"],
        "rating_system": "SUBSTANDARD",
        "tranches": [
            {"description": "Favorable Mortality (A/E < 0.70)", "age_from": 0, "age_to": 100, "value": -15, "rating_category": "FAV_MORT", "rating_factor": 0.85, "underwriting_outcome": "PREFERRED"},
            {"description": "Standard Mortality (A/E 0.70-1.00)", "age_from": 0, "age_to": 100, "value": 0, "rating_category": "STD_MORT", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Adverse Mortality (A/E 1.00-1.30)", "age_from": 0, "age_to": 100, "value": 25, "rating_category": "ADV_MORT_1", "rating_factor": 1.25, "underwriting_outcome": "TABLE_2"},
            {"description": "Poor Mortality (A/E 1.30-1.50)", "age_from": 0, "age_to": 100, "value": 50, "rating_category": "POOR_MORT", "rating_factor": 1.50, "underwriting_outcome": "TABLE_4"},
            {"description": "Very Poor Mortality (A/E > 1.50)", "age_from": 0, "age_to": 100, "value": 100, "rating_category": "VPOOR_MORT", "rating_factor": 2.0, "underwriting_outcome": "TABLE_8", "referral_condition": {"condition": "manual_review", "reason": "extreme_mortality"}},
        ]
    },
    # 7. Group Disability - Incidence Experience
    {
        "name": "Group Disability Incidence Experience Scale",
        "description": "Experience rating based on prior disability incidence rates",
        "scale_type": "UW",
        "insurance_category": "GROUP",
        "applicable_product_types": ["GROUP_DISABILITY", "GROUP_INCOME_PROTECTION"],
        "rating_system": "SUBSTANDARD",
        "tranches": [
            {"description": "Low Incidence (< 1.0% annual)", "age_from": 0, "age_to": 100, "value": -10, "rating_category": "LOW_INC", "rating_factor": 0.90, "underwriting_outcome": "PREFERRED"},
            {"description": "Standard Incidence (1.0-2.0% annual)", "age_from": 0, "age_to": 100, "value": 0, "rating_category": "STD_INC", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Elevated Incidence (2.0-3.5% annual)", "age_from": 0, "age_to": 100, "value": 25, "rating_category": "ELEV_INC", "rating_factor": 1.25, "underwriting_outcome": "TABLE_2"},
            {"description": "High Incidence (3.5-5.0% annual)", "age_from": 0, "age_to": 100, "value": 50, "rating_category": "HIGH_INC", "rating_factor": 1.50, "underwriting_outcome": "TABLE_4"},
            {"description": "Very High Incidence (> 5.0% annual)", "age_from": 0, "age_to": 100, "value": 100, "rating_category": "VHIGH_INC", "rating_factor": 2.0, "underwriting_outcome": "TABLE_8"},
        ]
    },
    # 8. Participation Requirements
    {
        "name": "Group Participation Requirement Scale",
        "description": "Eligibility and participation rate requirements for group coverage",
        "scale_type": "UW",
        "insurance_category": "GROUP",
        "applicable_product_types": ["GROUP_TERM", "GROUP_LIFE", "GROUP_HEALTH", "GROUP_DISABILITY"],
        "rating_system": "STANDARD",
        "tranches": [
            {"description": "Mandatory 100% Participation", "age_from": 0, "age_to": 100, "value": 0, "rating_category": "MANDATORY_100", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Voluntary > 75% Participation", "age_from": 0, "age_to": 100, "value": 10, "rating_category": "VOL_75_PLUS", "rating_factor": 1.10, "underwriting_outcome": "TABLE_1"},
            {"description": "Voluntary 50-75% Participation", "age_from": 0, "age_to": 100, "value": 25, "rating_category": "VOL_50_75", "rating_factor": 1.25, "underwriting_outcome": "TABLE_2"},
            {"description": "Voluntary < 50% Participation", "age_from": 0, "age_to": 100, "value": 50, "rating_category": "VOL_UNDER_50", "rating_factor": 1.50, "underwriting_outcome": "TABLE_4", "referral_condition": {"condition": "manual_review", "reason": "adverse_selection_risk"}},
        ]
    },
    # 9. Employer Contribution Level
    {
        "name": "Employer Contribution Scale",
        "description": "Employer premium contribution percentage impact on risk",
        "scale_type": "UW",
        "insurance_category": "GROUP",
        "applicable_product_types": ["GROUP_HEALTH", "GROUP_DISABILITY", "GROUP_LIFE"],
        "rating_system": "SUBSTANDARD",
        "tranches": [
            {"description": "Employer Pays 100%", "age_from": 0, "age_to": 100, "value": 0, "rating_category": "EMP_100", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Employer Pays 75-99%", "age_from": 0, "age_to": 100, "value": 5, "rating_category": "EMP_75_99", "rating_factor": 1.05, "underwriting_outcome": "STANDARD"},
            {"description": "Employer Pays 50-74%", "age_from": 0, "age_to": 100, "value": 15, "rating_category": "EMP_50_74", "rating_factor": 1.15, "underwriting_outcome": "TABLE_1"},
            {"description": "Employer Pays < 50%", "age_from": 0, "age_to": 100, "value": 30, "rating_category": "EMP_UNDER_50", "rating_factor": 1.30, "underwriting_outcome": "TABLE_3"},
        ]
    },
    # 10. Plan Design Richness
    {
        "name": "Group Plan Design Richness Scale",
        "description": "Benefit richness impact on utilization and adverse selection",
        "scale_type": "UW",
        "insurance_category": "GROUP",
        "applicable_product_types": ["GROUP_HEALTH", "GROUP_DISABILITY"],
        "rating_system": "SUBSTANDARD",
        "tranches": [
            {"description": "Lean Plan (High deductible, limited benefits)", "age_from": 0, "age_to": 100, "value": -10, "rating_category": "LEAN_PLAN", "rating_factor": 0.90, "underwriting_outcome": "PREFERRED"},
            {"description": "Standard Plan (Moderate deductible, comprehensive)", "age_from": 0, "age_to": 100, "value": 0, "rating_category": "STD_PLAN", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Rich Plan (Low deductible, extensive benefits)", "age_from": 0, "age_to": 100, "value": 20, "rating_category": "RICH_PLAN", "rating_factor": 1.20, "underwriting_outcome": "TABLE_1"},
            {"description": "Very Rich Plan (No deductible, premium benefits)", "age_from": 0, "age_to": 100, "value": 40, "rating_category": "VRICH_PLAN", "rating_factor": 1.40, "underwriting_outcome": "TABLE_3"},
        ]
    },
    # 11. Geographic Risk
    {
        "name": "Group Geographic Risk Scale",
        "description": "Regional risk variation for group insurance pricing",
        "scale_type": "UW",
        "insurance_category": "GROUP",
        "applicable_product_types": ["GROUP_TERM", "GROUP_LIFE", "GROUP_HEALTH", "GROUP_DISABILITY"],
        "rating_system": "SUBSTANDARD",
        "tranches": [
            {"description": "Low Risk Region (Metro, high provider density)", "age_from": 0, "age_to": 100, "value": 0, "rating_category": "GEO_LOW", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Standard Risk Region (Suburban)", "age_from": 0, "age_to": 100, "value": 5, "rating_category": "GEO_STD", "rating_factor": 1.05, "underwriting_outcome": "STANDARD"},
            {"description": "Elevated Risk Region (Rural, limited providers)", "age_from": 0, "age_to": 100, "value": 15, "rating_category": "GEO_ELEV", "rating_factor": 1.15, "underwriting_outcome": "TABLE_1"},
            {"description": "High Risk Region (Remote, provider shortage)", "age_from": 0, "age_to": 100, "value": 30, "rating_category": "GEO_HIGH", "rating_factor": 1.30, "underwriting_outcome": "TABLE_3"},
        ]
    },
    # 12. Group Size Premium Rate per 1000
    {
        "name": "Group Life Premium Rate per 1000",
        "description": "Base premium rates per $1000 coverage by age band for group life",
        "scale_type": "PREMIUM",
        "insurance_category": "GROUP",
        "applicable_product_types": ["GROUP_TERM", "GROUP_LIFE"],
        "rating_system": "STANDARD",
        "premium_output_type": "RATE_PER_THOUSAND",
        "tranches": [
            {"description": "Ages <25: $0.05 per $1000", "age_from": 18, "age_to": 24, "value": 0.05, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Ages 25-29: $0.06 per $1000", "age_from": 25, "age_to": 29, "value": 0.06, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Ages 30-34: $0.08 per $1000", "age_from": 30, "age_to": 34, "value": 0.08, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Ages 35-39: $0.11 per $1000", "age_from": 35, "age_to": 39, "value": 0.11, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Ages 40-44: $0.17 per $1000", "age_from": 40, "age_to": 44, "value": 0.17, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Ages 45-49: $0.28 per $1000", "age_from": 45, "age_to": 49, "value": 0.28, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Ages 50-54: $0.48 per $1000", "age_from": 50, "age_to": 54, "value": 0.48, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Ages 55-59: $0.82 per $1000", "age_from": 55, "age_to": 59, "value": 0.82, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Ages 60-64: $1.35 per $1000", "age_from": 60, "age_to": 64, "value": 1.35, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Ages 65-69: $2.20 per $1000", "age_from": 65, "age_to": 69, "value": 2.20, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Ages 70-74: $3.70 per $1000", "age_from": 70, "age_to": 74, "value": 3.70, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Ages 75+: $6.00 per $1000", "age_from": 75, "age_to": 100, "value": 6.00, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
        ]
    },
    # 13. Group Health Premium PMPM Base Rates
    {
        "name": "Group Health Base Premium PMPM",
        "description": "Base per-member-per-month premium rates by age band for group health",
        "scale_type": "PREMIUM",
        "insurance_category": "GROUP",
        "applicable_product_types": ["GROUP_HEALTH"],
        "rating_system": "STANDARD",
        "premium_output_type": "RATE_PER_THOUSAND",
        "tranches": [
            {"description": "Employee <25: $150 PMPM", "age_from": 18, "age_to": 24, "value": 150, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Employee 25-29: $180 PMPM", "age_from": 25, "age_to": 29, "value": 180, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Employee 30-34: $220 PMPM", "age_from": 30, "age_to": 34, "value": 220, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Employee 35-39: $280 PMPM", "age_from": 35, "age_to": 39, "value": 280, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Employee 40-44: $360 PMPM", "age_from": 40, "age_to": 44, "value": 360, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Employee 45-49: $480 PMPM", "age_from": 45, "age_to": 49, "value": 480, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Employee 50-54: $650 PMPM", "age_from": 50, "age_to": 54, "value": 650, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Employee 55-59: $900 PMPM", "age_from": 55, "age_to": 59, "value": 900, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Employee 60-64: $1200 PMPM", "age_from": 60, "age_to": 64, "value": 1200, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Spouse/Dependent <25: $120 PMPM", "age_from": 0, "age_to": 24, "value": 120, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Spouse/Dependent 25-44: $250 PMPM", "age_from": 25, "age_to": 44, "value": 250, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Spouse/Dependent 45-64: $500 PMPM", "age_from": 45, "age_to": 64, "value": 500, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
        ]
    },
    # 14. Group Disability Premium Rates
    {
        "name": "Group Disability Premium Rate Scale",
        "description": "Premium rates as % of covered payroll for group disability",
        "scale_type": "PREMIUM",
        "insurance_category": "GROUP",
        "applicable_product_types": ["GROUP_DISABILITY", "GROUP_INCOME_PROTECTION"],
        "rating_system": "STANDARD",
        "premium_output_type": "MULTIPLIER",
        "tranches": [
            {"description": "STD - Class 1 (Office): 0.15% of payroll", "age_from": 0, "age_to": 100, "value": 0.0015, "rating_category": "STD_CLASS_1", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "STD - Class 2 (Light Manual): 0.25% of payroll", "age_from": 0, "age_to": 100, "value": 0.0025, "rating_category": "STD_CLASS_2", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "STD - Class 3 (Moderate Manual): 0.40% of payroll", "age_from": 0, "age_to": 100, "value": 0.0040, "rating_category": "STD_CLASS_3", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "STD - Class 4 (Heavy Manual): 0.65% of payroll", "age_from": 0, "age_to": 100, "value": 0.0065, "rating_category": "STD_CLASS_4", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "LTD - Class 1 (Office): 0.30% of payroll", "age_from": 0, "age_to": 100, "value": 0.0030, "rating_category": "LTD_CLASS_1", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "LTD - Class 2 (Light Manual): 0.50% of payroll", "age_from": 0, "age_to": 100, "value": 0.0050, "rating_category": "LTD_CLASS_2", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "LTD - Class 3 (Moderate Manual): 0.80% of payroll", "age_from": 0, "age_to": 100, "value": 0.0080, "rating_category": "LTD_CLASS_3", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "LTD - Class 4 (Heavy Manual): 1.20% of payroll", "age_from": 0, "age_to": 100, "value": 0.0120, "rating_category": "LTD_CLASS_4", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
        ]
    },
    # 15. Group Underwriting - Medical Underwriting Requirements
    {
        "name": "Group Medical Underwriting Requirements",
        "description": "Medical underwriting requirements based on group size and coverage amount",
        "scale_type": "UW",
        "insurance_category": "GROUP",
        "applicable_product_types": ["GROUP_TERM", "GROUP_LIFE", "GROUP_HEALTH", "GROUP_DISABILITY"],
        "rating_system": "STANDARD",
        "tranches": [
            {"description": "Small Group (<50 lives) - Simplified Issue", "age_from": 0, "age_to": 100, "value": 0, "rating_category": "SI_ISSUE", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Medium Group (50-200 lives) - Guarantee Issue up to NLEM", "age_from": 0, "age_to": 100, "value": 0, "rating_category": "GI_NLEM", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Large Group (200+ lives) - Full Guarantee Issue", "age_from": 0, "age_to": 100, "value": 0, "rating_category": "FULL_GI", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Coverage > NLEM - Medical Evidence Required", "age_from": 0, "age_to": 100, "value": 0, "rating_category": "MED_EVIDENCE", "rating_factor": 1.0, "underwriting_outcome": "STANDARD", "referral_condition": {"condition": "medical_review_required", "reason": "over_nlem"}},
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
        print(f"Seeding {len(GROUP_SCALES)} group insurance underwriting scales...")

        for scale in GROUP_SCALES:
            scale_id = insert_scale(conn, scale, tenant_id, created_by)
            print(f"  ✓ Created: {scale['name']} ({scale_id})")

        print(f"\n✅ Successfully seeded {len(GROUP_SCALES)} group insurance scales!")

        # Verify
        cur = conn.cursor()
        cur.execute("""
            SELECT name, scale_type, insurance_category, rating_system, premium_output_type, version
            FROM uw_rate_scale
            WHERE tenant_id = %s AND created_by_override = %s AND insurance_category = 'GROUP'
            ORDER BY name
        """, (tenant_id, created_by))

        rows = cur.fetchall()
        print(f"\nVerification - {len(rows)} group scales in database:")
        for r in rows:
            print(f"  - {r['name']}: type={r['scale_type']}, rating={r['rating_system']}, output={r['premium_output_type']}, v={r['version']}")

        # Check tranche counts
        cur.execute("""
            SELECT s.name, COUNT(t.id) as tranche_count
            FROM uw_rate_scale s
            LEFT JOIN uw_scale_tranche t ON t.scale_id = s.id
            WHERE s.tenant_id = %s AND s.created_by_override = %s AND s.insurance_category = 'GROUP'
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