-- V084__copilot_core.sql
-- Core tables for RiskUW AI Copilot

-- Enable pgvector extension for embeddings (also used by V085)
CREATE EXTENSION IF NOT EXISTS vector;

-- copilot_run: Records each Copilot run (summary, explain, guideline_qa)
CREATE TABLE copilot_run (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL,
    case_id UUID REFERENCES uw_case(id),
    run_type VARCHAR(30) NOT NULL CHECK (run_type IN ('summary', 'explain', 'guideline_qa')),
    status VARCHAR(20) NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'running', 'completed', 'failed')),
    input_json JSONB NOT NULL,
    output_json JSONB,
    model_id VARCHAR(100),
    prompt_version VARCHAR(50),
    error TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW() NOT NULL,
    completed_at TIMESTAMPTZ,
    created_by UUID REFERENCES uw_user(id)
);

-- Indexes for copilot_run
CREATE INDEX idx_copilot_run_tenant_case ON copilot_run(tenant_id, case_id);
CREATE INDEX idx_copilot_run_tenant_created ON copilot_run(tenant_id, created_at DESC);
CREATE INDEX idx_copilot_run_status ON copilot_run(status);

-- copilot_feedback: Records user feedback on Copilot outputs
CREATE TABLE copilot_feedback (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL,
    run_id UUID NOT NULL REFERENCES copilot_run(id),
    action VARCHAR(20) NOT NULL CHECK (action IN ('accepted', 'edited', 'dismissed', 'escalated')),
    edited_text TEXT,
    reason TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW() NOT NULL,
    created_by UUID REFERENCES uw_user(id)
);

-- Indexes for copilot_feedback
CREATE INDEX idx_copilot_feedback_tenant_run ON copilot_feedback(tenant_id, run_id);
CREATE INDEX idx_copilot_feedback_action ON copilot_feedback(action);
CREATE INDEX idx_copilot_feedback_created ON copilot_feedback(created_at DESC);

-- copilot_override_analytics: Materialized view for override analytics (Phase 1C)
-- Tracks override rates, types, and patterns for governance
CREATE MATERIALIZED VIEW copilot_override_analytics AS
SELECT
    cr.tenant_id,
    cr.case_id,
    cr.run_type,
    cr.id AS run_id,
    cr.model_id,
    cr.prompt_version,
    cr.created_at AS run_created_at,
    cf.action AS feedback_action,
    cf.edited_text,
    cf.reason,
    cf.created_at AS feedback_created_at,
    cf.created_by AS feedback_by,
    -- Calculate if this was an override (edited or escalated)
    CASE WHEN cf.action IN ('edited', 'escalated') THEN true ELSE false END AS is_override,
    -- Time from run to feedback
    EXTRACT(EPOCH FROM (cf.created_at - cr.created_at)) AS feedback_latency_seconds
FROM copilot_run cr
LEFT JOIN copilot_feedback cf ON cf.run_id = cr.id AND cf.tenant_id = cr.tenant_id
WHERE cr.status = 'completed';

-- Index on materialized view
CREATE INDEX idx_copilot_override_analytics_tenant ON copilot_override_analytics(tenant_id);
CREATE INDEX idx_copilot_override_analytics_run ON copilot_override_analytics(run_id);
CREATE INDEX idx_copilot_override_analytics_override ON copilot_override_analytics(is_override);

-- Function to refresh the materialized view
CREATE OR REPLACE FUNCTION refresh_copilot_override_analytics()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    REFRESH MATERIALIZED VIEW CONCURRENTLY copilot_override_analytics;
    RETURN NULL;
END $$;

-- Triggers to auto-refresh on relevant changes
DROP TRIGGER IF EXISTS trg_copilot_run_refresh_analytics ON copilot_run;
CREATE TRIGGER trg_copilot_run_refresh_analytics
    AFTER INSERT OR UPDATE ON copilot_run
    FOR EACH STATEMENT EXECUTE FUNCTION refresh_copilot_override_analytics();

DROP TRIGGER IF EXISTS trg_copilot_feedback_refresh_analytics ON copilot_feedback;
CREATE TRIGGER trg_copilot_feedback_refresh_analytics
    AFTER INSERT OR UPDATE ON copilot_feedback
    FOR EACH STATEMENT EXECUTE FUNCTION refresh_copilot_override_analytics();

-- Audit trail integration: Write copilot runs to audit_trail hash chain
-- This is done via application code, but we ensure the audit_trail table
-- can accept copilot events by having the right structure (already exists from V078)

-- Grant permissions
GRANT SELECT, INSERT, UPDATE ON copilot_run TO riskuw_app;
GRANT SELECT, INSERT, UPDATE ON copilot_feedback TO riskuw_app;
GRANT SELECT ON copilot_override_analytics TO riskuw_app;