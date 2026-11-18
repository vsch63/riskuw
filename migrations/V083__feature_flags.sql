-- RiskUW Feature Flags Migration
-- Creates feature_flags table for runtime feature toggles

CREATE TABLE IF NOT EXISTS feature_flags (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    key VARCHAR(100) UNIQUE NOT NULL,
    name VARCHAR(200) NOT NULL,
    description TEXT,
    enabled BOOLEAN DEFAULT FALSE,
    rollout_percentage INTEGER DEFAULT 0 CHECK (rollout_percentage BETWEEN 0 AND 100),
    targeting_rules JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    created_by UUID REFERENCES uw_user(id)
);

CREATE INDEX IF NOT EXISTS idx_feature_flags_key ON feature_flags(key);
CREATE INDEX IF NOT EXISTS idx_feature_flags_enabled ON feature_flags(enabled);

-- Trigger to update updated_at timestamp
CREATE OR REPLACE FUNCTION update_feature_flag_timestamp()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trigger_update_feature_flag_timestamp ON feature_flags;
CREATE TRIGGER trigger_update_feature_flag_timestamp
    BEFORE UPDATE ON feature_flags
    FOR EACH ROW
    EXECUTE FUNCTION update_feature_flag_timestamp();

-- Insert default feature flags
INSERT INTO feature_flags (key, name, description, enabled, rollout_percentage, targeting_rules) VALUES
    ('new-dashboard-ui', 'New Dashboard UI', 'Enable the redesigned dashboard interface', false, 0, '{}'),
    ('advanced-analytics', 'Advanced Analytics', 'Enable advanced analytics and reporting features', false, 0, '{}'),
    ('ai-risk-scoring', 'AI Risk Scoring', 'Enable AI-powered risk scoring for submissions', false, 0, '{}'),
    ('realtime-notifications', 'Real-time Notifications', 'Enable WebSocket-based real-time notifications', false, 0, '{}'),
    ('beta-api-v2', 'Beta API v2', 'Enable beta access to API version 2', false, 0, '{}'),
    ('dark-mode', 'Dark Mode', 'Enable dark mode theme option', true, 100, '{}')
ON CONFLICT (key) DO NOTHING;