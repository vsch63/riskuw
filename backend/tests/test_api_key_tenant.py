"""
backend/tests/test_api_key_tenant.py
──────────────────────────────────────
API key authentication with tenant scoping (TC-API-001 … TC-API-003).

Guards that API key authentication correctly sets PostgreSQL session variables
(app.current_tenant_id, app.current_user_roles) so RLS policies enforce
tenant isolation for API key authenticated requests.

Note: The test database uses a superuser (uw_user) which bypasses RLS.
Cross-tenant isolation via RLS is tested in test_tenant_isolation.py using
application-level filtering. This test verifies session variables are set
correctly for API key authentication.
"""
from __future__ import annotations

import os
import uuid

import bcrypt
import psycopg2
import psycopg2.extras
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api_key_auth import FlexibleAuth, generate_key
from database import get_conn, release_conn
from middleware.tenant_context import TenantContextMiddleware

TENANT_A_CODE = "TAPI-A"
TENANT_B_CODE = "TAPI-B"
ADMIN_A = "tapi_admin_a"
ADMIN_B = "tapi_admin_b"
PASSWORD = "TapiPass123!"


def _db():
    """Direct psycopg2 connection to the same DB the app is pointed at."""
    conn = psycopg2.connect(
        os.environ["DATABASE_URL"],
        cursor_factory=psycopg2.extras.RealDictCursor,
    )
    conn.autocommit = False
    return conn


def _seed_tenant_admin(tenant_code: str, username: str) -> str:
    """Create a tenant + admin user (idempotent). Returns tenant_id as str."""
    conn = _db()
    try:
        cur = conn.cursor()

        cur.execute("SELECT id::text AS id FROM tenant WHERE tenant_code=%s", (tenant_code,))
        row = cur.fetchone()
        if row:
            tenant_id = row["id"]
        else:
            cur.execute("""
                INSERT INTO tenant
                    (tenant_code, tenant_name, status, plan_tier, contact_email,
                     company_type, max_users, max_decisions_per_month,
                     api_enabled, timezone, date_format, created_by)
                VALUES (%s, %s, 'ACTIVE', 'STANDARD', %s, 'INSURER',
                        25, 10000, true, 'Asia/Kolkata', 'DD-MM-YYYY', 'system')
                RETURNING id::text AS id
            """, (tenant_code, f"Tenant {tenant_code}", f"{tenant_code}@test.local"))
            tenant_id = cur.fetchone()["id"]

        cur.execute(
            "SELECT 1 FROM uw_user WHERE username=%s AND is_deleted=false",
            (username,),
        )
        if not cur.fetchone():
            cur.execute("""
                INSERT INTO uw_user
                    (id, username, email, hashed_password, full_name, role,
                     is_active, is_deleted, tenant_id, created_by, updated_by, version)
                VALUES (%s, %s, %s, %s, %s, 'admin', true, false, %s::uuid,
                        'system', 'system', 1)
            """, (
                str(uuid.uuid4()), username, f"{username}@test.local",
                bcrypt.hashpw(PASSWORD.encode(), bcrypt.gensalt(rounds=4)).decode(),
                f"Admin {tenant_code}", tenant_id,
            ))

        conn.commit()
        cur.close()
        return tenant_id
    finally:
        conn.close()


def _create_product(conn, tenant_id: str, product_code: str) -> None:
    """Create a product for the tenant (idempotent)."""
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO products (tenant_id, product_code, product_name, product_type, category,
                              uw_method, min_age, max_age, min_face_amount, max_face_amount,
                              is_guaranteed_issue, is_active, effective_date)
        VALUES (%s::uuid, %s, %s, 'individual', 'Term Life',
                'Full UW', 18, 65, 500000, 50000000, false, true, now())
        ON CONFLICT (tenant_id, product_code) DO NOTHING
    """, (tenant_id, product_code, f"Test Product {product_code}"))
    conn.commit()
    cur.close()


def _create_api_key(conn, tenant_id: str, environment: str = "live") -> tuple[str, str]:
    """Create an API key directly in DB. Returns (plaintext_key, key_hash)."""
    plaintext, key_hash, key_prefix = generate_key(environment)
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO api_keys (tenant_id, key_hash, key_prefix, name, environment, is_active, created_by)
        VALUES (%s::uuid, %s, %s, %s, %s, true, 'test')
        RETURNING id
    """, (tenant_id, key_hash, key_prefix, f"Test Key {environment}", environment))
    conn.commit()
    cur.close()
    return plaintext, key_hash


@pytest.fixture(scope="module")
def api_tenants():
    """Tenant A + B admin credentials, seeded once for the whole module."""
    a = _seed_tenant_admin(TENANT_A_CODE, ADMIN_A)
    b = _seed_tenant_admin(TENANT_B_CODE, ADMIN_B)

    # Create products for each tenant
    conn = _db()
    try:
        _create_product(conn, a, "API-TERM-20")
        _create_product(conn, b, "API-TERM-20")
    finally:
        conn.close()

    return {"a": a, "b": b}


def _login(client, username: str) -> dict:
    resp = client.post("/auth/login", json={"username": username, "password": PASSWORD})
    assert resp.status_code == 200, f"login failed: {resp.text}"
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


# ── Test-specific FastAPI app with FlexibleAuth endpoint ─────────────────────

def _create_test_app():
    """Create a test app with a simple endpoint that uses FlexibleAuth."""
    app = FastAPI()
    app.add_middleware(TenantContextMiddleware)

    # Include auth router for login endpoint
    from routers.auth import router as auth_router
    app.include_router(auth_router)

    @app.get("/test/session-vars")
    def test_session_vars(current: FlexibleAuth):
        """Endpoint that returns the current PostgreSQL session variables."""
        conn = get_conn()
        try:
            cur = conn.cursor()
            cur.execute("SELECT current_setting('app.current_tenant_id') AS tenant_id")
            tenant_row = cur.fetchone()
            cur.execute("SELECT current_setting('app.current_user_roles') AS roles")
            roles_row = cur.fetchone()
            cur.close()
            return {
                "current_tenant_id": tenant_row["tenant_id"] if tenant_row else None,
                "current_user_roles": roles_row["roles"] if roles_row else None,
                "auth_tenant_id": current.tenant_id,
                "auth_role": current.role,
                "auth_method": current.auth_method,
            }
        finally:
            release_conn(conn)

    return app


@pytest.fixture(scope="module")
def test_app_client(api_tenants):
    """Test client for the test app with FlexibleAuth endpoints."""
    app = _create_test_app()
    with TestClient(app) as client:
        yield client


class TestApiKeySessionVariables:
    """Test that API key authentication sets correct session variables."""

    def test_api_key_session_variables_set(self, api_tenants, test_app_client):
        """TC-API-001: API key authentication sets correct session variables."""
        ta = api_tenants["a"]

        # Create API key for tenant A
        conn = _db()
        try:
            key_a, _ = _create_api_key(conn, ta)
        finally:
            conn.close()

        # Check session variables via test endpoint
        r = test_app_client.get("/test/session-vars", headers={"X-API-Key": key_a})
        assert r.status_code == 200, f"Session vars check failed: {r.text}"
        data = r.json()

        # Verify session variables are set correctly
        assert data["current_tenant_id"] == ta, \
            f"Expected current_tenant_id {ta}, got {data['current_tenant_id']}"
        assert data["current_user_roles"] == '["api_client"]', \
            f"Expected roles ['api_client'], got {data['current_user_roles']}"
        assert data["auth_tenant_id"] == ta
        assert data["auth_role"] == "api_client"
        assert data["auth_method"] == "api_key"

    def test_api_key_tenant_isolation_session_vars(self, api_tenants, test_app_client):
        """TC-API-003: Different API keys get different session variables."""
        ta, tb = api_tenants["a"], api_tenants["b"]

        # Create API keys for both tenants
        conn = _db()
        try:
            key_a, _ = _create_api_key(conn, ta)
            key_b, _ = _create_api_key(conn, tb)
        finally:
            conn.close()

        # Tenant A's API key
        r = test_app_client.get("/test/session-vars", headers={"X-API-Key": key_a})
        assert r.status_code == 200
        data_a = r.json()
        assert data_a["current_tenant_id"] == ta
        assert data_a["auth_method"] == "api_key"

        # Tenant B's API key
        r = test_app_client.get("/test/session-vars", headers={"X-API-Key": key_b})
        assert r.status_code == 200
        data_b = r.json()
        assert data_b["current_tenant_id"] == tb
        assert data_b["auth_method"] == "api_key"

        # Verify they get different tenant_ids
        assert data_a["current_tenant_id"] != data_b["current_tenant_id"], \
            "Different API keys should get different tenant_ids in session variables"

    def test_flexible_auth_with_jwt_still_works(self, api_tenants, test_app_client):
        """TC-API-002: FlexibleAuth should still work with JWT (no regression)."""
        ha = _login(test_app_client, ADMIN_A)
        ta = api_tenants["a"]

        # Check session variables via test endpoint with JWT
        r = test_app_client.get("/test/session-vars", headers=ha)
        assert r.status_code == 200, f"JWT session vars check failed: {r.text}"
        data = r.json()

        # Verify session variables are set correctly for JWT
        assert data["current_tenant_id"] == ta, \
            f"Expected current_tenant_id {ta}, got {data['current_tenant_id']}"
        assert data["auth_tenant_id"] == ta
        # JWT role should be the user's actual role (admin)
        assert data["auth_role"] == "admin"
        assert data["auth_method"] == "jwt"


class TestApiKeyAuthentication:
    """Test that API key authentication works correctly."""

    def test_invalid_api_key_rejected(self, test_app_client):
        """Invalid API key should be rejected."""
        r = test_app_client.get("/test/session-vars", headers={"X-API-Key": "ruw_live_invalid"})
        assert r.status_code == 401

    def test_missing_api_key_rejected(self, test_app_client):
        """Missing API key should be rejected."""
        r = test_app_client.get("/test/session-vars")
        assert r.status_code == 401

    def test_api_key_from_different_tenant_gets_correct_context(self, api_tenants, test_app_client):
        """API key from tenant A gets tenant A's context, not tenant B's."""
        ta, tb = api_tenants["a"], api_tenants["b"]

        conn = _db()
        try:
            key_a, _ = _create_api_key(conn, ta)
            key_b, _ = _create_api_key(conn, tb)
        finally:
            conn.close()

        # Each API key should get its own tenant's context
        r = test_app_client.get("/test/session-vars", headers={"X-API-Key": key_a})
        assert r.status_code == 200
        assert r.json()["current_tenant_id"] == ta

        r = test_app_client.get("/test/session-vars", headers={"X-API-Key": key_b})
        assert r.status_code == 200
        assert r.json()["current_tenant_id"] == tb