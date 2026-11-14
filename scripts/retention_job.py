#!/usr/bin/env python3
"""
scripts/retention_job.py
────────────────────────
Scheduled retention job runner for DPDP/IRDAI compliance.

This script is designed to be run as a cron job (e.g., daily at 2 AM):
    0 2 * * * /opt/riskuw/scripts/retention_job.py --execute

Usage:
    python scripts/retention_job.py --status           # Show retention status
    python scripts/retention_job.py --dry-run          # Show what would be deleted
    python scripts/retention_job.py --execute          # Actually execute deletions
    python scripts/retention_job.py --tenant <id>      # Run for specific tenant
    python scripts/retention_job.py --help             # Show help
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from datetime import datetime
from typing import Optional

# Ensure we can import from backend
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from backend.services.retention_engine import (
    RetentionEngine,
    run_retention_job,
    get_retention_status,
    RetentionJobResult,
)


def setup_logging(verbose: bool = False):
    """Configure logging."""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def print_status(status: dict, tenant_id: Optional[str] = None):
    """Print retention status in a readable format."""
    print(f"\n{'='*80}")
    print(f"Retention Status{' for tenant ' + tenant_id if tenant_id else ' (all tenants)'}")
    print(f"Generated: {datetime.now().isoformat()}")
    print(f"{'='*80}")

    for table_name, info in status.items():
        mandatory = " (IRDAI MANDATORY)" if info["is_mandatory"] else ""
        print(f"\n  Table: {table_name}{mandatory}")
        print(f"    Policy Type:     {info['policy_type']}")
        print(f"    Retention Years: {info['retention_years']}")
        print(f"    Cutoff Date:     {info['cutoff_date']}")
        print(f"    Rows Eligible:   {info['rows_eligible_for_deletion']:,}")
        print(f"    Description:     {info['description']}")


def print_results(results: list[RetentionJobResult], dry_run: bool):
    """Print retention job results."""
    action = "DRY RUN - Would delete" if dry_run else "EXECUTED - Deleted"
    print(f"\n{'='*80}")
    print(f"Retention Job {action}")
    print(f"Completed: {datetime.now().isoformat()}")
    print(f"{'='*80}")

    total_rows = 0
    total_partitions = 0
    all_success = True

    for result in results:
        status = "✓ SUCCESS" if result.success else "✗ FAILED"
        print(f"\n  {result.policy_type.value} ({result.table_name}) - {status}")
        print(f"    Rows {action.lower()}: {result.rows_deleted:,}")
        if result.partitions_dropped:
            print(f"    Partitions dropped: {len(result.partitions_dropped)}")
            for part in result.partitions_dropped:
                print(f"      - {part}")
            total_partitions += len(result.partitions_dropped)
        if result.errors:
            print(f"    Errors:")
            for err in result.errors:
                print(f"      - {err}")
            all_success = False
        total_rows += result.rows_deleted

    print(f"\n{'='*80}")
    print(f"SUMMARY: {total_rows:,} rows {action.lower()}, {total_partitions} partitions dropped")
    print(f"Overall: {'SUCCESS' if all_success else 'FAILED'}")
    print(f"{'='*80}\n")

    return all_success


def main():
    parser = argparse.ArgumentParser(
        description="RiskUW Retention Job Engine - DPDP/IRDAI Compliance",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Show retention status for current tenant
  python scripts/retention_job.py --status

  # Show status for specific tenant (super_admin only)
  python scripts/retention_job.py --status --tenant 123e4567-e89b-12d3-a456-426614174000

  # Dry run for current tenant (shows what would be deleted)
  python scripts/retention_job.py --dry-run

  # Dry run for specific tenant
  python scripts/retention_job.py --dry-run --tenant 123e4567-e89b-12d3-a456-426614174000

  # Execute retention job for current tenant
  python scripts/retention_job.py --execute

  # Execute for all tenants (super_admin only, requires DATABASE_URL with super_admin context)
  python scripts/retention_job.py --execute --all-tenants

  # Verbose output
  python scripts/retention_job.py --execute -v
        """
    )

    parser.add_argument(
        "--status",
        action="store_true",
        help="Show retention status (rows eligible for deletion per table)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be deleted without actually deleting",
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Actually execute the retention job (delete data)",
    )
    parser.add_argument(
        "--tenant",
        type=str,
        help="Specific tenant UUID to process (super_admin only)",
    )
    parser.add_argument(
        "--all-tenants",
        action="store_true",
        help="Process all tenants (super_admin only, runs sequentially)",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Verbose logging",
    )

    args = parser.parse_args()

    # Validate arguments
    if not any([args.status, args.dry_run, args.execute]):
        parser.error("One of --status, --dry-run, or --execute is required")

    if args.all_tenants and args.tenant:
        parser.error("Cannot specify both --tenant and --all-tenants")

    if (args.tenant or args.all_tenants) and not os.environ.get("IS_SUPER_ADMIN"):
        # Note: In practice, super_admin check would be done via API
        # For script, we trust the operator
        print("Warning: --tenant/--all-tenants typically requires super_admin privileges")

    setup_logging(args.verbose)

    # Check DATABASE_URL
    if not os.environ.get("DATABASE_URL"):
        print("ERROR: DATABASE_URL environment variable not set")
        sys.exit(1)

    try:
        if args.status:
            # Show status
            if args.all_tenants:
                print("Status for all tenants not yet implemented - run per tenant")
                sys.exit(1)

            status = get_retention_status(tenant_id=args.tenant)
            print_status(status, args.tenant)

        elif args.dry_run:
            # Dry run
            print(f"Running DRY RUN for tenant: {args.tenant or 'current'}")
            results = run_retention_job(tenant_id=args.tenant, dry_run=True)
            success = print_results(results, dry_run=True)
            sys.exit(0 if success else 1)

        elif args.execute:
            # Actual execution
            if args.all_tenants:
                # Would need to fetch all tenant IDs and run for each
                print("All-tenants execution not yet implemented - run per tenant")
                sys.exit(1)

            print(f"Executing retention job for tenant: {args.tenant or 'current'}")
            print("WARNING: This will PERMANENTLY DELETE data older than retention period!")
            results = run_retention_job(tenant_id=args.tenant, dry_run=False)
            success = print_results(results, dry_run=False)
            sys.exit(0 if success else 1)

    except KeyboardInterrupt:
        print("\nInterrupted by user")
        sys.exit(130)
    except Exception as e:
        print(f"\nERROR: {e}")
        if args.verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()