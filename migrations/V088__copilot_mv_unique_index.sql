-- V088__copilot_mv_unique_index.sql
-- Add unique index to copilot_override_analytics materialized view to enable CONCURRENTLY refresh
-- The view groups by tenant_id, making it naturally unique per tenant.

-- Add unique index on tenant_id (one row per tenant)
CREATE UNIQUE INDEX IF NOT EXISTS idx_copilot_override_analytics_tenant_unique
ON copilot_override_analytics (tenant_id);

-- Also fix the trigger function to handle the case where concurrent refresh might still fail
-- (e.g., if the view is being refreshed by another transaction)
CREATE OR REPLACE FUNCTION refresh_copilot_override_analytics()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    -- Try concurrent refresh first, fall back to regular refresh if it fails
    -- (e.g., if another refresh is in progress)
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