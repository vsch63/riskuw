#!/usr/bin/env python3
"""
seed_premium_gst_config.py
Seeds GST configuration for all products.
Indian GST rates: 18% first year, 5% renewal for life insurance.
"""

import os
import sys

sys.path.insert(0, '/opt/riskuw')

from backend.config import cfg
import psycopg2
import psycopg2.extras

# GST configuration by product type
# Standard Indian GST rates for life insurance
GST_CONFIG = {
    "INDIVIDUAL_TERM": {
        "first_year_rate": 18.0,
        "renewal_rate": 5.0,
    },
    "WHOLE_LIFE": {
        "first_year_rate": 18.0,
        "renewal_rate": 5.0,
    },
    "ENDOWMENT": {
        "first_year_rate": 18.0,
        "renewal_rate": 5.0,
    },
    "ULIP": {
        "first_year_rate": 18.0,
        "renewal_rate": 5.0,
    },
    "GROUP_TERM": {
        "first_year_rate": 18.0,
        "renewal_rate": 5.0,
    },
    "CREDIT_LIFE": {
        "first_year_rate": 18.0,
        "renewal_rate": 5.0,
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

def seed_gst_config():
    conn = psycopg2.connect(get_db_url(), cursor_factory=psycopg2.extras.RealDictCursor)
    conn.autocommit = False
    try:
        cur = conn.cursor()

        # Get all products with their types
        cur.execute("SELECT product_code, product_type FROM products WHERE is_active = true")
        products = cur.fetchall()

        if not products:
            print("⚠️  No active products found. Skipping GST config seeding.")
            return

        seeded_count = 0
        for product in products:
            product_code = product["product_code"]
            product_type = product["product_type"]

            # Get GST config for this product type
            config = GST_CONFIG.get(product_type, GST_CONFIG["INDIVIDUAL_TERM"])

            cur.execute("""
                INSERT INTO premium_gst_config (product_code, first_year_rate, renewal_rate, is_active)
                VALUES (%s, %s, %s, true)
                ON CONFLICT (product_code) DO UPDATE SET
                    first_year_rate = EXCLUDED.first_year_rate,
                    renewal_rate = EXCLUDED.renewal_rate,
                    is_active = EXCLUDED.is_active
            """, (product_code, config["first_year_rate"], config["renewal_rate"]))
            seeded_count += 1

            print(f"  ✅  {product_code} ({product_type}): First Year={config['first_year_rate']}%, Renewal={config['renewal_rate']}%")

        conn.commit()
        cur.close()
        print(f"\n🎉  Seeded GST config for {seeded_count} products")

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

    print("🌱  Seeding premium GST configuration...")
    seed_gst_config()