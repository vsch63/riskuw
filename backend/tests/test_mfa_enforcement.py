"""
backend/tests/test_mfa_enforcement.py
──────────────────────────────────────
MFA enforcement switch (MFA_ENFORCED flag) and TOTP enrollment flow.

With the flag OFF (dev default): privileged roles login without MFA (regression).
With the flag ON:  privileged roles without MFA must enroll; viewers are exempt.

Run via: make ci-test (or pytest tests/test_mfa_enforcement.py)
"""
from __future__ import annotations

import os
from decimal import Decimal
from unittest import mock

import pyotp
import pytest

from backend.config import cfg
from backend.middleware import rate_limit as rl
import database
import bcrypt


# ── Helpers ────────────────────────────────────────────────────────────────────

ADMIN_USER = os.environ.get("TEST_USERNAME", "admin")
ADMIN_PASS = os.environ.get("TEST_PASSWORD", "TestPass123!")

# Dedicated MFA test user to avoid polluting admin user state
MFA_TEST_USER = "mfa_test_user"
MFA_TEST_PASS = "MfaTest123!"


@pytest.fixture(scope="session", autouse=True)
def _ensure_mfa_test_user():
    """Create a dedicated MFA test user if not exists."""
    conn = database.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM uw_user WHERE username = %s", (MFA_TEST_USER,))
            if not cur.fetchone():
                cur.execute("""
                    INSERT INTO uw_user (id, username, email, hashed_password, role, tenant_id, is_active, is_deleted, version, created_by, updated_by)
                    VALUES (gen_random_uuid(), %s, %s, %s, 'underwriter',
                            (SELECT id FROM tenant WHERE tenant_code = 'CITEST'),
                            true, false, 1, 'system', 'system')
                """, (MFA_TEST_USER, f"{MFA_TEST_USER}@test.com", bcrypt.hashpw(MFA_TEST_PASS.encode(), bcrypt.gensalt(rounds=12)).decode()))
                conn.commit()
    finally:
        database.release_conn(conn)


@pytest.fixture(autouse=True)
def _clean_mfa_state():
    """Ensure MFA test user has no MFA enabled before each test."""
    conn = database.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("UPDATE mfa_config SET is_enabled = false, is_verified = false WHERE username = %s", (MFA_TEST_USER,))
            cur.execute("DELETE FROM login_attempts WHERE username = %s", (MFA_TEST_USER,))
        conn.commit()
    finally:
        database.release_conn(conn)
    yield
    # Also clean up after test
    conn = database.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("UPDATE mfa_config SET is_enabled = false, is_verified = false WHERE username = %s", (MFA_TEST_USER,))
            cur.execute("DELETE FROM login_attempts WHERE username = %s", (MFA_TEST_USER,))
        conn.commit()
    finally:
        database.release_conn(conn)


@pytest.fixture(autouse=True)
def _no_rate_limit():
    """Disable rate limiting for MFA tests to avoid false 429s."""
    with mock.patch.object(rl, "cfg", cfg.model_copy(update={
        "rate_per_minute": 10000,
        "rate_window_seconds": 60,
        "rate_tenant_daily_quota": 0,
    })):
        rl._buckets.clear()
        rl._tenant_usage.clear()
        rl._tenant_day.clear()
        yield
        rl._buckets.clear()
        rl._tenant_usage.clear()
        rl._tenant_day.clear()


def _login(client, username: str = MFA_TEST_USER, password: str = MFA_TEST_PASS):
    return client.post("/auth/login", json={"username": username, "password": password})


def _auth_headers(token: str):
    return {"Authorization": f"Bearer {token}"}


def _viewer_login(client):
    """Login a non-privileged viewer account. Falls back to admin if no viewer exists."""
    # Try a viewer user if seeded; else return None (skip viewer tests).
    resp = client.post("/auth/login", json={"username": "viewer_test", "password": "TestPass123!"})
    if resp.status_code == 200 and resp.json().get("access_token"):
        return resp
    return None


# ── Tests ──────────────────────────────────────────────────────────────────────

def test_switch_off_no_mfa_challenge(client):
    """MFA_ENFORCED=False: privileged role logs in without any MFA step."""
    cfg.mfa_enforced = False
    try:
        resp = _login(client)
        data = resp.json()
        assert resp.status_code == 200, resp.text
        assert not data.get("mfa_required")
        assert data.get("access_token")
    finally:
        cfg.mfa_enforced = False


def test_switch_on_admin_gets_enrollment_challenge(client):
    """MFA_ENFORCED=True + admin not yet enrolled → mfa_required + enrollment_required."""
    cfg.mfa_enforced = True
    try:
        resp = _login(client)
        data = resp.json()
        assert resp.status_code == 200, resp.text
        assert data["mfa_required"] is True, "privileged role should be challenged"
        assert data["mfa_enrollment_required"] is True, "user has no mfa_config row"
        assert data["mfa_session_token"], "should receive a session token"
    finally:
        cfg.mfa_enforced = False


def test_setup_verify_login_flow(client):
    """Full enrollment flow: setup → verify-setup → login now succeeds with code."""
    cfg.mfa_enforced = True
    try:
        # 1. login → get MFA session token
        login = _login(client)
        ld = login.json()
        assert ld["mfa_required"] and ld["mfa_enrollment_required"]
        session_tok = ld["mfa_session_token"]

        # 2. setup → get secret
        setup = client.post("/auth/mfa/setup", json={"username": MFA_TEST_USER, "session_token": session_tok})
        assert setup.status_code == 200, setup.text
        secret = setup.json()["secret"]
        assert len(secret) == 32, "base32 secret should be 32 chars"

        # 3. verify-setup → full token
        code = pyotp.TOTP(secret).now()
        verify = client.post("/auth/mfa/verify-setup", json={
            "username": MFA_TEST_USER, "session_token": session_tok, "totp_code": code,
        })
        assert verify.status_code == 200, verify.text
        vd = verify.json()
        assert vd["access_token"], "should receive a full access token after enrollment"

        # 4. login again — now mfa_required=True but enrollment_required=False (already enrolled)
        login2 = _login(client)
        ld2 = login2.json()
        assert ld2["mfa_required"] is True, "user is now enrolled — should always challenge"
        assert not ld2.get("mfa_enrollment_required"), "already enrolled — not required"
        code2 = pyotp.TOTP(secret).now()
        verify2 = client.post("/auth/verify-mfa", json={
            "totp_code": code2, "username": MFA_TEST_USER, "session_token": ld2["mfa_session_token"],
        })
        assert verify2.status_code == 200
        assert verify2.json()["access_token"], "login should complete with valid code"
    finally:
        cfg.mfa_enforced = False


def test_viewer_not_enforced(client):
    """Non-privileged role (viewer) is not challenged even when MFA_ENFORCED=True."""
    cfg.mfa_enforced = True
    try:
        resp = _viewer_login(client)
        if resp is None:
            pytest.skip("No viewer_test account seeded — skipping viewer enforcement test")
        data = resp.json()
        assert resp.status_code == 200, resp.text
        assert not data.get("mfa_required"), "viewer should be exempt from enforcement"
        assert data.get("access_token"), "viewer should get a token directly"
    finally:
        cfg.mfa_enforced = False
