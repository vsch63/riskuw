-- V087__copilot_feature_flag.sql
-- Add copilot_enabled feature flag

INSERT INTO feature_flags (key, name, description, enabled, rollout_percentage, targeting_rules) VALUES
    ('copilot_enabled', 'AI Copilot', 'Enable AI Underwriting Copilot features', false, 0, '{}')
ON CONFLICT (key) DO NOTHING;
