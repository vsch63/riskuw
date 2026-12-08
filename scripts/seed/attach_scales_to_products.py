#!/usr/bin/env python3
"""
attach_scales_to_products.py
Attaches UW scales to products via uw_product_scale table.
Uses scale names to find actual IDs (since seed scripts generate random UUIDs).
"""

import os
import sys
import uuid

sys.path.insert(0, '/opt/riskuw')

import psycopg2
import psycopg2.extras


# Product to UW Scale mapping by scale NAME (not ID)
# Maps product_code -> list of scale names
PRODUCT_SCALE_MAP = {
    "IND-TERM-20": {
        "INDIVIDUAL": [
            # Core individual life UW scales (25 scales)
            "Age-Based Underwriting Debit Scale",
            "Height and Weight Build Chart",
            "BMI Classification Scale",
            "Blood Pressure Assessment Scale",
            "Diabetes Mellitus Underwriting Scale",
            "HbA1c Glycemic Control Scale",
            "Cholesterol and Lipid Profile Scale",
            "Cardiac Risk Assessment Scale",
            "Respiratory Conditions Underwriting Scale",
            "Kidney Function Underwriting Scale",
            "Liver Function Underwriting Scale",
            "Cancer History Underwriting Scale",
            "Neurological Conditions Underwriting Scale",
            "Musculoskeletal Conditions Underwriting Scale",
            "Smoking and Tobacco Usage Scale",
            "Alcohol Consumption Scale",
            "Family Medical History Scale",
            "Occupational Risk Classification Scale",
            "Hazardous Hobbies and Activities Scale",
            "Financial Underwriting Scale",
            "Medical Examination Requirements Scale",
            "Laboratory Investigation Requirements Scale",
            "Previous Insurance History Scale",
            "Adverse Medical History Scale",
            # Referral/outcome scales
            "Postponement Scale",
            "Decline Scale",
            "Medical Referral Scale",
            "Financial Referral Scale",
            "Manual Referral Scale",
        ],
    },
    "IND-TERM-30": {
        "INDIVIDUAL": [
            # Same as IND-TERM-20 - standard individual term
            "Age-Based Underwriting Debit Scale",
            "Height and Weight Build Chart",
            "BMI Classification Scale",
            "Blood Pressure Assessment Scale",
            "Diabetes Mellitus Underwriting Scale",
            "HbA1c Glycemic Control Scale",
            "Cholesterol and Lipid Profile Scale",
            "Cardiac Risk Assessment Scale",
            "Respiratory Conditions Underwriting Scale",
            "Kidney Function Underwriting Scale",
            "Liver Function Underwriting Scale",
            "Cancer History Underwriting Scale",
            "Neurological Conditions Underwriting Scale",
            "Musculoskeletal Conditions Underwriting Scale",
            "Smoking and Tobacco Usage Scale",
            "Alcohol Consumption Scale",
            "Family Medical History Scale",
            "Occupational Risk Classification Scale",
            "Hazardous Hobbies and Activities Scale",
            "Financial Underwriting Scale",
            "Medical Examination Requirements Scale",
            "Laboratory Investigation Requirements Scale",
            "Previous Insurance History Scale",
            "Adverse Medical History Scale",
            # Referral/outcome scales
            "Postponement Scale",
            "Decline Scale",
            "Medical Referral Scale",
            "Financial Referral Scale",
            "Manual Referral Scale",
        ],
    },
    "BSLI-END-10": {
        "INDIVIDUAL": [
            # Same as IND-TERM-20
            "Age-Based Underwriting Debit Scale",
            "Height and Weight Build Chart",
            "BMI Classification Scale",
            "Blood Pressure Assessment Scale",
            "Diabetes Mellitus Underwriting Scale",
            "HbA1c Glycemic Control Scale",
            "Cholesterol and Lipid Profile Scale",
            "Cardiac Risk Assessment Scale",
            "Respiratory Conditions Underwriting Scale",
            "Kidney Function Underwriting Scale",
            "Liver Function Underwriting Scale",
            "Cancer History Underwriting Scale",
            "Neurological Conditions Underwriting Scale",
            "Musculoskeletal Conditions Underwriting Scale",
            "Smoking and Tobacco Usage Scale",
            "Alcohol Consumption Scale",
            "Family Medical History Scale",
            "Occupational Risk Classification Scale",
            "Hazardous Hobbies and Activities Scale",
            "Financial Underwriting Scale",
            "Medical Examination Requirements Scale",
            "Laboratory Investigation Requirements Scale",
            "Previous Insurance History Scale",
            "Adverse Medical History Scale",
            # Referral/outcome scales
            "Postponement Scale",
            "Decline Scale",
            "Medical Referral Scale",
            "Financial Referral Scale",
            "Manual Referral Scale",
        ],
    },
    "IND-UL-100": {
        "INDIVIDUAL": [
            # Same as IND-TERM-20
            "Age-Based Underwriting Debit Scale",
            "Height and Weight Build Chart",
            "BMI Classification Scale",
            "Blood Pressure Assessment Scale",
            "Diabetes Mellitus Underwriting Scale",
            "HbA1c Glycemic Control Scale",
            "Cholesterol and Lipid Profile Scale",
            "Cardiac Risk Assessment Scale",
            "Respiratory Conditions Underwriting Scale",
            "Kidney Function Underwriting Scale",
            "Liver Function Underwriting Scale",
            "Cancer History Underwriting Scale",
            "Neurological Conditions Underwriting Scale",
            "Musculoskeletal Conditions Underwriting Scale",
            "Smoking and Tobacco Usage Scale",
            "Alcohol Consumption Scale",
            "Family Medical History Scale",
            "Occupational Risk Classification Scale",
            "Hazardous Hobbies and Activities Scale",
            "Financial Underwriting Scale",
            "Medical Examination Requirements Scale",
            "Laboratory Investigation Requirements Scale",
            "Previous Insurance History Scale",
            "Adverse Medical History Scale",
            # Referral/outcome scales
            "Postponement Scale",
            "Decline Scale",
            "Medical Referral Scale",
            "Financial Referral Scale",
            "Manual Referral Scale",
        ],
    },
    "IND-GI-FE": {
        "INDIVIDUAL": [
            # Minimal set for guaranteed issue
            "Age-Based Underwriting Debit Scale",
            "Height and Weight Build Chart",
            "Medical Examination Requirements Scale",
            "Postponement Scale",
            "Decline Scale",
        ],
    },
    "IND-GRP-BASIC": {
        "GROUP": [
            # Group life UW scales (15 scales)
            "Group Size Experience Rating Scale",
            "Group Age Distribution Scale",
            "Group Gender Distribution Scale",
            "Industry Risk Classification Scale",
            "Group Medical Claims Experience Scale",
            "Group Life Mortality Experience Scale",
            "Group Disability Incidence Experience Scale",
            "Group Participation Requirement Scale",
            "Employer Contribution Scale",
            "Group Plan Design Richness Scale",
            "Group Geographic Risk Scale",
            "Group Medical Underwriting Requirements",
            "Group Life Premium Rate per 1000",
            "Group Health Base Premium PMPM",
            "Group Disability Premium Rate Scale",
        ],
    },
    "IND-KEYMAN": {
        "INDIVIDUAL": [
            # Same as IND-TERM-20
            "Age-Based Underwriting Debit Scale",
            "Height and Weight Build Chart",
            "BMI Classification Scale",
            "Blood Pressure Assessment Scale",
            "Diabetes Mellitus Underwriting Scale",
            "HbA1c Glycemic Control Scale",
            "Cholesterol and Lipid Profile Scale",
            "Cardiac Risk Assessment Scale",
            "Respiratory Conditions Underwriting Scale",
            "Kidney Function Underwriting Scale",
            "Liver Function Underwriting Scale",
            "Cancer History Underwriting Scale",
            "Neurological Conditions Underwriting Scale",
            "Musculoskeletal Conditions Underwriting Scale",
            "Smoking and Tobacco Usage Scale",
            "Alcohol Consumption Scale",
            "Family Medical History Scale",
            "Occupational Risk Classification Scale",
            "Hazardous Hobbies and Activities Scale",
            "Financial Underwriting Scale",
            "Medical Examination Requirements Scale",
            "Laboratory Investigation Requirements Scale",
            "Previous Insurance History Scale",
            "Adverse Medical History Scale",
            # Referral/outcome scales
            "Postponement Scale",
            "Decline Scale",
            "Medical Referral Scale",
            "Financial Referral Scale",
            "Manual Referral Scale",
        ],
    },
    "IND-WL-65": {
        "INDIVIDUAL": [
            # Same as IND-TERM-20
            "Age-Based Underwriting Debit Scale",
            "Height and Weight Build Chart",
            "BMI Classification Scale",
            "Blood Pressure Assessment Scale",
            "Diabetes Mellitus Underwriting Scale",
            "HbA1c Glycemic Control Scale",
            "Cholesterol and Lipid Profile Scale",
            "Cardiac Risk Assessment Scale",
            "Respiratory Conditions Underwriting Scale",
            "Kidney Function Underwriting Scale",
            "Liver Function Underwriting Scale",
            "Cancer History Underwriting Scale",
            "Neurological Conditions Underwriting Scale",
            "Musculoskeletal Conditions Underwriting Scale",
            "Smoking and Tobacco Usage Scale",
            "Alcohol Consumption Scale",
            "Family Medical History Scale",
            "Occupational Risk Classification Scale",
            "Hazardous Hobbies and Activities Scale",
            "Financial Underwriting Scale",
            "Medical Examination Requirements Scale",
            "Laboratory Investigation Requirements Scale",
            "Previous Insurance History Scale",
            "Adverse Medical History Scale",
            # Referral/outcome scales
            "Postponement Scale",
            "Decline Scale",
            "Medical Referral Scale",
            "Financial Referral Scale",
            "Manual Referral Scale",
        ],
    },
}


def get_db_url() -> str:
    return os.environ.get("DATABASE_URL",
        f"postgresql://{os.environ.get('DB_USER','uw_user')}:"
        f"{os.environ.get('DB_PASSWORD','')}@"
        f"{os.environ.get('DB_HOST','localhost')}:"
        f"{os.environ.get('DB_PORT','5432')}/"
        f"{os.environ.get('DB_NAME','uw_platform')}"
    )


def attach_product_scales():
    conn = psycopg2.connect(get_db_url(), cursor_factory=psycopg2.extras.RealDictCursor)
    conn.autocommit = False
    try:
        cur = conn.cursor()

        # Get tenant ID for Demo Tenant
        cur.execute("SELECT id FROM tenant WHERE tenant_name = 'Demo Tenant'")
        tenant_row = cur.fetchone()
        if not tenant_row:
            print("❌  Demo Tenant not found")
            return
        tenant_id = tenant_row["id"]

        # Get all active products
        cur.execute("SELECT product_code, product_type, category FROM products WHERE is_active = true AND tenant_id = %s::uuid", (tenant_id,))
        products = cur.fetchall()

        if not products:
            print("⚠️  No active products found for Demo Tenant.")
            return

        # Build scale name -> id mapping for this tenant
        cur.execute("SELECT id, name FROM uw_rate_scale WHERE tenant_id = %s::uuid", (tenant_id,))
        scale_map = {row["name"]: row["id"] for row in cur.fetchall()}
        print(f"📋  Found {len(scale_map)} scales for tenant")

        total_attached = 0

        for product in products:
            product_code = product["product_code"]
            product_type = product["product_type"]
            category = product["category"]

            # Determine insurance category from category field
            if category == "Group":
                insurance_category = "GROUP"
            else:
                insurance_category = "INDIVIDUAL"

            scale_map_for_product = PRODUCT_SCALE_MAP.get(product_code, {})
            scale_names = scale_map_for_product.get(insurance_category, [])

            if not scale_names:
                print(f"  ⚠️  {product_code} ({product_type}): No scales mapped for {insurance_category}")
                continue

            attached = 0
            for scale_name in scale_names:
                scale_id = scale_map.get(scale_name)
                if not scale_id:
                    print(f"    ⚠️  Scale '{scale_name}' not found for tenant, skipping")
                    continue

                cur.execute("""
                    INSERT INTO uw_product_scale (id, product_code, scale_id, effective_from, created_by)
                    VALUES (%s::uuid, %s, %s::uuid, CURRENT_DATE, 'seed')
                    ON CONFLICT (product_code, scale_id) DO NOTHING
                """, (str(uuid.uuid4()), product_code, scale_id))

                if cur.rowcount > 0:
                    attached += 1

            total_attached += attached
            print(f"  ✅  {product_code} ({product_type}): Attached {attached} UW scales")

        conn.commit()
        cur.close()
        print(f"\n🎉  Attached {total_attached} product-scale relationships")

    except Exception as exc:
        conn.rollback()
        print(f"❌  Error: {exc}", file=sys.stderr)
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass

    print("🌱  Attaching UW scales to products...")
    attach_product_scales()