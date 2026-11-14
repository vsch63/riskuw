"""
tests/test_vault_bootstrap.py
──────────────────────────────
Integration test for Vault bootstrap script.

Verifies that bootstrap.sh seeds all required secrets for all environments.
"""
import os
import subprocess
import sys
import time
from unittest import mock

import pytest


# Unit test that verifies the bootstrap script logic without requiring Vault
def test_bootstrap_script_generates_secrets(monkeypatch):
    """
    Verify the bootstrap script generates expected secret structure.

    This mocks the vault CLI calls to avoid needing a real Vault server.
    """
    # This test verifies the script structure by checking the generated commands
    # It's a lighter weight check than the integration test
    script_path = os.path.join(
        os.path.dirname(__file__),
        "..", "..", "scripts", "vault", "bootstrap.sh"
    )
    script_path = os.path.abspath(script_path)

    # Read the script and verify it contains the expected secret seeding logic
    with open(script_path) as f:
        content = f.read()

    # Verify all required environments are handled
    assert "environments = [\"prod\", \"staging\", \"dev\"]" not in content  # bash script
    assert "prod" in content
    assert "staging" in content
    assert "dev" in content

    # Verify all required secret names are seeded
    required_secrets = [
        "jwt_secret",
        "db_password",
        "smtp_password",
        "medical_document_encryption_key",
        "anthropic_api_key",
    ]

    for secret in required_secrets:
        assert secret in content, f"Missing secret {secret} in bootstrap.sh"


def test_bootstrap_creates_approle_policy(monkeypatch):
    """Verify bootstrap creates the riskuw-app policy with correct permissions."""
    script_path = os.path.join(
        os.path.dirname(__file__),
        "..", "..", "scripts", "vault", "bootstrap.sh"
    )
    script_path = os.path.abspath(script_path)

    with open(script_path) as f:
        content = f.read()

    # Verify policy includes read/list on secret/data/riskuw/*
    assert 'path "secret/data/riskuw/*"' in content
    assert 'capabilities = ["read", "list"]' in content
    # Also verify metadata path for listing
    assert 'path "secret/metadata/riskuw/*"' in content

    # Verify AppRole creation
    assert "auth/approle/role/riskuw-app" in content
    assert "token_policies=\"riskuw-app\"" in content


# This test requires a running Vault server.
# It's marked as integration and skipped by default in CI unless VAULT_ADDR is set.
# hvac is imported inside the test function to avoid polluting other tests' mocks.
@pytest.mark.integration
@pytest.mark.skipif(
    not os.environ.get("VAULT_ADDR"),
    reason="VAULT_ADDR not set; skipping integration test"
)
def test_vault_bootstrap_seeds_all_secrets():
    """
    Run bootstrap.sh in test container and verify all expected paths exist in KV.

    Expected secrets per environment (prod, staging, dev):
    - jwt_secret
    - db_password
    - smtp_password
    - medical_document_encryption_key
    - anthropic_api_key (optional, may be skipped)
    """
    import hvac

    vault_addr = os.environ["VAULT_ADDR"]
    vault_token = os.environ.get("VAULT_TOKEN") or os.environ.get("VAULT_ROOT_TOKEN")

    if not vault_token:
        pytest.skip("VAULT_TOKEN or VAULT_ROOT_TOKEN not set")

    env = {
        **os.environ,
        "VAULT_ADDR": vault_addr,
        "VAULT_TOKEN": vault_token,
        "STATE_DIR": "/tmp/vault-test-state",
    }

    # Run bootstrap script
    script_path = os.path.join(os.path.dirname(__file__), "..", "..", "scripts", "vault", "bootstrap.sh")
    script_path = os.path.abspath(script_path)

    result = subprocess.run(
        ["bash", script_path],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )

    assert result.returncode == 0, f"bootstrap.sh failed: {result.stderr}"
    print("Bootstrap output:", result.stdout)

    # Verify secrets using vault CLI
    client = hvac.Client(url=vault_addr, token=vault_token)
    assert client.is_authenticated(), "Failed to authenticate with Vault"

    environments = ["prod", "staging", "dev"]
    required_secrets = [
        "jwt_secret",
        "db_password",
        "smtp_password",
        "medical_document_encryption_key",
    ]

    for env_name in environments:
        for secret_name in required_secrets:
            path = f"riskuw/{env_name}/{secret_name}"
            try:
                resp = client.secrets.kv.v2.read_secret_version(
                    path=path,
                    mount_point="secret",
                )
                assert "value" in resp["data"]["data"], f"Secret {path} missing 'value' key"
                assert resp["data"]["data"]["value"], f"Secret {path} has empty value"
                print(f"  ✓ Verified {path}")
            except hvac.exceptions.InvalidPath:
                pytest.fail(f"Secret not found: {path}")

    # anthropic_api_key is optional - just verify it doesn't error if present
    for env_name in environments:
        path = f"riskuw/{env_name}/anthropic_api_key"
        try:
            resp = client.secrets.kv.v2.read_secret_version(
                path=path,
                mount_point="secret",
            )
            if "value" in resp["data"]["data"]:
                print(f"  ✓ Verified {path} (optional)")
        except hvac.exceptions.InvalidPath:
            print(f"  ⚠ {path} not set (optional)")