-- V090__fix_copilot_override_analytics.sql
-- Fix the copilot_override_analytics materialized view to provide aggregated data per tenant
-- and remove the problematic unique index

-- Drop the unique index that was causing refresh failures
DROP INDEX IF EXISTS idx_copilot_override_analytics_tenant_unique;

-- Drop the existing materialized view
DROP MATERIALIZED VIEW IF EXISTS copilot_override_analytics;

-- Recreate as aggregated view per tenant with the fields the API expects
CREATE MATERIALIZED VIEW copilot_override_analytics AS
SELECT
    cr.tenant_id,
    -- Period: last 30 days of completed runs
    (NOW() - INTERVAL '30 days')::date AS period_start,
    NOW()::date AS period_end,
    -- Total decisions (completed copilot runs)
    COUNT(*) AS total_decisions,
    -- Override rate: percentage of runs with feedback action 'edited' or 'escalated'
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE cf.action IN ('edited', 'escalated')) / NULLIF(COUNT(*), 0),
        2
    ) AS override_rate,
    -- By rule: aggregate from feedback (placeholder - would need rule linkage)
    '[]'::jsonb AS by_rule,
    -- By product: aggregate from case product_code
    COALESCE(
        (
            SELECT jsonb_agg(jsonb_build_object(
                'product_code', product_code,
                'total', cnt,
                'overrides', override_cnt,
                'override_rate', ROUND(100.0 * override_cnt / NULLIF(cnt, 0), 2)
            ))
            FROM (
                SELECT
                    c.product_code,
                    COUNT(*) AS cnt,
                    COUNT(*) FILTER (WHERE cf.action IN ('edited', 'escalated')) AS override_cnt
                FROM copilot_run cr
                JOIN uw_case c ON c.id = cr.case_id
                LEFT JOIN copilot_feedback cf ON cf.run_id = cr.id AND cf.tenant_id = cr.tenant_id
                WHERE cr.tenant_id = cr.tenant_id
                  AND cr.status = 'completed'
                GROUP BY c.product_code
            ) t
        ),
        '[]'::jsonb
    ) AS by_product,
    -- By underwriter: aggregate from created_by
    COALESCE(
        (
            SELECT jsonb_agg(jsonb_build_object(
                'underwriter_id', created_by,
                'total', cnt,
                'overrides', override_cnt,
                'override_rate', ROUND(100.0 * override_cnt / NULLIF(cnt, 0), 2)
            ))
            FROM (
                SELECT
                    cr.created_by,
                    COUNT(*) AS cnt,
                    COUNT(*) FILTER (WHERE cf.action IN ('edited', 'escalated')) AS override_cnt
                FROM copilot_run cr
                LEFT JOIN copilot_feedback cf ON cf.run_id = cr.id AND cf.tenant_id = cr.tenant_id
                WHERE cr.tenant_id = cr.tenant_id
                  AND cr.status = 'completed'
                GROUP BY cr.created_by
            ) t
        ),
        '[]'::jsonb
    ) AS by_underwriter,
    -- Turnaround times (feedback latency)
    COALESCE(
        PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY EXTRACT(EPOCH FROM (cf.created_at - cr.created_at))),
        0
    ) AS turnaround_p50,
    COALESCE(
        PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY EXTRACT(EPOCH FROM (cf.created_at - cr.created_at))),
        0
    ) AS turnaround_p95
FROM copilot_run cr
LEFT JOIN copilot_feedback cf ON cf.run_id = cr.id AND cf.tenant_id = cr.tenant_id
WHERE cr.status = 'completed'
GROUP BY cr.tenant_id;

-- Create index on tenant_id (non-unique, one row per tenant)
CREATE INDEX idx_copilot_override_analytics_tenant ON copilot_override_analytics(tenant_id);

-- Update the refresh function
CREATE OR REPLACE FUNCTION refresh_copilot_override_analytics()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    -- Try concurrent refresh first, fall back to regular refresh if it fails
    BEGIN
        REFRESH MATERIALIZED VIEW CONCURRENTLY copilot_override_analytics;
    EXCEPTION WHEN OTHERS THEN
        -- Fall back to non-concurrent refresh
        REFRESH MATERIALIZED VIEW copilot_override_analytics;
    END;
    RETURN NULL;
END $$;

-- Grant permissions
GRANT SELECT ON copilot_override_analytics TO riskuw_app;