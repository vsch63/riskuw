#!/usr/bin/env python3
"""
seed_premium_modal_factors.py
Seeds modal factors for all products.
Modal factors convert annual premium to different payment modes.
"""

import os
import sys

sys.path.insert(0, '/opt/riskuw')

from backend.config import cfg
import psycopg2
import psycopg2.extras

# Modal factors by product type
# Standard industry factors (Indian market)
MODAL_FACTORS = {
    "INDIVIDUAL_TERM": {
        "ANNUAL": 1.0000,
        "HALF_YEARLY": 0.5100,
        "QUARTERLY": 0.2600,
        "MONTHLY": 0.0875,  # Slightly lower for ECS
    },
    "WHOLE_LIFE": {
        "ANNUAL": 1.0000,
        "HALF_YEARLY": 0.5100,
        "QUARTERLY": 0.2600,
        "MONTHLY": 0.0875,
    },
    "ENDOWMENT": {
        "ANNUAL": 1.0000,
        "HALF_YEARLY": 0.5100,
        "QUARTERLY": 0.2600,
        "MONTHLY": 0.0875,
    },
    "ULIP": {
        "ANNUAL": 1.0000,
        "HALF_YEARLY": 0.5100,
        "QUARTERLY": 0.2600,
        "MONTHLY": 0.0875,
    },
    "GROUP_TERM": {
        "ANNUAL": 1.0000,
        "HALF_YEARLY": 0.5100,
        "QUARTERLY": 0.2600,
        "MONTHLY": 0.0875,
    },
    "CREDIT_LIFE": {
        "ANNUAL": 1.0000,
        "HALF_YEARLY": 0.5100,
        "QUARTERLY": 0.2600,
        "MONTHLY": 0.0875,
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

def seed_modal_factors():
    conn = psycopg2.connect(get_db_url(), cursor_factory=psycopg2.extras.RealDictCursor)
    conn.autocommit = False
    try:
        cur = conn.cursor()

        # Get all products with their types
        cur.execute("SELECT product_code, product_type FROM products WHERE is_active = true")
        products = cur.fetchall()

        if not products:
            print("⚠️  No active products found. Skipping modal factor seeding.")
            return

        seeded_count = 0
        for product in products:
            product_code = product["product_code"]
            product_type = product["product_type"]

            # Get modal factors for this product type
            factors = MODAL_FACTORS.get(product_type, MODAL_FACTORS["INDIVIDUAL_TERM"])

            for mode, factor in factors.items():
                cur.execute("""
                    INSERT INTO premium_modal_factor (product_code, mode, factor)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (product_code, mode) DO UPDATE SET factor = EXCLUDED.factor
                """, (product_code, mode, factor))
                seeded_count += 1

            print(f"  ✅  {product_code} ({product_type}): {len(factors)} modal factors")

        conn.commit()
        cur.close()
        print(f"\n🎉  Seeded {seeded_count} modal factor entries for {len(products)} products")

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

    print("🌱  Seeding premium modal factors...")
    seed_modal_factors()