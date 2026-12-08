#!/usr/bin/env python3
"""
create_premium_formulas.py
Creates premium formulas for all products using actual scale IDs from database.
"""

import os
import sys
import uuid

sys.path.insert(0, '/opt/riskuw')

import psycopg2
import psycopg2.extras


def get_db_url() -> str:
    return os.environ.get("DATABASE_URL",
        f"postgresql://{os.environ.get('DB_USER','uw_user')}:"
        f"{os.environ.get('DB_PASSWORD','')}@"
        f"{os.environ.get('DB_HOST','localhost')}:"
        f"{os.environ.get('DB_PORT','5432')}/"
        f"{os.environ.get('DB_NAME','uw_platform')}"
    )


def create_formulas():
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
        cur.execute("SELECT product_code, product_type FROM products WHERE is_active = true AND tenant_id = %s::uuid", (tenant_id,))
        products = cur.fetchall()

        if not products:
            print("⚠️  No active products found.")
            return

        # Get scale IDs by name
        cur.execute("""
            SELECT id, name FROM uw_rate_scale
            WHERE tenant_id = %s::uuid
            AND name IN (
                'Standard Rating Class Factors',
                'Substandard Table Rating Factors (Table 1-8)',
                'Flat Extra Premium Scale',
                'Group Life Premium Rate per 1000'
            )
        """, (tenant_id,))
        scale_rows = cur.fetchall()
        scale_by_name = {row["name"]: row["id"] for row in scale_rows}

        print(f"📋  Found key scales: {list(scale_by_name.keys())}")

        base_scale_id = scale_by_name.get('Standard Rating Class Factors')
        substandard_scale_id = scale_by_name.get('Substandard Table Rating Factors (Table 1-8)')
        flat_extra_scale_id = scale_by_name.get('Flat Extra Premium Scale')
        group_base_scale_id = scale_by_name.get('Group Life Premium Rate per 1000')

        if not base_scale_id:
            print("⚠️  Standard Rating Class Factors scale not found!")
        if not substandard_scale_id:
            print("⚠️  Substandard Table Rating Factors scale not found!")
        if not flat_extra_scale_id:
            print("⚠️  Flat Extra Premium Scale not found!")
        if not group_base_scale_id:
            print("⚠️  Group Life Premium Rate per 1000 scale not found!")

        created_count = 0

        for product in products:
            product_code = product["product_code"]
            product_type = product["product_type"]

            # Determine which scales to use based on product type
            if product_type.startswith("GROUP") or "GROUP" in product_type.upper():
                # Group product
                if not group_base_scale_id:
                    print(f"  ⚠️  {product_code}: No group base scale, skipping")
                    continue
                base_scale = group_base_scale_id
                substandard_scale = None
                flat_extra_scale = None
            else:
                # Individual product
                if not base_scale_id:
                    print(f"  ⚠️  {product_code}: No base scale, skipping")
                    continue
                base_scale = base_scale_id
                substandard_scale = substandard_scale_id
                flat_extra_scale = flat_extra_scale_id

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
        if substandard_scale_id:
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
            steps = [
                (1, "Table rating factor", "+", 1.0, "RATE_SCALE", None, None, substandard_scale_id, None, None, None),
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
        if flat_extra_scale_id:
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

            steps = [
                (1, "Flat extra rate per 1000", "+", 1.0, "RATE_SCALE", None, None, flat_extra_scale_id, None, None, None),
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

    print("🌱  Creating premium formulas...")
    create_formulas()