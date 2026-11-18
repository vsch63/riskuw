"""
scripts/ci/seed_test_db.py
──────────────────────────
Deterministic, idempotent seed for a test database: creates the CI tenant
(if absent) and the admin user the pytest suite expects
(username=admin / password=TestPass123! — matches backend/tests/conftest.py).

Also seeds SAR configuration tables (uw_risk_group, uw_benefit_master,
uw_formula, uw_formula_step) and products needed by integration tests.

Usage (after migrations have been applied):
    DATABASE_URL=postgresql://user:pass@host:port/dbname
        python3 scripts/ci/seed_test_db.py

Safe to re-run — existing rows are left untouched.
"""
from __future__ import annotations

import os
import sys
import uuid

import bcrypt
import psycopg2
import psycopg2.extras

TENANT_CODE = "CITEST"
TENANT_NAME = "CI Test Tenant"
ADMIN_USERNAME = "admin"
ADMIN_EMAIL = "admin@ci.local"
ADMIN_PASSWORD = "TestPass123!"  # test-only credential; not used in prod

DEMO_TENANT_ID = "00000000-0000-0000-0000-000000000001"


def get_db_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if url:
        return url
    host = os.environ.get("DB_HOST", "localhost")
    port = os.environ.get("DB_PORT", "5433")
    name = os.environ.get("DB_NAME", "riskuw_test")
    user = os.environ.get("DB_USER", "uw_user")
    pwd = os.environ.get("DB_PASSWORD", "")
    return f"postgresql://{user}:{pwd}@{host}:{port}/{name}"


def seed() -> None:
    conn = psycopg2.connect(get_db_url(), cursor_factory=psycopg2.extras.RealDictCursor)
    conn.autocommit = False
    try:
        cur = conn.cursor()

        # Tenant
        cur.execute("SELECT id FROM tenant WHERE tenant_code = %s", (TENANT_CODE,))
        row = cur.fetchone()
        if row:
            tenant_id = row["id"]
            print(f"→ tenant {TENANT_CODE} exists ({tenant_id})")
        else:
            cur.execute("""
                INSERT INTO tenant (tenant_code, tenant_name, status, plan_tier,
                                    contact_email, company_type, max_users,
                                    max_decisions_per_month, api_enabled,
                                    timezone, date_format, created_by)
                VALUES (%s, %s, 'ACTIVE', 'STANDARD', %s, 'INSURER',
                        25, 10000, true, 'Asia/Kolkata', 'DD-MM-YYYY', 'system')
                RETURNING id
            """, (TENANT_CODE, TENANT_NAME, ADMIN_EMAIL))
            tenant_id = cur.fetchone()["id"]
            print(f"→ created tenant {TENANT_CODE} ({tenant_id})")

        # Admin user (only if absent — do not clobber an existing password)
        cur.execute("SELECT id FROM uw_user WHERE username = %s", (ADMIN_USERNAME,))
        if cur.fetchone():
            print(f"→ user {ADMIN_USERNAME} exists")
        else:
            cur.execute("""
                INSERT INTO uw_user (id, username, email, hashed_password, full_name,
                                     role, is_active, is_deleted, tenant_id,
                                     created_by, updated_by, version)
                VALUES (%s, %s, %s, %s, 'CI Admin', 'admin', true, false, %s,
                        'system', 'system', 1)
            """, (str(uuid.uuid4()), ADMIN_USERNAME, ADMIN_EMAIL,
                   bcrypt.hashpw(ADMIN_PASSWORD.encode(), bcrypt.gensalt(rounds=12)).decode(),
                   tenant_id))
            print(f"→ created user {ADMIN_USERNAME}")

        # Ensure dual-term columns exist (for benefit_term_yrs / premium_term_yrs)
        cur.execute("""
            ALTER TABLE application ADD COLUMN IF NOT EXISTS benefit_term_yrs INTEGER;
            ALTER TABLE application ADD COLUMN IF NOT EXISTS premium_term_yrs INTEGER;
            ALTER TABLE uw_case ADD COLUMN IF NOT EXISTS benefit_term_yrs INTEGER;
            ALTER TABLE uw_case ADD COLUMN IF NOT EXISTS premium_term_yrs INTEGER;
        """)
        print("→ ensured dual-term columns exist")

        # Get the CITEST tenant ID
        cur.execute("SELECT id FROM tenant WHERE tenant_code = %s", (TENANT_CODE,))
        citest_tenant_id = cur.fetchone()["id"]
        print(f"→ CITEST tenant ID: {citest_tenant_id}")

        # ── Seed SAR configuration tables (for demo tenant) ────────────────
        # These are needed by integration tests that evaluate proposals

        # 1. uw_risk_group (standard risk groups) - seed for both tenants
        for t_id in [DEMO_TENANT_ID, str(citest_tenant_id)]:
            cur.execute("""
                INSERT INTO uw_risk_group (tenant_id, group_code, group_name, description, aggregation_method, created_by, updated_by)
                SELECT %s::uuid, v.code, v.name, v.descr, v.method, 'system', 'system'
                FROM (VALUES
                    ('LIFE',     'Life Risk',     'Mortality risk — term, whole life, endowment',       'SUM'),
                    ('ACCIDENT', 'Accident Risk', 'Accidental death / permanent disablement',            'MAXIMUM'),
                    ('HEALTH',   'Health Risk',   'Critical illness, hospital, medical',                 'SUM'),
                    ('SAVINGS',  'Savings Risk',  'Endowment / ULIP / pure-savings accumulation',        'SUM'),
                    ('CUSTOM',   'Custom Group',  'Carrier-defined actuarial aggregation bucket',        'SUM')
                ) AS v(code, name, descr, method)
                WHERE NOT EXISTS (SELECT 1 FROM uw_risk_group rg
                                  WHERE rg.group_code = v.code AND rg.tenant_id = %s::uuid)
            """, (t_id, t_id))
        print("→ seeded uw_risk_group for DEMO and CITEST tenants")

        # 2. uw_exposure_group - seed for both tenants
        for t_id in [DEMO_TENANT_ID, str(citest_tenant_id)]:
            cur.execute("""
                INSERT INTO uw_exposure_group (tenant_id, exposure_code, exposure_name, description, created_by, updated_by)
                SELECT %s::uuid, v.code, v.name, v.descr, 'system', 'system'
                FROM (VALUES
                    ('FREE_COVER',      'Free Cover',      'Cover provided without medical underwriting'),
                    ('EXCESS_COVER',    'Excess Cover',    'Cover above free cover limit'),
                    ('EMPLOYER_BASE',   'Employer Base',   'Employer-paid base benefit'),
                    ('VOLUNTARY_TOPUP', 'Voluntary Top-Up','Member-paid voluntary cover'),
                    ('INDIVIDUAL',      'Individual',      'Individual-policy exposure'),
                    ('OPTIONAL_RIDER',  'Optional Rider',  'Optional add-on rider benefit')
                ) AS v(code, name, descr)
                WHERE NOT EXISTS (SELECT 1 FROM uw_exposure_group eg
                                  WHERE eg.exposure_code = v.code AND eg.tenant_id = %s::uuid)
            """, (t_id, t_id))
        print("→ seeded uw_exposure_group for DEMO and CITEST tenants")

        # 3. Products (tenant-scoped) - seed for both tenants
        # Note: products PK is product_code (not tenant-scoped), so use different codes per tenant
        demo_products = [
            ('IND-TERM-20', 'IndiaFirst Term 20',    'individual', 'Term Life',     'Full UW',    18, 65, 500000,   50000000, False),
            ('IND-TERM-30', 'IndiaFirst Term 30',    'individual', 'Term Life',     'Full UW',    18, 55, 500000,   50000000, False),
            ('BSLI-END-10', 'BSLI Endowment 10yr',   'individual', 'Endowment',     'Simplified', 18, 65, 100000,   10000000, False),
            ('IND-UL-100',  'IndiaFirst UL 100',     'individual', 'Universal Life','Full UW',    18, 70, 500000,   100000000,False),
            ('IND-GI-FE',   'IndiaFirst Final Exp.', 'individual', 'Final Expense', 'Guaranteed', 45, 80, 50000,    500000,   True),
        ]
        citest_products = [
            ('CITEST-TERM-20', 'CI Test Term 20',    'individual', 'Term Life',     'Full UW',    18, 65, 500000,   50000000, False),
            ('CITEST-TERM-30', 'CI Test Term 30',    'individual', 'Term Life',     'Full UW',    18, 55, 500000,   50000000, False),
            ('CITEST-END-10',  'CI Test Endowment 10yr','individual', 'Endowment',     'Simplified', 18, 65, 100000,   10000000, False),
            ('CITEST-UL-100',  'CI Test UL 100',     'individual', 'Universal Life','Full UW',    18, 70, 500000,   100000000,False),
            ('CITEST-GI-FE',   'CI Test Final Exp.', 'individual', 'Final Expense', 'Guaranteed', 45, 80, 50000,    500000,   True),
        ]

        for t_id, products_data in [(DEMO_TENANT_ID, demo_products), (str(citest_tenant_id), citest_products)]:
            placeholders = ",".join(["%s"] * len(products_data))
            # Build dynamic VALUES clause
            values_sql = ",\n                    ".join([f"('{p[0]}', '{p[1]}', '{p[2]}', '{p[3]}', '{p[4]}', {p[5]}, {p[6]}, {p[7]}, {p[8]}, {p[9]})" for p in products_data])
            cur.execute(f"""
                INSERT INTO products (tenant_id, product_code, product_name, product_type, category,
                                      uw_method, min_age, max_age, min_face_amount, max_face_amount,
                                      is_guaranteed_issue, is_active, effective_date)
                SELECT %s::uuid, v.code, v.name, v.type, v.cat, v.uw, v.min_age, v.max_age, v.min_face, v.max_face,
                       v.is_gi, true, now()
                FROM (VALUES
                    {values_sql}
                ) AS v(code, name, type, cat, uw, min_age, max_age, min_face, max_face, is_gi)
                WHERE NOT EXISTS (SELECT 1 FROM products p
                                  WHERE p.product_code = v.code AND p.tenant_id = %s::uuid)
            """, (t_id, t_id))
        print("→ seeded products for DEMO and CITEST tenants")

        # 4. uw_benefit_master (base benefits from products) — both tenants
        for t_id in [DEMO_TENANT_ID, str(citest_tenant_id)]:
            cur.execute("""
                INSERT INTO uw_benefit_master (
                    tenant_id, benefit_code, benefit_type, risk_type, uw_exposure_group, risk_group,
                    premium_payer, underwriting_required, include_in_sar, sar_formula, sar_percentage,
                    sar_expression, processing_sequence, is_active, effective_date, expiry_date,
                    created_by, updated_by
                )
                SELECT
                    %s::uuid,
                    p.product_code,
                    'BASE',
                    CASE
                        WHEN p.product_code ILIKE '%%ENDOW%%' OR p.product_code ILIKE '%%ULIP%%' OR p.product_code ILIKE '%%SAV%%' THEN 'SAVINGS'
                        WHEN p.product_code ILIKE '%%CI%%'    OR p.product_code ILIKE '%%CRITICAL%%' OR p.product_code ILIKE '%%HEALTH%%' OR p.product_code ILIKE '%%HOSP%%' THEN 'HEALTH'
                        WHEN p.product_code ILIKE '%%PA%%'    OR p.product_code ILIKE '%%ACCIDENT%%' OR p.product_code ILIKE '%%ADB%%' THEN 'ACCIDENT'
                        ELSE 'MORTALITY'
                    END,
                    CASE WHEN p.is_guaranteed_issue THEN 'OPTIONAL_RIDER' ELSE 'INDIVIDUAL' END,
                    CASE
                        WHEN p.product_code ILIKE '%%ENDOW%%' OR p.product_code ILIKE '%%ULIP%%' OR p.product_code ILIKE '%%SAV%%' THEN 'SAVINGS'
                        WHEN p.product_code ILIKE '%%PA%%'    OR p.product_code ILIKE '%%ACCIDENT%%' OR p.product_code ILIKE '%%ADB%%' THEN 'ACCIDENT'
                        WHEN p.product_code ILIKE '%%CI%%'    OR p.product_code ILIKE '%%CRITICAL%%' OR p.product_code ILIKE '%%HEALTH%%' THEN 'HEALTH'
                        ELSE 'LIFE'
                    END,
                    'EMPLOYEE',
                    true,
                    true,
                    CASE WHEN p.product_code ILIKE '%%ENDOW%%' OR p.product_code ILIKE '%%ULIP%%' THEN 'MORTALITY_PORTION' ELSE 'FACE_AMOUNT' END,
                    NULL,
                    NULL,
                    10,
                    p.is_active,
                    p.effective_date,
                    p.expire_date,
                    'system',
                    'system'
                FROM products p
                WHERE p.tenant_id = %s::uuid AND p.is_active = true
                ON CONFLICT (tenant_id, benefit_code, version) DO NOTHING
            """, (t_id, t_id))
        print("→ seeded uw_benefit_master for DEMO and CITEST tenants")

        # 5. uw_benefit_group_map (map benefits to risk groups) — both tenants
        for t_id in [DEMO_TENANT_ID, str(citest_tenant_id)]:
            cur.execute("""
                INSERT INTO uw_benefit_group_map (benefit_id, risk_group_id, weight_pct, priority, is_active)
                SELECT bm.id, rg.id, 100.00, 100, true
                FROM uw_benefit_master bm
                JOIN uw_risk_group rg
                  ON rg.group_code = bm.risk_group AND rg.tenant_id = bm.tenant_id
                WHERE bm.tenant_id = %s::uuid
                  AND bm.risk_group IS NOT NULL
                  AND NOT EXISTS (SELECT 1 FROM uw_benefit_group_map m
                                  WHERE m.benefit_id = bm.id AND m.risk_group_id = rg.id)
            """, (t_id,))
        print("→ seeded uw_benefit_group_map for DEMO and CITEST tenants")

        # 6. uw_formula — both tenants
        for t_id in [DEMO_TENANT_ID, str(citest_tenant_id)]:
            cur.execute("""
                INSERT INTO uw_formula (tenant_id, formula_name, formula_type, product_code, is_active, effective_date, version, created_by, updated_by)
                SELECT %s::uuid, 'FCL-FLAT', 'FCL', NULL, true, now(), 1, 'system', 'system'
                WHERE NOT EXISTS (SELECT 1 FROM uw_formula WHERE formula_name = 'FCL-FLAT' AND tenant_id = %s::uuid)
            """, (t_id, t_id))
        print("→ seeded uw_formula for DEMO and CITEST tenants")

        # 7. ri_reinsurer — both tenants
        for t_id in [DEMO_TENANT_ID, str(citest_tenant_id)]:
            cur.execute("""
                INSERT INTO ri_reinsurer (tenant_id, reinsurer_code, reinsurer_name, treaty_type,
                                          retention_limit, product_codes, currency, is_active)
                SELECT %s::uuid, v.code, v.name, v.treaty, v.retention, v.products, v.currency, true
                FROM (VALUES
                    ('RI-001', 'Munich Re India', 'QUOTA_SHARE', 5000000, ARRAY['IND-TERM-20', 'IND-TERM-30'], 'INR'),
                    ('RI-002', 'Swiss Re India', 'SURPLUS', 10000000, ARRAY['IND-UL-100'], 'INR')
                ) AS v(code, name, treaty, retention, products, currency)
                WHERE NOT EXISTS (SELECT 1 FROM ri_reinsurer r
                                  WHERE r.reinsurer_code = v.code AND r.tenant_id = %s::uuid)
            """, (t_id, t_id))
        print("→ seeded ri_reinsurer for DEMO and CITEST tenants")

        # 8. Seed consent policy version for CITEST tenant
        cur.execute("""
            INSERT INTO consent_policy_version (tenant_id, version, title, content, purposes, effective_from, is_active, created_by)
            SELECT %s::uuid, '1.0', 'Privacy Policy v1.0', 'Standard privacy policy content', ARRAY['UNDERWRITING', 'CLAIMS', 'REGULATORY', 'MARKETING', 'ANALYTICS', 'THIRD_PARTY', 'PROFILING'], CURRENT_DATE, true, 'system'
            WHERE NOT EXISTS (SELECT 1 FROM consent_policy_version WHERE tenant_id = %s::uuid AND version = '1.0')
        """, (citest_tenant_id, citest_tenant_id))
        print("→ seeded consent_policy_version for CITEST tenant")

        conn.commit()
        print("✅ seed complete")
    finally:
        conn.close()


if __name__ == "__main__":
    try:
        seed()
    except Exception as e:  # noqa: BLE001
        print(f"❌ seed failed: {e}", file=sys.stderr)
        sys.exit(1)