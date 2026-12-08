#!/usr/bin/env python3
"""
seed_uw_scales_rating_systems.py
Creates industry-standard rating system scales for premium calculation.
Run after individual UW scales are seeded.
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

# ─── Rating System Scale Definitions ──────────────────────────────────────────

RATING_SYSTEM_SCALES = [
    # 1. Standard/Prefereed/Substandard Rating Classes (Table Rating System)
    {
        "name": "Standard Rating Class Factors",
        "description": "Base rating factors for standard and preferred classes",
        "scale_type": "PREMIUM",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "STANDARD",
        "premium_output_type": "MULTIPLIER",
        "tranches": [
            {"description": "Preferred Plus (Super Preferred)", "value": 0.70, "rating_category": "PREFERRED_PLUS", "rating_factor": 0.70, "underwriting_outcome": "PREFERRED"},
            {"description": "Preferred", "value": 0.85, "rating_category": "PREFERRED", "rating_factor": 0.85, "underwriting_outcome": "PREFERRED"},
            {"description": "Standard Plus", "value": 0.95, "rating_category": "STANDARD_PLUS", "rating_factor": 0.95, "underwriting_outcome": "STANDARD"},
            {"description": "Standard", "value": 1.00, "rating_category": "STANDARD", "rating_factor": 1.00, "underwriting_outcome": "STANDARD"},
        ]
    },
    # 2. Substandard Table Ratings (Table 1-8)
    {
        "name": "Substandard Table Rating Factors (Table 1-8)",
        "description": "Table rating factors for substandard risks (Table 1 through 8)",
        "scale_type": "PREMIUM",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "TABLE_RATED",
        "premium_output_type": "MULTIPLIER",
        "tranches": [
            {"description": "Table 1 (25% extra)", "value": 1.25, "rating_category": "TABLE_1", "rating_factor": 1.25, "underwriting_outcome": "TABLE_1"},
            {"description": "Table 2 (50% extra)", "value": 1.50, "rating_category": "TABLE_2", "rating_factor": 1.50, "underwriting_outcome": "TABLE_2"},
            {"description": "Table 3 (75% extra)", "value": 1.75, "rating_category": "TABLE_3", "rating_factor": 1.75, "underwriting_outcome": "TABLE_3"},
            {"description": "Table 4 (100% extra)", "value": 2.00, "rating_category": "TABLE_4", "rating_factor": 2.00, "underwriting_outcome": "TABLE_4"},
            {"description": "Table 5 (125% extra)", "value": 2.25, "rating_category": "TABLE_5", "rating_factor": 2.25, "underwriting_outcome": "TABLE_5"},
            {"description": "Table 6 (150% extra)", "value": 2.50, "rating_category": "TABLE_6", "rating_factor": 2.50, "underwriting_outcome": "TABLE_6"},
            {"description": "Table 7 (175% extra)", "value": 2.75, "rating_category": "TABLE_7", "rating_factor": 2.75, "underwriting_outcome": "TABLE_7"},
            {"description": "Table 8 (200% extra)", "value": 3.00, "rating_category": "TABLE_8", "rating_factor": 3.00, "underwriting_outcome": "TABLE_8"},
        ]
    },
    # 3. Extended Table Ratings (Table 9-16 for severe risks)
    {
        "name": "Extended Table Rating Factors (Table 9-16)",
        "description": "Extended table ratings for severe substandard risks beyond Table H",
        "scale_type": "PREMIUM",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "TABLE_RATED",
        "premium_output_type": "MULTIPLIER",
        "tranches": [
            {"description": "Table 9 (225% extra)", "value": 3.25, "rating_category": "TABLE_9", "rating_factor": 3.25, "underwriting_outcome": "TABLE_9"},
            {"description": "Table 10 (250% extra)", "value": 3.50, "rating_category": "TABLE_10", "rating_factor": 3.50, "underwriting_outcome": "TABLE_10"},
            {"description": "Table 11 (275% extra)", "value": 3.75, "rating_category": "TABLE_11", "rating_factor": 3.75, "underwriting_outcome": "TABLE_11"},
            {"description": "Table 12 (300% extra)", "value": 4.00, "rating_category": "TABLE_12", "rating_factor": 4.00, "underwriting_outcome": "TABLE_12"},
            {"description": "Table 13 (325% extra)", "value": 4.25, "rating_category": "TABLE_13", "rating_factor": 4.25, "underwriting_outcome": "TABLE_13"},
            {"description": "Table 14 (350% extra)", "value": 4.50, "rating_category": "TABLE_14", "rating_factor": 4.50, "underwriting_outcome": "TABLE_14"},
            {"description": "Table 15 (375% extra)", "value": 4.75, "rating_category": "TABLE_15", "rating_factor": 4.75, "underwriting_outcome": "TABLE_15"},
            {"description": "Table 16 (400% extra)", "value": 5.00, "rating_category": "TABLE_16", "rating_factor": 5.00, "underwriting_outcome": "TABLE_16"},
        ]
    },
    # 4. Flat Extra Premiums (per $1000)
    {
        "name": "Flat Extra Premium Scale",
        "description": "Flat extra premiums per $1000 face amount for specific impairments",
        "scale_type": "PREMIUM",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "FLAT_EXTRA",
        "premium_output_type": "RATE_PER_THOUSAND",
        "tranches": [
            {"description": "Flat Extra $2.50 per $1000", "value": 2.50, "rating_category": "FLAT_EXTRA_2_50", "rating_factor": 1.0, "underwriting_outcome": "FLAT_EXTRA", "flat_extra_per_thousand": 2.50},
            {"description": "Flat Extra $3.50 per $1000", "value": 3.50, "rating_category": "FLAT_EXTRA_3_50", "rating_factor": 1.0, "underwriting_outcome": "FLAT_EXTRA", "flat_extra_per_thousand": 3.50},
            {"description": "Flat Extra $5.00 per $1000", "value": 5.00, "rating_category": "FLAT_EXTRA_5_00", "rating_factor": 1.0, "underwriting_outcome": "FLAT_EXTRA", "flat_extra_per_thousand": 5.00},
            {"description": "Flat Extra $7.50 per $1000", "value": 7.50, "rating_category": "FLAT_EXTRA_7_50", "rating_factor": 1.0, "underwriting_outcome": "FLAT_EXTRA", "flat_extra_per_thousand": 7.50},
            {"description": "Flat Extra $10.00 per $1000", "value": 10.00, "rating_category": "FLAT_EXTRA_10_00", "rating_factor": 1.0, "underwriting_outcome": "FLAT_EXTRA", "flat_extra_per_thousand": 10.00},
            {"description": "Flat Extra $15.00 per $1000", "value": 15.00, "rating_category": "FLAT_EXTRA_15_00", "rating_factor": 1.0, "underwriting_outcome": "FLAT_EXTRA", "flat_extra_per_thousand": 15.00},
            {"description": "Flat Extra $20.00 per $1000", "value": 20.00, "rating_category": "FLAT_EXTRA_20_00", "rating_factor": 1.0, "underwriting_outcome": "FLAT_EXTRA", "flat_extra_per_thousand": 20.00},
            {"description": "Flat Extra $25.00 per $1000", "value": 25.00, "rating_category": "FLAT_EXTRA_25_00", "rating_factor": 1.0, "underwriting_outcome": "FLAT_EXTRA", "flat_extra_per_thousand": 25.00},
        ]
    },
    # 5. Percentage Extra Premiums
    {
        "name": "Percentage Extra Premium Scale",
        "description": "Percentage extra premiums applied to base premium",
        "scale_type": "PREMIUM",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "PERCENTAGE_EXTRA",
        "premium_output_type": "MULTIPLIER",
        "tranches": [
            {"description": "10% Extra Premium", "value": 0.10, "rating_category": "PCT_EXTRA_10", "rating_factor": 1.10, "underwriting_outcome": "PERCENTAGE_EXTRA"},
            {"description": "15% Extra Premium", "value": 0.15, "rating_category": "PCT_EXTRA_15", "rating_factor": 1.15, "underwriting_outcome": "PERCENTAGE_EXTRA"},
            {"description": "20% Extra Premium", "value": 0.20, "rating_category": "PCT_EXTRA_20", "rating_factor": 1.20, "underwriting_outcome": "PERCENTAGE_EXTRA"},
            {"description": "25% Extra Premium", "value": 0.25, "rating_category": "PCT_EXTRA_25", "rating_factor": 1.25, "underwriting_outcome": "PERCENTAGE_EXTRA"},
            {"description": "30% Extra Premium", "value": 0.30, "rating_category": "PCT_EXTRA_30", "rating_factor": 1.30, "underwriting_outcome": "PERCENTAGE_EXTRA"},
            {"description": "40% Extra Premium", "value": 0.40, "rating_category": "PCT_EXTRA_40", "rating_factor": 1.40, "underwriting_outcome": "PERCENTAGE_EXTRA"},
            {"description": "50% Extra Premium", "value": 0.50, "rating_category": "PCT_EXTRA_50", "rating_factor": 1.50, "underwriting_outcome": "PERCENTAGE_EXTRA"},
            {"description": "75% Extra Premium", "value": 0.75, "rating_category": "PCT_EXTRA_75", "rating_factor": 1.75, "underwriting_outcome": "PERCENTAGE_EXTRA"},
            {"description": "100% Extra Premium", "value": 1.00, "rating_category": "PCT_EXTRA_100", "rating_factor": 2.00, "underwriting_outcome": "PERCENTAGE_EXTRA"},
        ]
    },
    # 6. Temporary Extra Premiums (for temporary conditions)
    {
        "name": "Temporary Extra Premium Scale",
        "description": "Temporary flat extra premiums for recoverable conditions (e.g., recent surgery, temporary hypertension)",
        "scale_type": "PREMIUM",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "TEMP_EXTRA",
        "premium_output_type": "RATE_PER_THOUSAND",
        "tranches": [
            {"description": "Temp Extra $2.50/$1000 for 1 year", "value": 2.50, "rating_category": "TEMP_EXTRA_1YR", "rating_factor": 1.0, "underwriting_outcome": "TEMP_EXTRA", "flat_extra_per_thousand": 2.50, "duration_years": 1},
            {"description": "Temp Extra $5.00/$1000 for 2 years", "value": 5.00, "rating_category": "TEMP_EXTRA_2YR", "rating_factor": 1.0, "underwriting_outcome": "TEMP_EXTRA", "flat_extra_per_thousand": 5.00, "duration_years": 2},
            {"description": "Temp Extra $7.50/$1000 for 3 years", "value": 7.50, "rating_category": "TEMP_EXTRA_3YR", "rating_factor": 1.0, "underwriting_outcome": "TEMP_EXTRA", "flat_extra_per_thousand": 7.50, "duration_years": 3},
            {"description": "Temp Extra $10.00/$1000 for 5 years", "value": 10.00, "rating_category": "TEMP_EXTRA_5YR", "rating_factor": 1.0, "underwriting_outcome": "TEMP_EXTRA", "flat_extra_per_thousand": 10.00, "duration_years": 5},
        ]
    },
    # 7. Permanent Extra Premiums
    {
        "name": "Permanent Extra Premium Scale",
        "description": "Permanent flat extra premiums for permanent impairments",
        "scale_type": "PREMIUM",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "PERM_EXTRA",
        "premium_output_type": "RATE_PER_THOUSAND",
        "tranches": [
            {"description": "Perm Extra $2.50/$1000 lifetime", "value": 2.50, "rating_category": "PERM_EXTRA_LOW", "rating_factor": 1.0, "underwriting_outcome": "PERM_EXTRA", "flat_extra_per_thousand": 2.50},
            {"description": "Perm Extra $5.00/$1000 lifetime", "value": 5.00, "rating_category": "PERM_EXTRA_MED", "rating_factor": 1.0, "underwriting_outcome": "PERM_EXTRA", "flat_extra_per_thousand": 5.00},
            {"description": "Perm Extra $7.50/$1000 lifetime", "value": 7.50, "rating_category": "PERM_EXTRA_HIGH", "rating_factor": 1.0, "underwriting_outcome": "PERM_EXTRA", "flat_extra_per_thousand": 7.50},
            {"description": "Perm Extra $10.00/$1000 lifetime", "value": 10.00, "rating_category": "PERM_EXTRA_VHIGH", "rating_factor": 1.0, "underwriting_outcome": "PERM_EXTRA", "flat_extra_per_thousand": 10.00},
        ]
    },
    # 8. Postponement Scale
    {
        "name": "Postponement Scale",
        "description": "Postponement periods for recent medical events or conditions",
        "scale_type": "UW",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "POSTPONE",
        "premium_output_type": "MULTIPLIER",
        "tranches": [
            {"description": "Postpone 3 months (recent minor surgery)", "value": 0, "rating_category": "POSTPONE_3M", "rating_factor": 1.0, "underwriting_outcome": "POSTPONE", "postpone_months": 3},
            {"description": "Postpone 6 months (recent major illness)", "value": 0, "rating_category": "POSTPONE_6M", "rating_factor": 1.0, "underwriting_outcome": "POSTPONE", "postpone_months": 6},
            {"description": "Postpone 12 months (recent cancer treatment)", "value": 0, "rating_category": "POSTPONE_12M", "rating_factor": 1.0, "underwriting_outcome": "POSTPONE", "postpone_months": 12},
            {"description": "Postpone 24 months (recent MI/stroke)", "value": 0, "rating_category": "POSTPONE_24M", "rating_factor": 1.0, "underwriting_outcome": "POSTPONE", "postpone_months": 24},
            {"description": "Postpone 36 months (recent substance abuse)", "value": 0, "rating_category": "POSTPONE_36M", "rating_factor": 1.0, "underwriting_outcome": "POSTPONE", "postpone_months": 36},
        ]
    },
    # 9. Decline Scale
    {
        "name": "Decline Scale",
        "description": "Automatic decline conditions",
        "scale_type": "UW",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "DECLINE",
        "premium_output_type": "MULTIPLIER",
        "tranches": [
            {"description": "Automatic Decline - Metastatic Cancer", "value": 0, "rating_category": "DECLINE_CANCER", "rating_factor": 0, "underwriting_outcome": "DECLINE", "decline_reason": "metastatic_cancer"},
            {"description": "Automatic Decline - Severe Heart Failure", "value": 0, "rating_category": "DECLINE_HF", "rating_factor": 0, "underwriting_outcome": "DECLINE", "decline_reason": "heart_failure"},
            {"description": "Automatic Decline - ESRD on Dialysis", "value": 0, "rating_category": "DECLINE_ESRD", "rating_factor": 0, "underwriting_outcome": "DECLINE", "decline_reason": "esrd"},
            {"description": "Automatic Decline - Active Alcohol/Drug Dependence", "value": 0, "rating_category": "DECLINE_SUBSTANCE", "rating_factor": 0, "underwriting_outcome": "DECLINE", "decline_reason": "active_substance_abuse"},
            {"description": "Automatic Decline - HIV/AIDS (symptomatic)", "value": 0, "rating_category": "DECLINE_HIV", "rating_factor": 0, "underwriting_outcome": "DECLINE", "decline_reason": "hiv_aids"},
            {"description": "Automatic Decline - Cirrhosis", "value": 0, "rating_category": "DECLINE_CIRRHOSIS", "rating_factor": 0, "underwriting_outcome": "DECLINE", "decline_reason": "cirrhosis"},
        ]
    },
    # 10. Medical Referral Scale
    {
        "name": "Medical Referral Scale",
        "description": "Conditions requiring medical reviewer referral",
        "scale_type": "UW",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "REFERRAL_MEDICAL",
        "premium_output_type": "MULTIPLIER",
        "tranches": [
            {"description": "Refer to Medical Reviewer - Complex Cardiac", "value": 0, "rating_category": "REF_CARDIAC", "rating_factor": 1.0, "underwriting_outcome": "REFERRAL_MEDICAL", "referral_type": "cardiac"},
            {"description": "Refer to Medical Reviewer - Neurological", "value": 0, "rating_category": "REF_NEURO", "rating_factor": 1.0, "underwriting_outcome": "REFERRAL_MEDICAL", "referral_type": "neurological"},
            {"description": "Refer to Medical Reviewer - Oncology", "value": 0, "rating_category": "REF_ONCOLOGY", "rating_factor": 1.0, "underwriting_outcome": "REFERRAL_MEDICAL", "referral_type": "oncology"},
            {"description": "Refer to Medical Reviewer - Rare Disease", "value": 0, "rating_category": "REF_RARE", "rating_factor": 1.0, "underwriting_outcome": "REFERRAL_MEDICAL", "referral_type": "rare_disease"},
        ]
    },
    # 11. Financial Referral Scale
    {
        "name": "Financial Referral Scale",
        "description": "Cases requiring financial underwriting review",
        "scale_type": "UW",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "REFERRAL_FINANCIAL",
        "premium_output_type": "MULTIPLIER",
        "tranches": [
            {"description": "Financial Review - High Income Multiple (10-15x)", "value": 0, "rating_category": "FIN_REV_HIGH", "rating_factor": 1.0, "underwriting_outcome": "REFERRAL_FINANCIAL", "review_type": "income_multiple"},
            {"description": "Financial Review - Very High Income Multiple (15-20x)", "value": 0, "rating_category": "FIN_REV_VHIGH", "rating_factor": 1.0, "underwriting_outcome": "REFERRAL_FINANCIAL", "review_type": "income_multiple"},
            {"description": "Financial Review - Extreme Income Multiple (>20x)", "value": 0, "rating_category": "FIN_REV_EXTREME", "rating_factor": 1.0, "underwriting_outcome": "REFERRAL_FINANCIAL", "review_type": "income_multiple"},
            {"description": "Financial Review - Key Person Insurance", "value": 0, "rating_category": "FIN_REV_KEYPERSON", "rating_factor": 1.0, "underwriting_outcome": "REFERRAL_FINANCIAL", "review_type": "key_person"},
            {"description": "Financial Review - Business Succession", "value": 0, "rating_category": "FIN_REV_BIZSUCC", "rating_factor": 1.0, "underwriting_outcome": "REFERRAL_FINANCIAL", "review_type": "business_succession"},
            {"description": "Financial Review - Estate Planning", "value": 0, "rating_category": "FIN_REV_ESTATE", "rating_factor": 1.0, "underwriting_outcome": "REFERRAL_FINANCIAL", "review_type": "estate_planning"},
        ]
    },
    # 12. Manual Referral Scale
    {
        "name": "Manual Referral Scale",
        "description": "Cases requiring manual underwriter review",
        "scale_type": "UW",
        "insurance_category": "INDIVIDUAL",
        "applicable_product_types": ["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT", "ULIP"],
        "rating_system": "REFERRAL_MANUAL",
        "premium_output_type": "MULTIPLIER",
        "tranches": [
            {"description": "Manual Review - Multiple Applications", "value": 0, "rating_category": "MANUAL_MULTIAPP", "rating_factor": 1.0, "underwriting_outcome": "REFERRAL_MANUAL", "referral_reason": "multiple_applications"},
            {"description": "Manual Review - Recent Decline (<2 years)", "value": 0, "rating_category": "MANUAL_RECENT_DECLINE", "rating_factor": 1.0, "underwriting_outcome": "REFERRAL_MANUAL", "referral_reason": "recent_decline"},
            {"description": "Manual Review - Occupational Hazard", "value": 0, "rating_category": "MANUAL_OCCUPATION", "rating_factor": 1.0, "underwriting_outcome": "REFERRAL_MANUAL", "referral_reason": "hazardous_occupation"},
            {"description": "Manual Review - Avocation Hazard", "value": 0, "rating_category": "MANUAL_AVOCATION", "rating_factor": 1.0, "underwriting_outcome": "REFERRAL_MANUAL", "referral_reason": "hazardous_avocation"},
            {"description": "Manual Review - Genetic Testing Indicated", "value": 0, "rating_category": "MANUAL_GENETIC", "rating_factor": 1.0, "underwriting_outcome": "REFERRAL_MANUAL", "referral_reason": "genetic_testing"},
            {"description": "Manual Review - Foreign National / Non-Resident", "value": 0, "rating_category": "MANUAL_FOREIGN", "rating_factor": 1.0, "underwriting_outcome": "REFERRAL_MANUAL", "referral_reason": "foreign_national"},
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
            psycopg2.extras.Json({})  # Empty referral condition for rating scales
        ))

        # Insert tranche detail
        detail_id = str(uuid.uuid4())
        # For rating scales, age_from/age_to are not applicable, use 0-100
        cur.execute("""
            INSERT INTO uw_tranche_detail
            (id, tranche_id, age_from, age_to, value, sort_order, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, NOW())
        """, (
            detail_id, tranche_id, 0, 100, tranche["value"], i
        ))

        # Insert parameter for premium output type
        param_id = str(uuid.uuid4())
        param_name = "rating_factor" if scale_data.get("premium_output_type") == "MULTIPLIER" else "flat_extra_per_thousand"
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
        print(f"Seeding {len(RATING_SYSTEM_SCALES)} rating system scales...")

        for scale in RATING_SYSTEM_SCALES:
            scale_id = insert_scale(conn, scale, tenant_id, created_by)
            print(f"  ✓ Created: {scale['name']} ({scale_id})")

        print(f"\n✅ Successfully seeded {len(RATING_SYSTEM_SCALES)} rating system scales!")

        # Verify
        cur = conn.cursor()
        cur.execute("""
            SELECT name, scale_type, insurance_category, rating_system, premium_output_type, version
            FROM uw_rate_scale
            WHERE tenant_id = %s AND created_by_override = %s
            ORDER BY name
        """, (tenant_id, created_by))

        rows = cur.fetchall()
        print(f"\nVerification - {len(rows)} scales in database:")
        for r in rows:
            print(f"  - {r['name']}: type={r['scale_type']}, cat={r['insurance_category']}, rating={r['rating_system']}, output={r['premium_output_type']}, v={r['version']}")

        # Check tranche counts
        cur.execute("""
            SELECT s.name, COUNT(t.id) as tranche_count
            FROM uw_rate_scale s
            LEFT JOIN uw_scale_tranche t ON t.scale_id = s.id
            WHERE s.tenant_id = %s AND s.created_by_override = %s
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