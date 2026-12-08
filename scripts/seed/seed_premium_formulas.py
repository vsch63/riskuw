#!/usr/bin/env python3
"""
seed_premium_formulas.py
Seeds premium formulas for all products:
- BASE_PREMIUM: Base premium calculation using rate scales
- SUBSTANDARD_LOADING: Substandard loading (table ratings)
- FLAT_EXTRA: Flat extra premium
- GST: GST calculation
"""

import os
import sys
import uuid

sys.path.insert(0, '/opt/riskuw')

import psycopg2
import psycopg2.extras

# Product to rate scale mapping
PRODUCT_SCALES = {
    "TEST-TERM-20": {
        "base_scale": "9704ae11-4985-4a7d-ba58-302e171a9916",  # Standard Rating Class Factors
        "substandard_scale": "2074997d-4fa8-4920-81b0-6ff06a072a61",  # Substandard Table Rating Factors
        "flat_extra_scale": "76db153d-1e2f-4e45-a39b-11586d98a05f",  # Flat Extra Premium Scale
    },
    "IND-TERM-10": {
        "base_scale": "9704ae11-4985-4a7d-ba58-302e171a9916",
        "substandard_scale": "2074997d-4fa8-4920-81b0-6ff06a072a61",
        "flat_extra_scale": "76db153d-1e2f-4e45-a39b-11586d98a05f",
    },
    "IND-TERM-20": {
        "base_scale": "9704ae11-4985-4a7d-ba58-302e171a9916",
        "substandard_scale": "2074997d-4fa8-4920-81b0-6ff06a072a61",
        "flat_extra_scale": "76db153d-1e2f-4e45-a39b-11586d98a05f",
    },
    "TEST-NEW-001": {
        "base_scale": "9704ae11-4985-4a7d-ba58-302e171a9916",
        "substandard_scale": "2074997d-4fa8-4920-81b0-6ff06a072a61",
        "flat_extra_scale": "76db153d-1e2f-4e45-a39b-11586d98a05f",
    },
    "GRP_LIFE_001": {
        "base_scale": "0c0c9212-6ea8-4258-a569-8efc3cf59412",  # Group Life Premium Rate per 1000
        "substandard_scale": None,  # Group uses experience rating
        "flat_extra_scale": None,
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

def seed_formulas():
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

        created_count = 0

        for product in products:
            product_code = product["product_code"]
            product_type = product["product_type"]

            scales = PRODUCT_SCALES.get(product_code, PRODUCT_SCALES["TEST-TERM-20"])

            # 1. BASE_PREMIUM formula
            formula_id = str(uuid.uuid4())
            cur.execute("""
                INSERT INTO uw_formula
                    (id, tenant_id, product_code, formula_name, description, formula_type,
                     is_active, effective_date, expiry_date, created_by, updated_by)
                VALUES (%s::uuid,%s::uuid,%s,%s,%s,%s,%s,CURRENT_DATE,NULL,'seed','seed')
                ON CONFLICT (id) DO NOTHING
            """, (
                formula_id, tenant_id, product_code,
                f"{product_code} Base Premium",
                f"Base premium calculation for {product_code}",
                "BASE_PREMIUM",
                True,
            ))
            if cur.rowcount > 0:
                created_count += 1
                print(f"  ✅  Created BASE_PREMIUM for {product_code}")

            # Add steps for BASE_PREMIUM
            base_scale = scales["base_scale"]
            if base_scale:
                steps = [
                    (1, "Base rate from scale", "+", 1.0, "RATE_SCALE", None, None, base_scale, None, None, None),
                    (2, "Apply sum assured", "*", 0.001, "SUM_ASSURED", None, None, None, None, None, None),
                ]
                for seq, desc, op, factor, ptype, uval, ulabel, sid, refid, ctx, cond in steps:
                    cur.execute("""
                        INSERT INTO uw_formula_step
                            (id, formula_id, seq_no, description, operator, factor,
                             parameter_type, user_value, user_label, scale_id, reference_table_id, context_key, condition)
                        VALUES (%s::uuid,%s::uuid,%s,%s,%s,%s,%s,%s,%s,%s::uuid,%s::uuid,%s,%s::jsonb)
                        ON CONFLICT (formula_id, seq_no) DO UPDATE SET
                            description = EXCLUDED.description,
                            operator = EXCLUDED.operator,
                            factor = EXCLUDED.factor,
                            parameter_type = EXCLUDED.parameter_type,
                            user_value = EXCLUDED.user_value,
                            user_label = EXCLUDED.user_label,
                            scale_id = EXCLUDED.scale_id,
                            reference_table_id = EXCLUDED.reference_table_id,
                            context_key = EXCLUDED.context_key,
                            condition = EXCLUDED.condition
                    """, (
                        str(uuid.uuid4()), formula_id, seq, desc, op, factor,
                        ptype, uval, ulabel, sid, refid, ctx,
                        psycopg2.extras.Json(cond) if cond else None
                    ))

        # 2. SUBSTANDARD_LOADING formula (shared - no product_code)
        formula_id = str(uuid.uuid4())
        cur.execute("""
            INSERT INTO uw_formula
                (id, tenant_id, product_code, formula_name, description, formula_type,
                 is_active, effective_date, expiry_date, created_by, updated_by)
            VALUES (%s::uuid,%s::uuid,NULL,%s,%s,%s,%s,CURRENT_DATE,NULL,'seed','seed')
            ON CONFLICT (id) DO NOTHING
        """, (
            formula_id, tenant_id,
            "Standard Substandard Loading",
            "Substandard loading calculation using table ratings",
            "SUBSTANDARD_LOADING",
            True,
        ))
        if cur.rowcount > 0:
            created_count += 1
            print(f"  ✅  Created SUBSTANDARD_LOADING (shared)")

        # Add steps for SUBSTANDARD_LOADING
        substandard_scale = "2074997d-4fa8-4920-81b0-6ff06a072a61"  # Substandard Table Rating Factors
        steps = [
            (1, "Table rating factor", "+", 1.0, "RATE_SCALE", None, None, substandard_scale, None, None, None),
            (2, "Apply to base premium", "*", 1.0, "PREVIOUS_RESULT", None, None, None, None, None, None),
        ]
        for seq, desc, op, factor, ptype, uval, ulabel, sid, refid, ctx, cond in steps:
            cur.execute("""
                INSERT INTO uw_formula_step
                    (id, formula_id, seq_no, description, operator, factor,
                     parameter_type, user_value, user_label, scale_id, reference_table_id, context_key, condition)
                VALUES (%s::uuid,%s::uuid,%s,%s,%s,%s,%s,%s,%s,%s::uuid,%s::uuid,%s,%s::jsonb)
                ON CONFLICT (formula_id, seq_no) DO UPDATE SET
                    description = EXCLUDED.description,
                    operator = EXCLUDED.operator,
                    factor = EXCLUDED.factor,
                    parameter_type = EXCLUDED.parameter_type,
                    user_value = EXCLUDED.user_value,
                    user_label = EXCLUDED.user_label,
                    scale_id = EXCLUDED.scale_id,
                    reference_table_id = EXCLUDED.reference_table_id,
                    context_key = EXCLUDED.context_key,
                    condition = EXCLUDED.condition
            """, (
                str(uuid.uuid4()), formula_id, seq, desc, op, factor,
                ptype, uval, ulabel, sid, refid, ctx,
                psycopg2.extras.Json(cond) if cond else None
            ))

        # 3. FLAT_EXTRA formula (shared)
        formula_id = str(uuid.uuid4())
        cur.execute("""
            INSERT INTO uw_formula
                (id, tenant_id, product_code, formula_name, description, formula_type,
                 is_active, effective_date, expiry_date, created_by, updated_by)
            VALUES (%s::uuid,%s::uuid,NULL,%s,%s,%s,%s,CURRENT_DATE,NULL,'seed','seed')
            ON CONFLICT (id) DO NOTHING
        """, (
            formula_id, tenant_id,
            "Flat Extra Premium",
            "Flat extra premium per 1000 sum assured",
            "FLAT_EXTRA",
            True,
        ))
        if cur.rowcount > 0:
            created_count += 1
            print(f"  ✅  Created FLAT_EXTRA (shared)")

        flat_extra_scale = "76db153d-1e2f-4e45-a39b-11586d98a05f"  # Flat Extra Premium Scale
        steps = [
            (1, "Flat extra rate per 1000", "+", 1.0, "RATE_SCALE", None, None, flat_extra_scale, None, None, None),
            (2, "Apply to sum assured", "*", 0.001, "SUM_ASSURED", None, None, None, None, None, None),
        ]
        for seq, desc, op, factor, ptype, uval, ulabel, sid, refid, ctx, cond in steps:
            cur.execute("""
                INSERT INTO uw_formula_step
                    (id, formula_id, seq_no, description, operator, factor,
                     parameter_type, user_value, user_label, scale_id, reference_table_id, context_key, condition)
                VALUES (%s::uuid,%s::uuid,%s,%s,%s,%s,%s,%s,%s,%s::uuid,%s::uuid,%s,%s::jsonb)
                ON CONFLICT (formula_id, seq_no) DO UPDATE SET
                    description = EXCLUDED.description,
                    operator = EXCLUDED.operator,
                    factor = EXCLUDED.factor,
                    parameter_type = EXCLUDED.parameter_type,
                    user_value = EXCLUDED.user_value,
                    user_label = EXCLUDED.user_label,
                    scale_id = EXCLUDED.scale_id,
                    reference_table_id = EXCLUDED.reference_table_id,
                    context_key = EXCLUDED.context_key,
                    condition = EXCLUDED.condition
            """, (
                str(uuid.uuid4()), formula_id, seq, desc, op, factor,
                ptype, uval, ulabel, sid, refid, ctx,
                psycopg2.extras.Json(cond) if cond else None
            ))

        # 4. GST formula (shared)
        formula_id = str(uuid.uuid4())
        cur.execute("""
            INSERT INTO uw_formula
                (id, tenant_id, product_code, formula_name, description, formula_type,
                 is_active, effective_date, expiry_date, created_by, updated_by)
            VALUES (%s::uuid,%s::uuid,NULL,%s,%s,%s,%s,CURRENT_DATE,NULL,'seed','seed')
            ON CONFLICT (id) DO NOTHING
        """, (
            formula_id, tenant_id,
            "GST Calculation",
            "GST on premium (first year vs renewal)",
            "GST",
            True,
        ))
        if cur.rowcount > 0:
            created_count += 1
            print(f"  ✅  Created GST (shared)")

        # GST steps - uses USER_LABEL for first_year/renewal flag
        steps = [
            (1, "Base premium", "+", 1.0, "PREVIOUS_RESULT", None, None, None, None, None, None),
            (2, "GST rate", "*", 1.0, "USER_LABEL", None, "gst_rate", None, None, None, None),
            (3, "Convert to percentage", "*", 0.01, "USER_VALUE", None, None, None, None, None, None),
        ]
        for seq, desc, op, factor, ptype, uval, ulabel, sid, refid, ctx, cond in steps:
            cur.execute("""
                INSERT INTO uw_formula_step
                    (id, formula_id, seq_no, description, operator, factor,
                     parameter_type, user_value, user_label, scale_id, reference_table_id, context_key, condition)
                VALUES (%s::uuid,%s::uuid,%s,%s,%s,%s,%s,%s,%s,%s::uuid,%s::uuid,%s,%s::jsonb)
                ON CONFLICT (formula_id, seq_no) DO UPDATE SET
                    description = EXCLUDED.description,
                    operator = EXCLUDED.operator,
                    factor = EXCLUDED.factor,
                    parameter_type = EXCLUDED.parameter_type,
                    user_value = EXCLUDED.user_value,
                    user_label = EXCLUDED.user_label,
                    scale_id = EXCLUDED.scale_id,
                    reference_table_id = EXCLUDED.reference_table_id,
                    context_key = EXCLUDED.context_key,
                    condition = EXCLUDED.condition
            """, (
                str(uuid.uuid4()), formula_id, seq, desc, op, factor,
                ptype, uval, ulabel, sid, refid, ctx,
                psycopg2.extras.Json(cond) if cond else None
            ))

        conn.commit()
        cur.close()
        print(f"\n🎉  Created {created_count} formula headers with steps")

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

    print("🌱  Seeding premium formulas...")
    seed_formulas()