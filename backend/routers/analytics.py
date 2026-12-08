"""
routers/analytics.py
─────────────────────────────────────────────────────────────────────────────
GET /analytics/summary        — platform analytics summary
GET /underwriting/analytics   — underwriting-specific analytics
"""
from __future__ import annotations
from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException, Query
from deps import CurrentUser

router = APIRouter(tags=["analytics"])

# Analytics is read-only. Internal read-only users can view it, while agent and
# broker users (api_client role) remain excluded from platform-wide underwriting analytics.
ANALYTICS_ROLES = {
    "underwriter", "senior_underwriter", "admin", "super_admin",
    "readonly", "viewer",
}


def _get_db(request=None):
    from database import get_conn, release_conn
    import psycopg2.extras
    conn = get_conn(request, use_request_conn=True)
    conn.cursor_factory = psycopg2.extras.RealDictCursor
    def _release(c):
        release_conn(c, request)
    return conn, _release


@router.get("/analytics/summary")
def analytics_summary(
    date_from: str = Query(default="2000-01-01"),
    date_to:   str = Query(default="2099-12-31"),
    start_date: str | None = Query(default=None),
    end_date:   str | None = Query(default=None),
    current:   CurrentUser = None,
):
    if current and current.role not in ANALYTICS_ROLES:
        raise HTTPException(403, "Access denied")
    """Platform analytics — decisions, STP rate, volumes, trends.

    Combines data from batch_job_records (batch evaluations) and
    canonical tables (online evaluations: application, uw_case, uw_decision).
    """
    # Accept the older start_date/end_date names as well as the current UI's
    # date_from/date_to names so existing clients keep working.
    date_from = start_date or date_from
    date_to = end_date or date_to
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        tenant_id = current.tenant_id if current else "00000000-0000-0000-0000-000000000001"

        # ── Core decision counts: combine batch + canonical ────────────────────
        cur.execute("""
            WITH batch AS (
                SELECT
                    COUNT(*)                                                        AS total_cases,
                    COUNT(*) FILTER (WHERE outcome ILIKE '%%APPROVED%%')            AS approved,
                    COUNT(*) FILTER (WHERE outcome ILIKE '%%DECLINED%%')            AS declined,
                    COUNT(*) FILTER (WHERE outcome ILIKE '%%REFERRED%%')            AS referred,
                    COUNT(*) FILTER (WHERE outcome ILIKE '%%STP%%')                 AS stp_count,
                    COUNT(*) FILTER (WHERE status = 'ERROR')                        AS errored,
                    ROUND(AVG(processing_ms))                                       AS avg_processing_ms
                FROM batch_job_records
                WHERE tenant_id = %s
                  AND status NOT IN ('DRY_RUN','ERROR')
                  AND created_at BETWEEN %s AND %s
            ),
            canonical AS (
                SELECT
                    COUNT(*)                                                        AS total_cases,
                    COUNT(*) FILTER (WHERE d.outcome ILIKE '%%APPROVED%%')          AS approved,
                    COUNT(*) FILTER (WHERE d.outcome ILIKE '%%DECLINED%%')          AS declined,
                    COUNT(*) FILTER (WHERE d.outcome ILIKE '%%REFERRED%%')          AS referred,
                    COUNT(*) FILTER (WHERE d.outcome ILIKE '%%STP%%')               AS stp_count,
                    0                                                               AS errored,
                    ROUND(AVG(EXTRACT(EPOCH FROM (d.decided_at - a.submitted_at)) * 1000)) AS avg_processing_ms
                FROM uw_decision d
                JOIN uw_case c ON d.case_id = c.id
                JOIN application a ON c.application_id = a.id
                WHERE a.tenant_id = %s
                  AND a.submitted_at BETWEEN %s AND %s
            )
            SELECT
                COALESCE(batch.total_cases, 0) + COALESCE(canonical.total_cases, 0)     AS total_cases,
                COALESCE(batch.approved, 0) + COALESCE(canonical.approved, 0)           AS approved,
                COALESCE(batch.declined, 0) + COALESCE(canonical.declined, 0)           AS declined,
                COALESCE(batch.referred, 0) + COALESCE(canonical.referred, 0)           AS referred,
                COALESCE(batch.stp_count, 0) + COALESCE(canonical.stp_count, 0)         AS stp_count,
                COALESCE(batch.errored, 0) + COALESCE(canonical.errored, 0)             AS errored,
                CASE
                    WHEN (COALESCE(batch.total_cases, 0) + COALESCE(canonical.total_cases, 0)) > 0
                    THEN ROUND(
                        (COALESCE(batch.avg_processing_ms, 0) * COALESCE(batch.total_cases, 0) +
                         COALESCE(canonical.avg_processing_ms, 0) * COALESCE(canonical.total_cases, 0)) /
                        (COALESCE(batch.total_cases, 0) + COALESCE(canonical.total_cases, 0))
                    )
                    ELSE 0
                END                                                                     AS avg_processing_ms
            FROM batch, canonical
        """, (tenant_id, date_from, date_to + " 23:59:59", tenant_id, date_from, date_to + " 23:59:59"))
        core = dict(cur.fetchone() or {})

        total = core.get("total_cases") or 0
        stp   = core.get("stp_count") or 0

        # ── Daily volume trend (last 30 days within range): combine batch + canonical ────────────────────
        cur.execute("""
            WITH batch_trend AS (
                SELECT
                    DATE(created_at)                                                AS day,
                    COUNT(*)                                                        AS total,
                    COUNT(*) FILTER (WHERE outcome ILIKE '%%APPROVED%%')            AS approved,
                    COUNT(*) FILTER (WHERE outcome ILIKE '%%DECLINED%%')            AS declined,
                    COUNT(*) FILTER (WHERE outcome ILIKE '%%REFERRED%%')            AS referred
                FROM batch_job_records
                WHERE tenant_id = %s
                  AND status NOT IN ('DRY_RUN','ERROR')
                  AND created_at BETWEEN %s AND %s
                GROUP BY DATE(created_at)
            ),
            canonical_trend AS (
                SELECT
                    DATE(a.submitted_at)                                            AS day,
                    COUNT(*)                                                        AS total,
                    COUNT(*) FILTER (WHERE d.outcome ILIKE '%%APPROVED%%')          AS approved,
                    COUNT(*) FILTER (WHERE d.outcome ILIKE '%%DECLINED%%')          AS declined,
                    COUNT(*) FILTER (WHERE d.outcome ILIKE '%%REFERRED%%')          AS referred
                FROM uw_decision d
                JOIN uw_case c ON d.case_id = c.id
                JOIN application a ON c.application_id = a.id
                WHERE a.tenant_id = %s
                  AND a.submitted_at BETWEEN %s AND %s
                GROUP BY DATE(a.submitted_at)
            )
            SELECT
                day,
                SUM(total)    AS total,
                SUM(approved) AS approved,
                SUM(declined) AS declined,
                SUM(referred) AS referred
            FROM (
                SELECT * FROM batch_trend
                UNION ALL
                SELECT * FROM canonical_trend
            ) combined
            GROUP BY day
            ORDER BY day DESC
            LIMIT 30
        """, (tenant_id, date_from, date_to + " 23:59:59", tenant_id, date_from, date_to + " 23:59:59"))
        daily_trend = [dict(r) for r in cur.fetchall()]
        for row in daily_trend:
            if row.get("day"):
                row["day"] = str(row["day"])

        # ── Outcome distribution: combine batch + canonical ──────────────────────────────────────────────
        cur.execute("""
            WITH batch_outcomes AS (
                SELECT
                    CASE
                        WHEN outcome ILIKE '%%APPROVED_STP%%' THEN 'APPROVED_STP'
                        WHEN outcome ILIKE '%%APPROVED%%'     THEN 'APPROVED'
                        WHEN outcome ILIKE '%%DECLINED%%'     THEN 'DECLINED'
                        WHEN outcome ILIKE '%%REFERRED%%'     THEN 'REFERRED'
                        ELSE 'OTHER'
                    END                                                             AS outcome,
                    CASE
                        WHEN outcome ILIKE '%%STP%%'      THEN 'STRAIGHT_THROUGH'
                        WHEN outcome ILIKE '%%DECLINED%%' THEN 'INSTANT_DECLINE'
                        ELSE 'REFERRED_UW'
                    END                                                             AS uw_pathway,
                    COUNT(*)                                                        AS count
                FROM batch_job_records
                WHERE tenant_id = %s
                  AND status NOT IN ('DRY_RUN','ERROR')
                  AND created_at BETWEEN %s AND %s
                GROUP BY 1, 2
            ),
            canonical_outcomes AS (
                SELECT
                    CASE
                        WHEN d.outcome ILIKE '%%APPROVED_STP%%' THEN 'APPROVED_STP'
                        WHEN d.outcome ILIKE '%%APPROVED%%'     THEN 'APPROVED'
                        WHEN d.outcome ILIKE '%%DECLINED%%'     THEN 'DECLINED'
                        WHEN d.outcome ILIKE '%%REFERRED%%'     THEN 'REFERRED'
                        ELSE 'OTHER'
                    END                                                             AS outcome,
                    CASE
                        WHEN d.outcome ILIKE '%%STP%%'      THEN 'STRAIGHT_THROUGH'
                        WHEN d.outcome ILIKE '%%DECLINED%%' THEN 'INSTANT_DECLINE'
                        ELSE 'REFERRED_UW'
                    END                                                             AS uw_pathway,
                    COUNT(*)                                                        AS count
                FROM uw_decision d
                JOIN uw_case c ON d.case_id = c.id
                JOIN application a ON c.application_id = a.id
                WHERE a.tenant_id = %s
                  AND a.submitted_at BETWEEN %s AND %s
                GROUP BY 1, 2
            )
            SELECT outcome, uw_pathway, SUM(count) AS count
            FROM (
                SELECT * FROM batch_outcomes
                UNION ALL
                SELECT * FROM canonical_outcomes
            ) combined
            GROUP BY outcome, uw_pathway
            ORDER BY count DESC
        """, (tenant_id, date_from, date_to + " 23:59:59", tenant_id, date_from, date_to + " 23:59:59"))
        outcome_dist = [dict(r) for r in cur.fetchall()]

        # ── Risk class distribution: combine batch + canonical ───────────────────────────────────────────
        cur.execute("""
            WITH batch_risk AS (
                SELECT
                    COALESCE(NULLIF(risk_class,''), 'UNKNOWN')                      AS risk_class,
                    COUNT(*)                                                        AS count
                FROM batch_job_records
                WHERE tenant_id = %s
                  AND status NOT IN ('DRY_RUN','ERROR')
                  AND outcome ILIKE '%%APPROVED%%'
                  AND created_at BETWEEN %s AND %s
                GROUP BY risk_class
            ),
            canonical_risk AS (
                SELECT
                    COALESCE(NULLIF(d.risk_class,''), 'UNKNOWN')                    AS risk_class,
                    COUNT(*)                                                        AS count
                FROM uw_decision d
                JOIN uw_case c ON d.case_id = c.id
                JOIN application a ON c.application_id = a.id
                WHERE a.tenant_id = %s
                  AND a.submitted_at BETWEEN %s AND %s
                  AND d.outcome ILIKE '%%APPROVED%%'
                GROUP BY d.risk_class
            )
            SELECT risk_class, SUM(count) AS count
            FROM (
                SELECT * FROM batch_risk
                UNION ALL
                SELECT * FROM canonical_risk
            ) combined
            GROUP BY risk_class
            ORDER BY count DESC
        """, (tenant_id, date_from, date_to + " 23:59:59", tenant_id, date_from, date_to + " 23:59:59"))
        risk_dist = [dict(r) for r in cur.fetchall()]

        # ── Top products: combine batch + canonical ────────────────────────────────
        cur.execute("""
            WITH batch_products AS (
                SELECT
                    product_code,
                    COUNT(*)                                                        AS total,
                    COUNT(*) FILTER (WHERE outcome ILIKE '%%APPROVED%%')            AS approved,
                    COUNT(*) FILTER (WHERE outcome ILIKE '%%DECLINED%%')            AS declined
                FROM batch_job_records
                WHERE tenant_id = %s
                  AND status NOT IN ('DRY_RUN','ERROR')
                  AND created_at BETWEEN %s AND %s
                  AND product_code IS NOT NULL
                GROUP BY product_code
            ),
            canonical_products AS (
                SELECT
                    a.product_code,
                    COUNT(*)                                                        AS total,
                    COUNT(*) FILTER (WHERE d.outcome ILIKE '%%APPROVED%%')          AS approved,
                    COUNT(*) FILTER (WHERE d.outcome ILIKE '%%DECLINED%%')          AS declined
                FROM uw_decision d
                JOIN uw_case c ON d.case_id = c.id
                JOIN application a ON c.application_id = a.id
                WHERE a.tenant_id = %s
                  AND a.submitted_at BETWEEN %s AND %s
                  AND a.product_code IS NOT NULL
                GROUP BY a.product_code
            )
            SELECT
                product_code,
                SUM(total)    AS total,
                SUM(approved) AS approved,
                SUM(declined) AS declined
            FROM (
                SELECT * FROM batch_products
                UNION ALL
                SELECT * FROM canonical_products
            ) combined
            GROUP BY product_code
            ORDER BY total DESC
            LIMIT 10
        """, (tenant_id, date_from, date_to + " 23:59:59", tenant_id, date_from, date_to + " 23:59:59"))
        top_products = [dict(r) for r in cur.fetchall()]

        # ── Top decline reasons: combine batch + canonical ───────────────────────────────────────────────
        cur.execute("""
            WITH batch_declines AS (
                SELECT
                    COALESCE(NULLIF(primary_reason,''), 'Unknown') AS reason,
                    COUNT(*)                                       AS count
                FROM batch_job_records
                WHERE tenant_id = %s
                  AND status NOT IN ('DRY_RUN','ERROR')
                  AND outcome ILIKE '%%DECLINED%%'
                  AND created_at BETWEEN %s AND %s
                  AND primary_reason IS NOT NULL AND primary_reason != ''
                GROUP BY primary_reason
            ),
            canonical_declines AS (
                SELECT
                    COALESCE(NULLIF(d.adverse_action_text,''), 'Unknown') AS reason,
                    COUNT(*)                                       AS count
                FROM uw_decision d
                JOIN uw_case c ON d.case_id = c.id
                JOIN application a ON c.application_id = a.id
                WHERE a.tenant_id = %s
                  AND a.submitted_at BETWEEN %s AND %s
                  AND d.outcome ILIKE '%%DECLINED%%'
                  AND d.adverse_action_text IS NOT NULL AND d.adverse_action_text != ''
                GROUP BY d.adverse_action_text
            )
            SELECT reason, SUM(count) AS count
            FROM (
                SELECT * FROM batch_declines
                UNION ALL
                SELECT * FROM canonical_declines
            ) combined
            GROUP BY reason
            ORDER BY count DESC
            LIMIT 10
        """, (tenant_id, date_from, date_to + " 23:59:59", tenant_id, date_from, date_to + " 23:59:59"))
        top_declines = [dict(r) for r in cur.fetchall()]

        # ── Batch job stats (batch only, as canonical doesn't have batch_jobs equivalent) ───────────────────────────
        cur.execute("""
            SELECT
                COUNT(*)                                                        AS total_jobs,
                SUM(total_records)                                              AS total_records,
                SUM(processed_count)                                            AS total_processed,
                SUM(approved_count)                                             AS total_approved,
                SUM(declined_count)                                             AS total_declined,
                SUM(errored_count)                                              AS total_errored,
                COUNT(*) FILTER (WHERE status='COMPLETED')                      AS completed_jobs,
                COUNT(*) FILTER (WHERE status='FAILED')                         AS failed_jobs
            FROM batch_jobs
            WHERE tenant_id = %s
              AND submitted_at BETWEEN %s AND %s
              AND dry_run = false
        """, (tenant_id, date_from, date_to + " 23:59:59"))
        batch_stats = dict(cur.fetchone() or {})

        # ── Premium stats: combine batch + canonical ─────────────────────────────────────────────
        cur.execute("""
            WITH batch_premium AS (
                SELECT
                    COUNT(*) FILTER (WHERE premium IS NOT NULL AND premium > 0)     AS cases_with_premium,
                    ROUND(AVG(premium) FILTER (WHERE premium > 0), 2)               AS avg_premium,
                    ROUND(SUM(premium) FILTER (WHERE premium > 0), 2)               AS total_premium
                FROM batch_job_records
                WHERE tenant_id = %s
                  AND status NOT IN ('DRY_RUN','ERROR')
                  AND outcome ILIKE '%%APPROVED%%'
                  AND created_at BETWEEN %s AND %s
            ),
            canonical_premium AS (
                SELECT
                    COUNT(*) FILTER (WHERE d.approved_premium IS NOT NULL AND d.approved_premium > 0) AS cases_with_premium,
                    ROUND(AVG(d.approved_premium) FILTER (WHERE d.approved_premium > 0), 2)          AS avg_premium,
                    ROUND(SUM(d.approved_premium) FILTER (WHERE d.approved_premium > 0), 2)          AS total_premium
                FROM uw_decision d
                JOIN uw_case c ON d.case_id = c.id
                JOIN application a ON c.application_id = a.id
                WHERE a.tenant_id = %s
                  AND a.submitted_at BETWEEN %s AND %s
                  AND d.outcome ILIKE '%%APPROVED%%'
            )
            SELECT
                COALESCE(batch_premium.cases_with_premium, 0) + COALESCE(canonical_premium.cases_with_premium, 0) AS cases_with_premium,
                CASE
                    WHEN (COALESCE(batch_premium.cases_with_premium, 0) + COALESCE(canonical_premium.cases_with_premium, 0)) > 0
                    THEN ROUND(
                        (COALESCE(batch_premium.avg_premium, 0) * COALESCE(batch_premium.cases_with_premium, 0) +
                         COALESCE(canonical_premium.avg_premium, 0) * COALESCE(canonical_premium.cases_with_premium, 0)) /
                        (COALESCE(batch_premium.cases_with_premium, 0) + COALESCE(canonical_premium.cases_with_premium, 0))
                    , 2)
                    ELSE 0
                END AS avg_premium,
                COALESCE(batch_premium.total_premium, 0) + COALESCE(canonical_premium.total_premium, 0) AS total_premium
            FROM batch_premium, canonical_premium
        """, (tenant_id, date_from, date_to + " 23:59:59", tenant_id, date_from, date_to + " 23:59:59"))
        premium_stats = dict(cur.fetchone() or {})

        cur.close()

        approved_count = int(core.get("approved") or 0)
        declined_count = int(core.get("declined") or 0)
        referred_count = int(core.get("referred") or 0)
        stp_int        = int(stp)
        total_int      = int(total)

        return {
            # Legacy fields (direct)
            "date_from":      date_from,
            "date_to":        date_to,
            "total_cases":    total_int,
            "approved":       approved_count,
            "declined":       declined_count,
            "referred":       referred_count,
            "errored":        int(core.get("errored") or 0),
            "stp_count":      stp_int,
            "stp_rate":       round(stp_int / total_int * 100, 1) if total_int > 0 else 0,
            "approval_rate":  round(approved_count / total_int * 100, 1) if total_int > 0 else 0,
            "avg_processing_ms": int(core.get("avg_processing_ms") or 0),

            # Component-compatible fields
            "period": {
                "from": date_from,
                "to":   date_to,
            },
            "outcomes": outcome_dist,   # [{outcome_group, count}]
            "trend":    list(reversed(daily_trend)),  # oldest first
            "risk_classes": risk_dist,
            "top_products": top_products,
            "top_declines": top_declines,

            # SLA stats (from queue/cases if available, else zeros)
            "sla": {
                "open_cases":    0,
                "breached":      0,
                "avg_sla_hours": 0,
            },

            # Batch stats mapped to component field names
            "batch": {
                "total_jobs":      int(batch_stats.get("total_jobs") or 0),
                "total_records":   int(batch_stats.get("total_records") or 0),
                "total_processed": int(batch_stats.get("total_processed") or 0),
                "error":           None,
            },

            # Premium
            "premium": {
                "cases":   int(premium_stats.get("cases_with_premium") or 0),
                "average": float(premium_stats.get("avg_premium") or 0),
                "total":   float(premium_stats.get("total_premium") or 0),
            },
        }
    finally:
        release(conn)


@router.get("/underwriting/analytics")
def uw_analytics(
    date_from: str = Query(default="2000-01-01"),
    date_to:   str = Query(default="2099-12-31"),
    start_date: str | None = Query(default=None),
    end_date:   str | None = Query(default=None),
    current:   CurrentUser = None,
):
    if current and current.role not in ANALYTICS_ROLES:
        raise HTTPException(403, "Access denied")
    """Underwriting-specific analytics — rules fired, debit points, AI scores."""
    date_from = start_date or date_from
    date_to = end_date or date_to
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        tenant_id = current.tenant_id if current else "00000000-0000-0000-0000-000000000001"

        # ── Top fired error codes ─────────────────────────────────────────────
        cur.execute("""
            SELECT
                UNNEST(STRING_TO_ARRAY(error_codes, ','))                       AS code,
                COUNT(*)                                                        AS count
            FROM batch_job_records
            WHERE tenant_id = %s
              AND status NOT IN ('DRY_RUN','ERROR')
              AND error_codes IS NOT NULL AND error_codes != ''
              AND created_at BETWEEN %s AND %s
            GROUP BY code
            ORDER BY count DESC
            LIMIT 15
        """, (tenant_id, date_from, date_to + " 23:59:59"))
        top_codes = [dict(r) for r in cur.fetchall()]

        # ── Debit point distribution ──────────────────────────────────────────
        cur.execute("""
            SELECT
                CASE
                    WHEN net_debit_points = 0        THEN '0 (Standard)'
                    WHEN net_debit_points <= 50      THEN '1-50'
                    WHEN net_debit_points <= 100     THEN '51-100'
                    WHEN net_debit_points <= 150     THEN '101-150'
                    WHEN net_debit_points <= 200     THEN '151-200'
                    ELSE '200+'
                END                                                             AS band,
                COUNT(*)                                                        AS count
            FROM batch_job_records
            WHERE tenant_id = %s
              AND status NOT IN ('DRY_RUN','ERROR')
              AND created_at BETWEEN %s AND %s
            GROUP BY band
            ORDER BY MIN(net_debit_points)
        """, (tenant_id, date_from, date_to + " 23:59:59"))
        debit_dist = [dict(r) for r in cur.fetchall()]

        # ── AI scoring stats ──────────────────────────────────────────────────
        cur.execute("""
            SELECT
                ai_engine,
                COUNT(*)                                                        AS total,
                COUNT(*) FILTER (WHERE ai_decision = 'APPROVE')                AS ai_approve,
                COUNT(*) FILTER (WHERE ai_decision = 'DECLINE')                AS ai_decline,
                ROUND(AVG(ai_risk_score), 1)                                   AS avg_score
            FROM batch_job_records
            WHERE tenant_id = %s
              AND ai_engine IS NOT NULL
              AND created_at BETWEEN %s AND %s
            GROUP BY ai_engine
            ORDER BY total DESC
        """, (tenant_id, date_from, date_to + " 23:59:59"))
        ai_stats = [dict(r) for r in cur.fetchall()]

        cur.close()
        return {
            "date_from":   date_from,
            "date_to":     date_to,
            "top_codes":   top_codes,
            "debit_dist":  debit_dist,
            "ai_stats":    ai_stats,
        }
    finally:
        release(conn)
