#!/usr/bin/env python3
"""
scripts/vault/rotate_approle.py
───────────────────────────────
CLI script for manual AppRole token rotation.

This script:
1. Reads VAULT_ADDR, VAULT_ROLE_ID, VAULT_SECRET_ID from environment
2. Performs AppRole login to get a new token
3. Outputs the new credentials for updating .env and container restart
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import time

import hvac

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("rotate_approle")


def rotate_approle(
    vault_addr: str,
    role_id: str,
    secret_id: str,
) -> dict:
    """
    Perform AppRole login and return new token info.

    Args:
        vault_addr: Vault server address
        role_id: AppRole role ID
        secret_id: AppRole secret ID

    Returns:
        Dict with client_token, lease_duration, and metadata
    """
    client = hvac.Client(url=vault_addr)
    resp = client.auth.approle.login(role_id=role_id, secret_id=secret_id)

    auth_data = resp["auth"]
    return {
        "client_token": auth_data["client_token"],
        "lease_duration": auth_data.get("lease_duration", 3600),
        "renewable": auth_data.get("renewable", False),
        "policies": auth_data.get("policies", []),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Rotate Vault AppRole token",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Rotate using env vars
  VAULT_ADDR=http://vault:8200 VAULT_ROLE_ID=xxx VAULT_SECRET_ID=yyy python rotate_approle.py

  # Rotate and show new secret_id (for updating .env)
  python rotate_approle.py --show-secret

Environment variables:
  VAULT_ADDR       Vault server address (required)
  VAULT_ROLE_ID    AppRole role ID (required)
  VAULT_SECRET_ID  AppRole secret ID (required)
        """,
    )
    parser.add_argument(
        "--show-secret",
        action="store_true",
        help="Also output the new secret_id for .env update",
    )
    parser.add_argument(
        "--vault-addr",
        default=os.environ.get("VAULT_ADDR"),
        help="Vault server address",
    )
    parser.add_argument(
        "--role-id",
        default=os.environ.get("VAULT_ROLE_ID"),
        help="AppRole role ID",
    )
    parser.add_argument(
        "--secret-id",
        default=os.environ.get("VAULT_SECRET_ID"),
        help="AppRole secret ID",
    )
    args = parser.parse_args()

    # Validate required args
    if not args.vault_addr:
        logger.error("VAULT_ADDR is required (set env var or use --vault-addr)")
        return 1
    if not args.role_id:
        logger.error("VAULT_ROLE_ID is required (set env var or use --role-id)")
        return 1
    if not args.secret_id:
        logger.error("VAULT_SECRET_ID is required (set env var or use --secret-id)")
        return 1

    logger.info("Rotating AppRole token...", extra={
        "vault_addr": args.vault_addr,
        "role_id": args.role_id[:8] + "..." if len(args.role_id) > 8 else args.role_id,
    })

    try:
        result = rotate_approle(args.vault_addr, args.role_id, args.secret_id)

        # Output new token info
        print(f"# Vault AppRole rotation completed at {time.strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"VAULT_TOKEN={result['client_token']}")
        print(f"# Lease duration: {result['lease_duration']}s")
        print(f"# Renewable: {result['renewable']}")
        print(f"# Policies: {', '.join(result['policies'])}")

        if args.show_secret:
            # Also generate a new secret_id
            client = hvac.Client(url=args.vault_addr)
            client.token = result["client_token"]
            secret_resp = client.auth.approle.generate_secret_id(role_id=args.role_id)
            new_secret_id = secret_resp["data"]["secret_id"]
            print(f"VAULT_SECRET_ID={new_secret_id}")
            logger.info("New secret_id generated - update your .env file")

        logger.info("Rotation successful")
        return 0

    except hvac.exceptions.VaultError as exc:
        logger.error("Vault error during rotation", exc_info=exc)
        return 1
    except Exception as exc:
        logger.error("Unexpected error during rotation", exc_info=exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())