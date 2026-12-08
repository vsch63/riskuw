#!/usr/bin/env python3
"""
seed_uw_scales_individual.py
Creates 25 industry-standard individual life underwriting scales.
Run after V102 migration is applied.
"""

import os
import sys
import uuid
import psycopg2
import psycopg2.extras
from datetime import date

# Add project root to path
sys.path.insert(0, '/opt/riskuw')

from backend.config import cfg

# ─── Scale Definitions ─────────────────────────────────────────────────────────

INDIVIDUAL_SCALES = [
    # 1. Age-based Underwriting
    {
        "name": "Age-Based Underwriting Debit Scale",
        "description": "Standard age-band debit points for individual life underwriting",
        "scale_type": "UW",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "SUBSTANDARD",
        "tranches": [
            {"description": "Ages 18-30: Standard rates", "age_from": 18, "age_to": 30, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Ages 31-35: Minor debit", "age_from": 31, "age_to": 35, "value": 5, "rating_category": "TABLE_1", "rating_factor": 1.25, "underwriting_outcome": "TABLE_1"},
            {"description": "Ages 36-40: Moderate debit", "age_from": 36, "age_to": 40, "value": 15, "rating_category": "TABLE_2", "rating_factor": 1.50, "underwriting_outcome": "TABLE_2"},
            {"description": "Ages 41-45: Significant debit", "age_from": 41, "age_to": 45, "value": 30, "rating_category": "TABLE_3", "rating_factor": 1.75, "underwriting_outcome": "TABLE_3"},
            {"description": "Ages 46-50: High debit", "age_from": 46, "age_to": 50, "value": 50, "rating_category": "TABLE_4", "rating_factor": 2.0, "underwriting_outcome": "TABLE_4"},
            {"description": "Ages 51-55: Very high debit", "age_from": 51, "age_to": 55, "value": 75, "rating_category": "TABLE_5", "rating_factor": 2.25, "underwriting_outcome": "TABLE_5"},
            {"description": "Ages 56-60: Severe debit", "age_from": 56, "age_to": 60, "value": 100, "rating_category": "TABLE_6", "rating_factor": 2.5, "underwriting_outcome": "TABLE_6"},
            {"description": "Ages 61-65: Maximum debit", "age_from": 61, "age_to": 65, "value": 150, "rating_category": "TABLE_7", "rating_factor": 2.75, "underwriting_outcome": "TABLE_7"},
        ]
    },
    # 2. Height and Weight Assessment (Build Chart)
    {
        "name": "Height and Weight Build Chart",
        "description": "Build assessment based on height/weight ratio for individual life",
        "scale_type": "UW",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "SUBSTANDARD",
        "tranches": [
            {"description": "Preferred build (BMI 18.5-24.9)", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "PREFERRED", "rating_factor": 0.85, "underwriting_outcome": "PREFERRED"},
            {"description": "Standard build (BMI 25.0-29.9)", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Overweight build (BMI 30.0-34.9)", "age_from": 18, "age_to": 70, "value": 25, "rating_category": "TABLE_2", "rating_factor": 1.50, "underwriting_outcome": "TABLE_2"},
            {"description": "Obese Class I (BMI 35.0-39.9)", "age_from": 18, "age_to": 70, "value": 50, "rating_category": "TABLE_4", "rating_factor": 2.0, "underwriting_outcome": "TABLE_4"},
            {"description": "Obese Class II (BMI 40.0-44.9)", "age_from": 18, "age_to": 70, "value": 75, "rating_category": "TABLE_6", "rating_factor": 2.5, "underwriting_outcome": "TABLE_6"},
            {"description": "Obese Class III (BMI >= 45.0)", "age_from": 18, "age_to": 70, "value": 100, "rating_category": "TABLE_8", "rating_factor": 3.0, "underwriting_outcome": "TABLE_8"},
        ]
    },
    # 3. BMI Classification
    {
        "name": "BMI Classification Scale",
        "description": "Body Mass Index classification for underwriting risk assessment",
        "scale_type": "UW",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "SUBSTANDARD",
        "tranches": [
            {"description": "Underweight (BMI < 18.5)", "age_from": 18, "age_to": 70, "value": 25, "rating_category": "TABLE_2", "rating_factor": 1.50, "underwriting_outcome": "TABLE_2", "referral_condition": {"condition": "medical_review_required", "reason": "nutritional_assessment"}},
            {"description": "Normal (BMI 18.5-24.9)", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Overweight (BMI 25.0-29.9)", "age_from": 18, "age_to": 70, "value": 15, "rating_category": "TABLE_1", "rating_factor": 1.25, "underwriting_outcome": "TABLE_1"},
            {"description": "Obese I (BMI 30.0-34.9)", "age_from": 18, "age_to": 70, "value": 30, "rating_category": "TABLE_3", "rating_factor": 1.75, "underwriting_outcome": "TABLE_3"},
            {"description": "Obese II (BMI 35.0-39.9)", "age_from": 18, "age_to": 70, "value": 50, "rating_category": "TABLE_4", "rating_factor": 2.0, "underwriting_outcome": "TABLE_4"},
            {"description": "Obese III (BMI >= 40.0)", "age_from": 18, "age_to": 70, "value": 75, "rating_category": "TABLE_6", "rating_factor": 2.5, "underwriting_outcome": "TABLE_6", "referral_condition": {"condition": "medical_review_required", "reason": "comorbidity_screening"}},
        ]
    },
    # 4. Blood Pressure Assessment
    {
        "name": "Blood Pressure Assessment Scale",
        "description": "Systolic/Diastolic blood pressure bands for underwriting",
        "scale_type": "UW",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "SUBSTANDARD",
        "tranches": [
            {"description": "Optimal (<120/<80)", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "PREFERRED", "rating_factor": 0.85, "underwriting_outcome": "PREFERRED"},
            {"description": "Normal (120-129 / 80-84)", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "High Normal (130-139 / 85-89)", "age_from": 18, "age_to": 70, "value": 10, "rating_category": "TABLE_1", "rating_factor": 1.25, "underwriting_outcome": "TABLE_1"},
            {"description": "Stage 1 Hypertension (140-159 / 90-99)", "age_from": 18, "age_to": 70, "value": 25, "rating_category": "TABLE_2", "rating_factor": 1.50, "underwriting_outcome": "TABLE_2", "referral_condition": {"condition": "medical_review_required", "reason": "hypertension_control"}},
            {"description": "Stage 2 Hypertension (160-179 / 100-109)", "age_from": 18, "age_to": 70, "value": 50, "rating_category": "TABLE_4", "rating_factor": 2.0, "underwriting_outcome": "TABLE_4", "referral_condition": {"condition": "medical_review_required", "reason": "target_organ_damage"}},
            {"description": "Stage 3 Hypertension (>=180 / >=110)", "age_from": 18, "age_to": 70, "value": 100, "rating_category": "TABLE_8", "rating_factor": 3.0, "underwriting_outcome": "TABLE_8", "referral_condition": {"condition": "decline", "reason": "uncontrolled_hypertension"}},
        ]
    },
    # 5. Diabetes Underwriting
    {
        "name": "Diabetes Mellitus Underwriting Scale",
        "description": "Type 1 and Type 2 diabetes assessment by control level and duration",
        "scale_type": "UW",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "SUBSTANDARD",
        "tranches": [
            {"description": "Type 2, diet controlled, duration <5 years, HbA1c <7%", "age_from": 30, "age_to": 65, "value": 25, "rating_category": "TABLE_2", "rating_factor": 1.50, "underwriting_outcome": "TABLE_2"},
            {"description": "Type 2, oral meds, HbA1c 7-8%", "age_from": 30, "age_to": 65, "value": 50, "rating_category": "TABLE_4", "rating_factor": 2.0, "underwriting_outcome": "TABLE_4"},
            {"description": "Type 2, oral meds, HbA1c >8%", "age_from": 30, "age_to": 65, "value": 75, "rating_category": "TABLE_6", "rating_factor": 2.5, "underwriting_outcome": "TABLE_6"},
            {"description": "Type 2, insulin dependent, well controlled", "age_from": 30, "age_to": 60, "value": 75, "rating_category": "TABLE_6", "rating_factor": 2.5, "underwriting_outcome": "TABLE_6"},
            {"description": "Type 2, insulin dependent, poorly controlled", "age_from": 30, "age_to": 60, "value": 150, "rating_category": "TABLE_12", "rating_factor": 3.5, "underwriting_outcome": "TABLE_12", "referral_condition": {"condition": "decline", "reason": "poor_control"}},
            {"description": "Type 1 diabetes, any control", "age_from": 18, "age_to": 50, "value": 100, "rating_category": "TABLE_8", "rating_factor": 3.0, "underwriting_outcome": "TABLE_8", "referral_condition": {"condition": "medical_review_required", "reason": "type1_complications"}},
        ]
    },
    # 6. HbA1c Assessment
    {
        "name": "HbA1c Glycemic Control Scale",
        "description": "HbA1c levels for diabetes and pre-diabetes risk stratification",
        "scale_type": "UW",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "SUBSTANDARD",
        "tranches": [
            {"description": "Normal (<5.7%)", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Pre-diabetes (5.7-6.4%)", "age_from": 18, "age_to": 70, "value": 15, "rating_category": "TABLE_1", "rating_factor": 1.25, "underwriting_outcome": "TABLE_1"},
            {"description": "Diabetes well controlled (6.5-7.0%)", "age_from": 18, "age_to": 70, "value": 25, "rating_category": "TABLE_2", "rating_factor": 1.50, "underwriting_outcome": "TABLE_2"},
            {"description": "Diabetes fair control (7.1-8.0%)", "age_from": 18, "age_to": 70, "value": 50, "rating_category": "TABLE_4", "rating_factor": 2.0, "underwriting_outcome": "TABLE_4"},
            {"description": "Diabetes poor control (8.1-9.0%)", "age_from": 18, "age_to": 70, "value": 75, "rating_category": "TABLE_6", "rating_factor": 2.5, "underwriting_outcome": "TABLE_6"},
            {"description": "Diabetes very poor control (>9.0%)", "age_from": 18, "age_to": 70, "value": 150, "rating_category": "TABLE_12", "rating_factor": 3.5, "underwriting_outcome": "TABLE_12", "referral_condition": {"condition": "decline", "reason": "uncontrolled_diabetes"}},
        ]
    },
    # 7. Cholesterol/Lipid Profile
    {
        "name": "Cholesterol and Lipid Profile Scale",
        "description": "Total cholesterol, LDL, HDL, and triglycerides assessment",
        "scale_type": "UW",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "SUBSTANDARD",
        "tranches": [
            {"description": "Optimal lipids (TC<200, LDL<100, HDL>60, TG<150)", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "PREFERRED", "rating_factor": 0.85, "underwriting_outcome": "PREFERRED"},
            {"description": "Normal (TC 200-239, LDL 100-129, HDL 40-59, TG 150-199)", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Borderline (TC 240-279, LDL 130-159, HDL <40, TG 200-499)", "age_from": 18, "age_to": 70, "value": 20, "rating_category": "TABLE_1", "rating_factor": 1.25, "underwriting_outcome": "TABLE_1"},
            {"description": "High (TC >=280, LDL >=160, TG >=500)", "age_from": 18, "age_to": 70, "value": 40, "rating_category": "TABLE_3", "rating_factor": 1.75, "underwriting_outcome": "TABLE_3"},
            {"description": "Very high with treatment", "age_from": 18, "age_to": 70, "value": 60, "rating_category": "TABLE_5", "rating_factor": 2.25, "underwriting_outcome": "TABLE_5"},
        ]
    },
    # 8. Cardiac Risk Assessment
    {
        "name": "Cardiac Risk Assessment Scale",
        "description": "Coronary artery disease, MI, CABG, angioplasty risk stratification",
        "scale_type": "UW",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "SUBSTANDARD",
        "tranches": [
            {"description": "No cardiac history", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Family history only (premature CAD <55 male, <65 female)", "age_from": 18, "age_to": 70, "value": 15, "rating_category": "TABLE_1", "rating_factor": 1.25, "underwriting_outcome": "TABLE_1"},
            {"description": "Angina, stable, controlled", "age_from": 40, "age_to": 70, "value": 50, "rating_category": "TABLE_4", "rating_factor": 2.0, "underwriting_outcome": "TABLE_4", "referral_condition": {"condition": "medical_review_required", "reason": "stress_test_recent"}},
            {"description": "MI >3 years ago, no complications", "age_from": 40, "age_to": 70, "value": 75, "rating_category": "TABLE_6", "rating_factor": 2.5, "underwriting_outcome": "TABLE_6"},
            {"description": "MI 1-3 years ago", "age_from": 40, "age_to": 70, "value": 150, "rating_category": "TABLE_12", "rating_factor": 3.5, "underwriting_outcome": "TABLE_12", "referral_condition": {"condition": "decline", "reason": "recent_mi"}},
            {"description": "CABG/PCI >3 years, asymptomatic", "age_from": 40, "age_to": 70, "value": 75, "rating_category": "TABLE_6", "rating_factor": 2.5, "underwriting_outcome": "TABLE_6"},
            {"description": "CABG/PCI 1-3 years", "age_from": 40, "age_to": 70, "value": 100, "rating_category": "TABLE_8", "rating_factor": 3.0, "underwriting_outcome": "TABLE_8", "referral_condition": {"condition": "medical_review_required", "reason": "follow_up_required"}},
            {"description": "Heart failure / cardiomyopathy", "age_from": 18, "age_to": 70, "value": 200, "rating_category": "DECLINE", "rating_factor": 5.0, "underwriting_outcome": "DECLINE", "referral_condition": {"condition": "decline", "reason": "heart_failure"}},
        ]
    },
    # 9. Respiratory Conditions
    {
        "name": "Respiratory Conditions Underwriting Scale",
        "description": "Asthma, COPD, sleep apnea and other respiratory conditions",
        "scale_type": "UW",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "SUBSTANDARD",
        "tranches": [
            {"description": "No respiratory history", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Mild intermittent asthma, well controlled", "age_from": 18, "age_to": 65, "value": 10, "rating_category": "TABLE_1", "rating_factor": 1.25, "underwriting_outcome": "TABLE_1"},
            {"description": "Moderate persistent asthma, controlled", "age_from": 18, "age_to": 65, "value": 25, "rating_category": "TABLE_2", "rating_factor": 1.50, "underwriting_outcome": "TABLE_2"},
            {"description": "Severe asthma, frequent exacerbations", "age_from": 18, "age_to": 60, "value": 75, "rating_category": "TABLE_6", "rating_factor": 2.5, "underwriting_outcome": "TABLE_6", "referral_condition": {"condition": "medical_review_required", "reason": "pulmonary_function_test"}},
            {"description": "COPD mild (GOLD 1-2)", "age_from": 40, "age_to": 70, "value": 50, "rating_category": "TABLE_4", "rating_factor": 2.0, "underwriting_outcome": "TABLE_4"},
            {"description": "COPD moderate-severe (GOLD 3-4)", "age_from": 40, "age_to": 70, "value": 150, "rating_category": "TABLE_12", "rating_factor": 3.5, "underwriting_outcome": "TABLE_12", "referral_condition": {"condition": "decline", "reason": "severe_copd"}},
            {"description": "Sleep apnea, treated compliant", "age_from": 18, "age_to": 70, "value": 15, "rating_category": "TABLE_1", "rating_factor": 1.25, "underwriting_outcome": "TABLE_1"},
            {"description": "Sleep apnea, untreated/non-compliant", "age_from": 18, "age_to": 70, "value": 50, "rating_category": "TABLE_4", "rating_factor": 2.0, "underwriting_outcome": "TABLE_4"},
        ]
    },
    # 10. Kidney Function
    {
        "name": "Kidney Function Underwriting Scale",
        "description": "eGFR and creatinine-based renal function assessment",
        "scale_type": "UW",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "SUBSTANDARD",
        "tranches": [
            {"description": "Normal (eGFR >= 90)", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Mild decrease (eGFR 60-89)", "age_from": 18, "age_to": 70, "value": 10, "rating_category": "TABLE_1", "rating_factor": 1.25, "underwriting_outcome": "TABLE_1"},
            {"description": "Moderate decrease (eGFR 45-59)", "age_from": 18, "age_to": 70, "value": 30, "rating_category": "TABLE_3", "rating_factor": 1.75, "underwriting_outcome": "TABLE_3"},
            {"description": "Moderate-severe (eGFR 30-44)", "age_from": 18, "age_to": 70, "value": 75, "rating_category": "TABLE_6", "rating_factor": 2.5, "underwriting_outcome": "TABLE_6", "referral_condition": {"condition": "medical_review_required", "reason": "nephrology_eval"}},
            {"description": "Severe (eGFR 15-29)", "age_from": 18, "age_to": 70, "value": 150, "rating_category": "TABLE_12", "rating_factor": 3.5, "underwriting_outcome": "TABLE_12", "referral_condition": {"condition": "decline", "reason": "advanced_ckd"}},
            {"description": "Kidney failure / dialysis (eGFR <15)", "age_from": 18, "age_to": 70, "value": 200, "rating_category": "DECLINE", "rating_factor": 5.0, "underwriting_outcome": "DECLINE", "referral_condition": {"condition": "decline", "reason": "esrd"}},
        ]
    },
    # 11. Liver Function
    {
        "name": "Liver Function Underwriting Scale",
        "description": "ALT, AST, GGT, bilirubin assessment for hepatic risk",
        "scale_type": "UW",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "SUBSTANDARD",
        "tranches": [
            {"description": "Normal LFTs", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Mild elevation (ALT/AST 1-2x ULN)", "age_from": 18, "age_to": 70, "value": 15, "rating_category": "TABLE_1", "rating_factor": 1.25, "underwriting_outcome": "TABLE_1"},
            {"description": "Moderate elevation (ALT/AST 2-5x ULN)", "age_from": 18, "age_to": 70, "value": 40, "rating_category": "TABLE_3", "rating_factor": 1.75, "underwriting_outcome": "TABLE_3"},
            {"description": "Significant elevation (ALT/AST >5x ULN)", "age_from": 18, "age_to": 70, "value": 100, "rating_category": "TABLE_8", "rating_factor": 3.0, "underwriting_outcome": "TABLE_8", "referral_condition": {"condition": "medical_review_required", "reason": "hepatology_eval"}},
            {"description": "Chronic hepatitis B/C, inactive carrier", "age_from": 18, "age_to": 65, "value": 50, "rating_category": "TABLE_4", "rating_factor": 2.0, "underwriting_outcome": "TABLE_4"},
            {"description": "Chronic hepatitis B/C, active", "age_from": 18, "age_to": 60, "value": 150, "rating_category": "TABLE_12", "rating_factor": 3.5, "underwriting_outcome": "TABLE_12", "referral_condition": {"condition": "decline", "reason": "active_hepatitis"}},
            {"description": "Cirrhosis", "age_from": 18, "age_to": 70, "value": 200, "rating_category": "DECLINE", "rating_factor": 5.0, "underwriting_outcome": "DECLINE", "referral_condition": {"condition": "decline", "reason": "cirrhosis"}},
        ]
    },
    # 12. Cancer History
    {
        "name": "Cancer History Underwriting Scale",
        "description": "Cancer risk assessment by type, stage, and years since treatment",
        "scale_type": "UW",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "SUBSTANDARD",
        "tranches": [
            {"description": "No cancer history", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Basal cell carcinoma, excised", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Melanoma in situ, >5 years", "age_from": 18, "age_to": 70, "value": 15, "rating_category": "TABLE_1", "rating_factor": 1.25, "underwriting_outcome": "TABLE_1"},
            {"description": "Melanoma invasive, >10 years", "age_from": 18, "age_to": 70, "value": 50, "rating_category": "TABLE_4", "rating_factor": 2.0, "underwriting_outcome": "TABLE_4"},
            {"description": "Breast cancer Stage 0-1, >10 years", "age_from": 18, "age_to": 70, "value": 25, "rating_category": "TABLE_2", "rating_factor": 1.50, "underwriting_outcome": "TABLE_2"},
            {"description": "Breast cancer Stage 2-3, >10 years", "age_from": 18, "age_to": 70, "value": 75, "rating_category": "TABLE_6", "rating_factor": 2.5, "underwriting_outcome": "TABLE_6"},
            {"description": "Prostate cancer low grade, >10 years", "age_from": 40, "age_to": 70, "value": 25, "rating_category": "TABLE_2", "rating_factor": 1.50, "underwriting_outcome": "TABLE_2"},
            {"description": "Colorectal cancer Stage 1, >10 years", "age_from": 18, "age_to": 70, "value": 50, "rating_category": "TABLE_4", "rating_factor": 2.0, "underwriting_outcome": "TABLE_4"},
            {"description": "Any cancer <5 years since treatment", "age_from": 18, "age_to": 70, "value": 200, "rating_category": "DECLINE", "rating_factor": 5.0, "underwriting_outcome": "DECLINE", "referral_condition": {"condition": "decline", "reason": "recent_cancer"}},
            {"description": "Metastatic or hematologic malignancy", "age_from": 18, "age_to": 70, "value": 200, "rating_category": "DECLINE", "rating_factor": 5.0, "underwriting_outcome": "DECLINE", "referral_condition": {"condition": "decline", "reason": "metastatic_cancer"}},
        ]
    },
    # 13. Neurological Conditions
    {
        "name": "Neurological Conditions Underwriting Scale",
        "description": "Epilepsy, MS, stroke, Parkinson's and other neurological disorders",
        "scale_type": "UW",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "SUBSTANDARD",
        "tranches": [
            {"description": "No neurological history", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Epilepsy, well controlled >2 years seizure-free", "age_from": 18, "age_to": 60, "value": 25, "rating_category": "TABLE_2", "rating_factor": 1.50, "underwriting_outcome": "TABLE_2"},
            {"description": "Epilepsy, controlled <2 years", "age_from": 18, "age_to": 60, "value": 50, "rating_category": "TABLE_4", "rating_factor": 2.0, "underwriting_outcome": "TABLE_4"},
            {"description": "Epilepsy, uncontrolled", "age_from": 18, "age_to": 55, "value": 150, "rating_category": "TABLE_12", "rating_factor": 3.5, "underwriting_outcome": "TABLE_12", "referral_condition": {"condition": "decline", "reason": "uncontrolled_epilepsy"}},
            {"description": "Multiple sclerosis, mild relapsing-remitting", "age_from": 18, "age_to": 55, "value": 75, "rating_category": "TABLE_6", "rating_factor": 2.5, "underwriting_outcome": "TABLE_6"},
            {"description": "Multiple sclerosis, progressive", "age_from": 18, "age_to": 55, "value": 200, "rating_category": "DECLINE", "rating_factor": 5.0, "underwriting_outcome": "DECLINE"},
            {"description": "Stroke/TIA >5 years, no residual", "age_from": 40, "age_to": 70, "value": 50, "rating_category": "TABLE_4", "rating_factor": 2.0, "underwriting_outcome": "TABLE_4"},
            {"description": "Stroke/TIA 2-5 years", "age_from": 40, "age_to": 70, "value": 100, "rating_category": "TABLE_8", "rating_factor": 3.0, "underwriting_outcome": "TABLE_8"},
            {"description": "Stroke/TIA <2 years", "age_from": 40, "age_to": 70, "value": 200, "rating_category": "DECLINE", "rating_factor": 5.0, "underwriting_outcome": "DECLINE"},
        ]
    },
    # 14. Musculoskeletal Conditions
    {
        "name": "Musculoskeletal Conditions Underwriting Scale",
        "description": "Arthritis, back disorders, joint replacements",
        "scale_type": "UW",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "SUBSTANDARD",
        "tranches": [
            {"description": "No musculoskeletal history", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Osteoarthritis mild, single joint", "age_from": 40, "age_to": 70, "value": 10, "rating_category": "TABLE_1", "rating_factor": 1.25, "underwriting_outcome": "TABLE_1"},
            {"description": "Osteoarthritis multiple joints", "age_from": 40, "age_to": 70, "value": 25, "rating_category": "TABLE_2", "rating_factor": 1.50, "underwriting_outcome": "TABLE_2"},
            {"description": "Rheumatoid arthritis, controlled", "age_from": 18, "age_to": 65, "value": 40, "rating_category": "TABLE_3", "rating_factor": 1.75, "underwriting_outcome": "TABLE_3"},
            {"description": "Rheumatoid arthritis, active/systemic", "age_from": 18, "age_to": 60, "value": 100, "rating_category": "TABLE_8", "rating_factor": 3.0, "underwriting_outcome": "TABLE_8"},
            {"description": "Joint replacement, >2 years, no complications", "age_from": 40, "age_to": 70, "value": 15, "rating_category": "TABLE_1", "rating_factor": 1.25, "underwriting_outcome": "TABLE_1"},
            {"description": "Chronic back pain, surgical", "age_from": 18, "age_to": 65, "value": 30, "rating_category": "TABLE_3", "rating_factor": 1.75, "underwriting_outcome": "TABLE_3"},
        ]
    },
    # 15. Smoking and Tobacco Usage
    {
        "name": "Smoking and Tobacco Usage Scale",
        "description": "Smoking status, pack-years, and cessation duration",
        "scale_type": "UW",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "SUBSTANDARD",
        "tranches": [
            {"description": "Never smoked", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "PREFERRED", "rating_factor": 0.85, "underwriting_outcome": "PREFERRED"},
            {"description": "Former smoker, quit >10 years", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Former smoker, quit 5-10 years", "age_from": 18, "age_to": 70, "value": 15, "rating_category": "TABLE_1", "rating_factor": 1.25, "underwriting_outcome": "TABLE_1"},
            {"description": "Former smoker, quit 1-5 years", "age_from": 18, "age_to": 70, "value": 30, "rating_category": "TABLE_3", "rating_factor": 1.75, "underwriting_outcome": "TABLE_3"},
            {"description": "Former smoker, quit <1 year", "age_from": 18, "age_to": 70, "value": 50, "rating_category": "TABLE_4", "rating_factor": 2.0, "underwriting_outcome": "TABLE_4"},
            {"description": "Current smoker <10 pack-years", "age_from": 18, "age_to": 65, "value": 50, "rating_category": "TABLE_4", "rating_factor": 2.0, "underwriting_outcome": "TABLE_4"},
            {"description": "Current smoker 10-20 pack-years", "age_from": 18, "age_to": 60, "value": 75, "rating_category": "TABLE_6", "rating_factor": 2.5, "underwriting_outcome": "TABLE_6"},
            {"description": "Current smoker >20 pack-years", "age_from": 18, "age_to": 60, "value": 100, "rating_category": "TABLE_8", "rating_factor": 3.0, "underwriting_outcome": "TABLE_8"},
            {"description": "Other tobacco (chewing, vaping)", "age_from": 18, "age_to": 70, "value": 25, "rating_category": "TABLE_2", "rating_factor": 1.50, "underwriting_outcome": "TABLE_2"},
        ]
    },
    # 16. Alcohol Consumption
    {
        "name": "Alcohol Consumption Scale",
        "description": "Weekly units and alcohol-related disorders",
        "scale_type": "UW",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "SUBSTANDARD",
        "tranches": [
            {"description": "Non-drinker / occasional (<7 units/week)", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Moderate (7-14 units/week)", "age_from": 18, "age_to": 70, "value": 10, "rating_category": "TABLE_1", "rating_factor": 1.25, "underwriting_outcome": "TABLE_1"},
            {"description": "Heavy (15-28 units/week)", "age_from": 18, "age_to": 70, "value": 40, "rating_category": "TABLE_3", "rating_factor": 1.75, "underwriting_outcome": "TABLE_3"},
            {"description": "Very heavy (>28 units/week)", "age_from": 18, "age_to": 65, "value": 75, "rating_category": "TABLE_6", "rating_factor": 2.5, "underwriting_outcome": "TABLE_6"},
            {"description": "Alcohol use disorder, recovered >5 years", "age_from": 18, "age_to": 65, "value": 50, "rating_category": "TABLE_4", "rating_factor": 2.0, "underwriting_outcome": "TABLE_4"},
            {"description": "Alcohol use disorder, recovered <5 years", "age_from": 18, "age_to": 60, "value": 150, "rating_category": "TABLE_12", "rating_factor": 3.5, "underwriting_outcome": "TABLE_12", "referral_condition": {"condition": "decline", "reason": "recent_alcohol_disorder"}},
            {"description": "Active alcohol use disorder", "age_from": 18, "age_to": 70, "value": 200, "rating_category": "DECLINE", "rating_factor": 5.0, "underwriting_outcome": "DECLINE", "referral_condition": {"condition": "decline", "reason": "active_alcoholism"}},
        ]
    },
    # 17. Family Medical History
    {
        "name": "Family Medical History Scale",
        "description": "Premature death/disease in first-degree relatives",
        "scale_type": "UW",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "SUBSTANDARD",
        "tranches": [
            {"description": "No significant family history", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "One first-degree relative, CAD <55/65", "age_from": 18, "age_to": 70, "value": 10, "rating_category": "TABLE_1", "rating_factor": 1.25, "underwriting_outcome": "TABLE_1"},
            {"description": "Two first-degree relatives, CAD <55/65", "age_from": 18, "age_to": 70, "value": 25, "rating_category": "TABLE_2", "rating_factor": 1.50, "underwriting_outcome": "TABLE_2"},
            {"description": "First-degree relative, early cancer <50", "age_from": 18, "age_to": 70, "value": 15, "rating_category": "TABLE_1", "rating_factor": 1.25, "underwriting_outcome": "TABLE_1"},
            {"description": "Multiple first-degree relatives, hereditary cancer syndrome", "age_from": 18, "age_to": 60, "value": 50, "rating_category": "TABLE_4", "rating_factor": 2.0, "underwriting_outcome": "TABLE_4", "referral_condition": {"condition": "genetic_counseling", "reason": "hereditary_cancer"}},
            {"description": "First-degree relative, early stroke <55", "age_from": 18, "age_to": 70, "value": 15, "rating_category": "TABLE_1", "rating_factor": 1.25, "underwriting_outcome": "TABLE_1"},
        ]
    },
    # 18. Occupational Risk
    {
        "name": "Occupational Risk Classification Scale",
        "description": "Occupation class by hazard level for underwriting loading",
        "scale_type": "UW",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "SUBSTANDARD",
        "tranches": [
            {"description": "Class 1: Professional, administrative, office", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Class 2: Light manual, supervisory, retail", "age_from": 18, "age_to": 70, "value": 5, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Class 3: Skilled manual, light machinery", "age_from": 18, "age_to": 65, "value": 15, "rating_category": "TABLE_1", "rating_factor": 1.25, "underwriting_outcome": "TABLE_1"},
            {"description": "Class 4: Heavy manual, construction, factory", "age_from": 18, "age_to": 60, "value": 30, "rating_category": "TABLE_3", "rating_factor": 1.75, "underwriting_outcome": "TABLE_3"},
            {"description": "Class 5: High hazard - mining, offshore, heights", "age_from": 18, "age_to": 55, "value": 75, "rating_category": "TABLE_6", "rating_factor": 2.5, "underwriting_outcome": "TABLE_6"},
            {"description": "Class 6: Extreme hazard - explosives, aviation, diving", "age_from": 18, "age_to": 50, "value": 150, "rating_category": "TABLE_12", "rating_factor": 3.5, "underwriting_outcome": "TABLE_12", "referral_condition": {"condition": "referral_manual", "reason": "extreme_occupation"}},
        ]
    },
    # 19. Hazardous Hobbies and Activities
    {
        "name": "Hazardous Hobbies and Activities Scale",
        "description": "Aviation, scuba, motorsports, climbing and other high-risk activities",
        "scale_type": "UW",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "SUBSTANDARD",
        "tranches": [
            {"description": "No hazardous hobbies", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Recreational scuba (<30m, certified)", "age_from": 18, "age_to": 60, "value": 15, "rating_category": "TABLE_1", "rating_factor": 1.25, "underwriting_outcome": "TABLE_1"},
            {"description": "Technical/deep scuba (>30m)", "age_from": 18, "age_to": 55, "value": 50, "rating_category": "TABLE_4", "rating_factor": 2.0, "underwriting_outcome": "TABLE_4"},
            {"description": "Private pilot (VFR, >100 hrs/yr)", "age_from": 18, "age_to": 65, "value": 30, "rating_category": "TABLE_3", "rating_factor": 1.75, "underwriting_outcome": "TABLE_3"},
            {"description": "Private pilot (IFR, commercial)", "age_from": 18, "age_to": 60, "value": 50, "rating_category": "TABLE_4", "rating_factor": 2.0, "underwriting_outcome": "TABLE_4"},
            {"description": "Motorsports (racing, rally)", "age_from": 18, "age_to": 55, "value": 75, "rating_category": "TABLE_6", "rating_factor": 2.5, "underwriting_outcome": "TABLE_6"},
            {"description": "Mountaineering/rock climbing (high altitude)", "age_from": 18, "age_to": 55, "value": 50, "rating_category": "TABLE_4", "rating_factor": 2.0, "underwriting_outcome": "TABLE_4"},
            {"description": "Skydiving/BASE jumping", "age_from": 18, "age_to": 50, "value": 200, "rating_category": "DECLINE", "rating_factor": 5.0, "underwriting_outcome": "DECLINE", "referral_condition": {"condition": "decline", "reason": "extreme_sport"}},
        ]
    },
    # 20. Financial Underwriting
    {
        "name": "Financial Underwriting Scale",
        "description": "Income multiple, net worth, and insurable interest justification",
        "scale_type": "UW",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "REFERRAL_FINANCIAL",
        "tranches": [
            {"description": "Sum assured <= 10x annual income", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Sum assured 10-15x annual income", "age_from": 18, "age_to": 65, "value": 10, "rating_category": "REFERRAL_FINANCIAL", "rating_factor": 1.0, "underwriting_outcome": "REFERRAL_FINANCIAL", "referral_condition": {"condition": "financial_review", "reason": "high_income_multiple"}},
            {"description": "Sum assured 15-20x annual income", "age_from": 18, "age_to": 60, "value": 25, "rating_category": "REFERRAL_FINANCIAL", "rating_factor": 1.0, "underwriting_outcome": "REFERRAL_FINANCIAL", "referral_condition": {"condition": "financial_review", "reason": "very_high_income_multiple"}},
            {"description": "Sum assured >20x annual income", "age_from": 18, "age_to": 55, "value": 50, "rating_category": "REFERRAL_FINANCIAL", "rating_factor": 1.0, "underwriting_outcome": "REFERRAL_FINANCIAL", "referral_condition": {"condition": "financial_review", "reason": "extreme_income_multiple"}},
            {"description": "Key person / business insurance", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD", "referral_condition": {"condition": "financial_review", "reason": "business_justification_required"}},
            {"description": "Estate planning / legacy", "age_from": 40, "age_to": 75, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD", "referral_condition": {"condition": "financial_review", "reason": "estate_documentation"}},
        ]
    },
    # 21. Medical Examination Requirements
    {
        "name": "Medical Examination Requirements Scale",
        "description": "Age and sum assured based medical exam requirements",
        "scale_type": "UW",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "STANDARD",
        "tranches": [
            {"description": "Age <35, SA <=50L: Non-medical", "age_from": 18, "age_to": 34, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Age 35-45, SA <=50L: Paramedical", "age_from": 35, "age_to": 45, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Age 45-50, SA <=50L: Medical exam + labs", "age_from": 45, "age_to": 50, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Age >50 or SA >50L: Full medical + ECG", "age_from": 50, "age_to": 70, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "SA >1Cr: Full medical + ECG + stress test", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "SA >5Cr: Add TMT + echocardiogram", "age_from": 18, "age_to": 65, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
        ]
    },
    # 22. Laboratory Investigation Requirements
    {
        "name": "Laboratory Investigation Requirements Scale",
        "description": "Required lab tests by age and sum assured bands",
        "scale_type": "UW",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "STANDARD",
        "tranches": [
            {"description": "Basic: CBC, urine, glucose, lipids", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Extended: +LFT, RFT, HbA1c, PSA (M>50)", "age_from": 40, "age_to": 70, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Comprehensive: +HIV, Hep B/C, cardiac markers", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD", "referral_condition": {"condition": "high_sum_assured", "reason": "SA > 2Cr"}},
            {"description": "Special: Genetic testing (family history)", "age_from": 18, "age_to": 60, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD", "referral_condition": {"condition": "genetic_counseling", "reason": "family_history"}},
        ]
    },
    # 23. Previous Insurance History
    {
        "name": "Previous Insurance History Scale",
        "description": "Prior applications, ratings, declinations, lapses",
        "scale_type": "UW",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "STANDARD",
        "tranches": [
            {"description": "No previous insurance", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Previous standard policy, active", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Previous rated policy, accepted", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Previous decline <2 years ago", "age_from": 18, "age_to": 70, "value": 100, "rating_category": "REFERRAL_MANUAL", "rating_factor": 1.0, "underwriting_outcome": "REFERRAL_MANUAL", "referral_condition": {"condition": "manual_review", "reason": "recent_decline"}},
            {"description": "Previous decline >2 years ago", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Policy lapsed <1 year ago", "age_from": 18, "age_to": 70, "value": 15, "rating_category": "TABLE_1", "rating_factor": 1.25, "underwriting_outcome": "TABLE_1"},
            {"description": "Multiple applications different insurers", "age_from": 18, "age_to": 70, "value": 25, "rating_category": "REFERRAL_MANUAL", "rating_factor": 1.0, "underwriting_outcome": "REFERRAL_MANUAL", "referral_condition": {"condition": "manual_review", "reason": "multiple_applications"}},
        ]
    },
    # 24. Adverse Medical History
    {
        "name": "Adverse Medical History Scale",
        "description": "Composite scale for miscellaneous adverse medical conditions",
        "scale_type": "UW",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "SUBSTANDARD",
        "tranches": [
            {"description": "No adverse history", "age_from": 18, "age_to": 70, "value": 0, "rating_category": "STANDARD", "rating_factor": 1.0, "underwriting_outcome": "STANDARD"},
            {"description": "Minor condition, resolved >5 years", "age_from": 18, "age_to": 70, "value": 10, "rating_category": "TABLE_1", "rating_factor": 1.25, "underwriting_outcome": "TABLE_1"},
            {"description": "Moderate condition, controlled", "age_from": 18, "age_to": 70, "value": 30, "rating_category": "TABLE_3", "rating_factor": 1.75, "underwriting_outcome": "TABLE_3"},
            {"description": "Chronic condition, well managed", "age_from": 18, "age_to": 65, "value": 50, "rating_category": "TABLE_4", "rating_factor": 2.0, "underwriting_outcome": "TABLE_4"},
            {"description": "Chronic condition, partially controlled", "age_from": 18, "age_to": 65, "value": 75, "rating_category": "TABLE_6", "rating_factor": 2.5, "underwriting_outcome": "TABLE_6"},
            {"description": "Multiple comorbidities", "age_from": 18, "age_to": 65, "value": 100, "rating_category": "TABLE_8", "rating_factor": 3.0, "underwriting_outcome": "TABLE_8", "referral_condition": {"condition": "medical_review_required", "reason": "comorbidities"}},
            {"description": "Severe/unstable condition", "age_from": 18, "age_to": 60, "value": 200, "rating_category": "DECLINE", "rating_factor": 5.0, "underwriting_outcome": "DECLINE", "referral_condition": {"condition": "decline", "reason": "severe_condition"}},
        ]
    },
]

# ─── Database Operations ───────────────────────────────────────────────────────

def get_db_connection():
    return psycopg2.connect(cfg.database_url, cursor_factory=psycopg2.extras.RealDictCursor)

def insert_scale(conn, scale_data, tenant_id, created_by):
    """Insert a scale with its tranches, parameters, and details."""
    cur = conn.cursor()

    # Insert scale
    scale_id = str(uuid.uuid4())
    cur.execute("""
        INSERT INTO uw_rate_scale
        (id, tenant_id, name, description, scale_type, insurance_category,
         applicable_product_types, rating_system, version, is_active,
         created_by, updated_by, created_at, updated_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW(), NOW())
        RETURNING id
    """, (
        scale_id, tenant_id, scale_data["name"], scale_data["description"],
        scale_data["scale_type"], scale_data["insurance_category"],
        psycopg2.extras.Json(scale_data["applicable_product_types"]),
        scale_data["rating_system"], 1, True, created_by, created_by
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
            psycopg2.extras.Json(tranche.get("referral_condition")) if tranche.get("referral_condition") else None
        ))

        # Insert tranche detail (age band)
        detail_id = str(uuid.uuid4())
        cur.execute("""
            INSERT INTO uw_tranche_detail
            (id, tranche_id, age_from, age_to, value, sort_order, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, NOW())
        """, (
            detail_id, tranche_id, tranche["age_from"], tranche["age_to"],
            tranche["value"], i
        ))

        # Insert parameter for BMI/BP/other measurable
        param_name = get_parameter_name(scale_data["name"])
        if param_name:
            param_id = str(uuid.uuid4())
            cur.execute("""
                INSERT INTO uw_tranche_parameter
                (id, tranche_id, parameter_name, parameter_type, min_value, max_value, sort_order, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, NOW())
            """, (
                param_id, tranche_id, param_name, 'RANGE',
                tranche["age_from"], tranche["age_to"], i
            ))

    conn.commit()
    cur.close()
    return scale_id

def get_parameter_name(scale_name):
    """Map scale name to parameter name for uw_tranche_parameter."""
    param_map = {
        "Age-Based Underwriting Debit Scale": "applicant.age",
        "Height and Weight Build Chart": "applicant.bmi",
        "BMI Classification Scale": "applicant.bmi",
        "Blood Pressure Assessment Scale": "applicant.systolic_bp",
        "Diabetes Mellitus Underwriting Scale": "applicant.a1c",
        "HbA1c Glycemic Control Scale": "applicant.a1c",
        "Cholesterol and Lipid Profile Scale": "applicant.cholesterol_total",
        "Cardiac Risk Assessment Scale": "medical.cardiac_history",
        "Respiratory Conditions Underwriting Scale": "medical.respiratory_condition",
        "Kidney Function Underwriting Scale": "applicant.egfr",
        "Liver Function Underwriting Scale": "applicant.alt",
        "Cancer History Underwriting Scale": "medical.cancer_history",
        "Neurological Conditions Underwriting Scale": "medical.neurological_condition",
        "Musculoskeletal Conditions Underwriting Scale": "medical.musculoskeletal_condition",
        "Smoking and Tobacco Usage Scale": "applicant.tobacco_status",
        "Alcohol Consumption Scale": "applicant.alcohol_units_weekly",
        "Family Medical History Scale": "medical.family_history",
        "Occupational Risk Classification Scale": "applicant.occupation_class",
        "Hazardous Hobbies and Activities Scale": "applicant.hazardous_hobbies",
        "Financial Underwriting Scale": "financial.income_multiple",
        "Medical Examination Requirements Scale": "underwriting.exam_level",
        "Laboratory Investigation Requirements Scale": "underwriting.lab_level",
        "Previous Insurance History Scale": "underwriting.previous_history",
        "Adverse Medical History Scale": "medical.adverse_history",
    }
    return param_map.get(scale_name)

def main():
    tenant_id = "00000000-0000-0000-0000-000000000001"
    created_by = "enhancement_seed"

    conn = get_db_connection()
    try:
        print(f"Seeding {len(INDIVIDUAL_SCALES)} individual life underwriting scales...")

        for scale in INDIVIDUAL_SCALES:
            scale_id = insert_scale(conn, scale, tenant_id, created_by)
            print(f"  ✓ Created: {scale['name']} ({scale_id})")

        print(f"\n✅ Successfully seeded {len(INDIVIDUAL_SCALES)} scales!")

        # Verify
        cur = conn.cursor()
        cur.execute("""
            SELECT name, scale_type, insurance_category, rating_system, version, tranche_count
            FROM uw_rate_scale
            WHERE tenant_id = %s AND created_by_override = %s
            ORDER BY name
        """, (tenant_id, created_by))

        rows = cur.fetchall()
        print(f"\nVerification - {len(rows)} scales in database:")
        for r in rows:
            print(f"  - {r['name']}: type={r['scale_type']}, cat={r['insurance_category']}, rating={r['rating_system']}, v={r['version']}, tranches={r['tranche_count']}")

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