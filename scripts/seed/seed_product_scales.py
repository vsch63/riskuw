#!/usr/bin/env python3
"""
seed_product_scales.py
Attaches UW scales to products via uw_product_scale table.
Maps appropriate UW scales to each product based on insurance category.
"""

import os
import sys
import uuid

sys.path.insert(0, '/opt/riskuw')

import psycopg2
import psycopg2.extras

# Product to UW Scale mapping
# Maps product_code -> list of scale_ids (uw_rate_scale.id)
PRODUCT_SCALE_MAP = {
    "TEST-TERM-20": {
        "INDIVIDUAL": [
            # Core individual life UW scales
            "7546a3eb-ef6e-41df-b4e5-92ab5054d6ff",  # Age-Based Underwriting Debit Scale
            "977ac30d-e5d9-47fe-b48d-559796b287d8",  # Height and Weight Build Chart
            "b2b94eeb-2b0e-4128-88ee-47c17e7ba384",  # BMI Classification Scale
            "a4be8eb1-cba9-4c20-8ee1-baa8a6639012",  # Blood Pressure Assessment Scale
            "f8d5708f-9d2e-4248-aa06-a0e7ee618160",  # Diabetes Mellitus Underwriting Scale
            "33f57840-2970-4c16-9508-9c689c70667e",  # HbA1c Glycemic Control Scale
            "3ab3ea8e-1632-4229-be4b-50a070151b89",  # Cholesterol and Lipid Profile Scale
            "a4b4976b-bc1d-48dd-9633-7bab70d3634d",  # Cardiac Risk Assessment Scale
            "cdcf35b3-ad1d-4431-a3ff-fa09dfea1316",  # Respiratory Conditions Underwriting Scale
            "2a2d2e88-1c68-4eda-a4f9-11fae937f9b3",  # Kidney Function Underwriting Scale
            "fc698533-5a2c-4e87-b4a3-02b6ed8e104e",  # Liver Function Underwriting Scale
            "d12c34c7-fcbb-4521-aa71-f5223d214883",  # Cancer History Underwriting Scale
            "40965b25-887c-4cb5-9160-02de47bc5d0c",  # Neurological Conditions Underwriting Scale
            "38f7e388-28b2-4874-addb-a0839970b94d",  # Musculoskeletal Conditions Underwriting Scale
            "8c00fa7a-2f30-410a-b6cc-58b4799b1a9e",  # Smoking and Tobacco Usage Scale
            "7a1f8f47-faae-4b18-a957-2f139fea048b",  # Alcohol Consumption Scale
            "7db7e498-ad74-4a2d-8faf-efe3682b8cf1",  # Family Medical History Scale
            "2e073d8a-6de1-4952-8787-7ba363f62cf4",  # Occupational Risk Classification Scale
            "c663224c-da5a-4f26-ae7a-0f1baf9e40fd",  # Hazardous Hobbies and Activities Scale
            "ed99d464-22b9-4a82-9f15-0949f5bed0b2",  # Financial Underwriting Scale
            "370cf704-48cc-4eae-9a48-5a04a59341a3",  # Medical Examination Requirements Scale
            "69502416-38de-4579-8b7b-73d1bd754d59",  # Laboratory Investigation Requirements Scale
            "68c1626b-cfe7-4d2b-8de9-6789e25b473e",  # Previous Insurance History Scale
            "414b2f28-9dcc-4c9f-b887-076cef9dd0e7",  # Adverse Medical History Scale
            "1ab626f8-1e99-41bc-af2d-ebf5554ee07f",  # Postponement Scale
            "04734a01-2d46-471b-8158-421aef1dc862",  # Decline Scale
            "299391e6-4743-4ee1-b420-5b98bd87f120",  # Medical Referral Scale
            "c5b5e2c0-5604-49a2-9c28-9a8efa949db7",  # Financial Referral Scale
            "164c5905-d842-4823-b385-bf7c3f5b194e",  # Manual Referral Scale
        ],
    },
    "IND-TERM-10": {
        "INDIVIDUAL": [
            # Same as TEST-TERM-20 - standard individual term
            "7546a3eb-ef6e-41df-b4e5-92ab5054d6ff",
            "977ac30d-e5d9-47fe-b48d-559796b287d8",
            "b2b94eeb-2b0e-4128-88ee-47c17e7ba384",
            "a4be8eb1-cba9-4c20-8ee1-baa8a6639012",
            "f8d5708f-9d2e-4248-aa06-a0e7ee618160",
            "33f57840-2970-4c16-9508-9c689c70667e",
            "3ab3ea8e-1632-4229-be4b-50a070151b89",
            "a4b4976b-bc1d-48dd-9633-7bab70d3634d",
            "cdcf35b3-ad1d-4431-a3ff-fa09dfea1316",
            "2a2d2e88-1c68-4eda-a4f9-11fae937f9b3",
            "fc698533-5a2c-4e87-b4a3-02b6ed8e104e",
            "d12c34c7-fcbb-4521-aa71-f5223d214883",
            "40965b25-887c-4cb5-9160-02de47bc5d0c",
            "38f7e388-28b2-4874-addb-a0839970b94d",
            "8c00fa7a-2f30-410a-b6cc-58b4799b1a9e",
            "7a1f8f47-faae-4b18-a957-2f139fea048b",
            "7db7e498-ad74-4a2d-8faf-efe3682b8cf1",
            "2e073d8a-6de1-4952-8787-7ba363f62cf4",
            "c663224c-da5a-4f26-ae7a-0f1baf9e40fd",
            "ed99d464-22b9-4a82-9f15-0949f5bed0b2",
            "370cf704-48cc-4eae-9a48-5a04a59341a3",
            "69502416-38de-4579-8b7b-73d1bd754d59",
            "68c1626b-cfe7-4d2b-8de9-6789e25b473e",
            "414b2f28-9dcc-4c9f-b887-076cef9dd0e7",
            "1ab626f8-1e99-41bc-af2d-ebf5554ee07f",
            "04734a01-2d46-471b-8158-421aef1dc862",
            "299391e6-4743-4ee1-b420-5b98bd87f120",
            "c5b5e2c0-5604-49a2-9c28-9a8efa949db7",
            "164c5905-d842-4823-b385-bf7c3f5b194e",
        ],
    },
    "IND-TERM-20": {
        "INDIVIDUAL": [
            # Same as TEST-TERM-20
            "7546a3eb-ef6e-41df-b4e5-92ab5054d6ff",
            "977ac30d-e5d9-47fe-b48d-559796b287d8",
            "b2b94eeb-2b0e-4128-88ee-47c17e7ba384",
            "a4be8eb1-cba9-4c20-8ee1-baa8a6639012",
            "f8d5708f-9d2e-4248-aa06-a0e7ee618160",
            "33f57840-2970-4c16-9508-9c689c70667e",
            "3ab3ea8e-1632-4229-be4b-50a070151b89",
            "a4b4976b-bc1d-48dd-9633-7bab70d3634d",
            "cdcf35b3-ad1d-4431-a3ff-fa09dfea1316",
            "2a2d2e88-1c68-4eda-a4f9-11fae937f9b3",
            "fc698533-5a2c-4e87-b4a3-02b6ed8e104e",
            "d12c34c7-fcbb-4521-aa71-f5223d214883",
            "40965b25-887c-4cb5-9160-02de47bc5d0c",
            "38f7e388-28b2-4874-addb-a0839970b94d",
            "8c00fa7a-2f30-410a-b6cc-58b4799b1a9e",
            "7a1f8f47-faae-4b18-a957-2f139fea048b",
            "7db7e498-ad74-4a2d-8faf-efe3682b8cf1",
            "2e073d8a-6de1-4952-8787-7ba363f62cf4",
            "c663224c-da5a-4f26-ae7a-0f1baf9e40fd",
            "ed99d464-22b9-4a82-9f15-0949f5bed0b2",
            "370cf704-48cc-4eae-9a48-5a04a59341a3",
            "69502416-38de-4579-8b7b-73d1bd754d59",
            "68c1626b-cfe7-4d2b-8de9-6789e25b473e",
            "414b2f28-9dcc-4c9f-b887-076cef9dd0e7",
            "1ab626f8-1e99-41bc-af2d-ebf5554ee07f",
            "04734a01-2d46-471b-8158-421aef1dc862",
            "299391e6-4743-4ee1-b420-5b98bd87f120",
            "c5b5e2c0-5604-49a2-9c28-9a8efa949db7",
            "164c5905-d842-4823-b385-bf7c3f5b194e",
        ],
    },
    "TEST-NEW-001": {
        "INDIVIDUAL": [
            # Minimal set for test product
            "7546a3eb-ef6e-41df-b4e5-92ab5054d6ff",  # Age-Based
            "977ac30d-e5d9-47fe-b48d-559796b287d8",  # Build Chart
            "8c00fa7a-2f30-410a-b6cc-58b4799b1a9e",  # Smoking
            "1ab626f8-1e99-41bc-af2d-ebf5554ee07f",  # Postponement
            "04734a01-2d46-471b-8158-421aef1dc862",  # Decline
        ],
    },
    "GRP_LIFE_001": {
        "GROUP": [
            # Group life UW scales
            "588c8e32-beae-4f09-96b2-2c2f7e57c0b8",  # Group Size Experience Rating Scale
            "602660d7-125d-4839-82a7-31359d7d08db",  # Group Age Distribution Scale
            "3a110768-db81-43f5-877e-1aa51e787ce3",  # Group Gender Distribution Scale
            "388e70c2-0ae3-4a7a-a265-ed13cb163c0f",  # Industry Risk Classification Scale
            "b95dd2fd-6101-430c-83ba-b82baa34068a",  # Group Medical Claims Experience Scale
            "93492024-914c-4f43-9eb5-91420d0bf781",  # Group Life Mortality Experience Scale
            "cc0acb0f-74f9-4cf7-a985-9f93ee405c4f",  # Group Disability Incidence Experience Scale
            "d2443ae9-db58-428a-bc7d-13db902c31be",  # Group Participation Requirement Scale
            "c84f8f38-b384-4e11-b81b-52bcd3d663db",  # Employer Contribution Scale
            "52a1aba0-88ec-4e68-b149-0cb636875e12",  # Group Plan Design Richness Scale
            "fff69bd5-0836-43e3-800a-c54203e1e970",  # Group Geographic Risk Scale
            "0bea6d42-1033-44f3-97f5-33b113f26c58",  # Group Medical Underwriting Requirements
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

def seed_product_scales():
    conn = psycopg2.connect(get_db_url(), cursor_factory=psycopg2.extras.RealDictCursor)
    conn.autocommit = False
    try:
        cur = conn.cursor()

        # Get tenant ID
        cur.execute("SELECT id FROM tenant WHERE tenant_name = 'Demo Tenant'")
        tenant_row = cur.fetchone()
        if not tenant_row:
            print("❌  Demo Tenant not found")
            return
        tenant_id = tenant_row["id"]

        # Get all active products
        cur.execute("SELECT product_code, product_type FROM products WHERE is_active = true")
        products = cur.fetchall()

        if not products:
            print("⚠️  No active products found.")
            return

        total_attached = 0

        for product in products:
            product_code = product["product_code"]
            product_type = product["product_type"]

            # Determine insurance category from product type
            if product_type.startswith("GROUP"):
                insurance_category = "GROUP"
            elif product_type.startswith("CREDIT"):
                insurance_category = "CREDIT_LIFE"
            else:
                insurance_category = "INDIVIDUAL"

            scale_map = PRODUCT_SCALE_MAP.get(product_code, {})
            scale_ids = scale_map.get(insurance_category, [])

            if not scale_ids:
                print(f"  ⚠️  {product_code} ({product_type}): No scales mapped for {insurance_category}")
                continue

            attached = 0
            for scale_id in scale_ids:
                # Verify scale exists and belongs to tenant
                cur.execute(
                    "SELECT id FROM uw_rate_scale WHERE id = %s::uuid AND tenant_id = %s::uuid",
                    (scale_id, tenant_id)
                )
                if not cur.fetchone():
                    print(f"    ⚠️  Scale {scale_id} not found for tenant, skipping")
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

    print("🌱  Seeding product-scale attachments...")
    seed_product_scales()