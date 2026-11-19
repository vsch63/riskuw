-- ═══════════════════════════════════════════════════════════════════════════════
-- V094__tenant_self_service.sql
-- Sprint 2: Tenant Self-Service — New tables for branding, API keys, and user invites
-- ═══════════════════════════════════════════════════════════════════════════════

-- Tenant branding (new table)
CREATE TABLE IF NOT EXISTS tenant_branding (
    tenant_id uuid PRIMARY KEY REFERENCES tenant(id) ON DELETE CASCADE,
    logo_url text,
    primary_color varchar(7),      -- #hex
    secondary_color varchar(7),
    favicon_url text,
    company_name varchar(120),
    support_email varchar(255),
    updated_at timestamptz DEFAULT now(),
    updated_by uuid REFERENCES uw_user(id)
);

-- API keys (new normalized table - replaces tenant.api_key_hash)
CREATE TABLE IF NOT EXISTS api_key (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id uuid NOT NULL REFERENCES tenant(id) ON DELETE CASCADE,
    name varchar(120) NOT NULL,
    key_hash varchar(255) NOT NULL,  -- bcrypt
    key_prefix varchar(12) NOT NULL, -- rk_live_abc123
    scopes text[] NOT NULL DEFAULT '{}',
    expires_at timestamptz,
    last_used_at timestamptz,
    revoked_at timestamptz,
    created_by uuid REFERENCES uw_user(id),
    created_at timestamptz DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_api_key_tenant ON api_key(tenant_id);

-- Tenant user invites (extend uw_user)
ALTER TABLE uw_user ADD COLUMN IF NOT EXISTS invited_at timestamptz;
ALTER TABLE uw_user ADD COLUMN IF NOT EXISTS invited_by uuid REFERENCES uw_user(id);
ALTER TABLE uw_user ADD COLUMN IF NOT EXISTS must_change_password boolean DEFAULT false;

-- RLS policies
ALTER TABLE tenant_branding ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS tenant_branding_isolation ON tenant_branding;
CREATE POLICY tenant_branding_isolation ON tenant_branding
    USING (tenant_id = current_setting('app.current_tenant_id')::uuid);

ALTER TABLE api_key ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS api_key_isolation ON api_key;
CREATE POLICY api_key_isolation ON api_key
    USING (tenant_id = current_setting('app.current_tenant_id')::uuid);

-- Grant permissions
GRANT SELECT, INSERT, UPDATE, DELETE ON tenant_branding TO uw_user;
GRANT SELECT, INSERT, UPDATE, DELETE ON api_key TO uw_user;