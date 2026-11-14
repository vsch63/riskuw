-- V079__tenant_retention_overrides.sql
-- Tenant-specific retention overrides for DPDP/IRDAI compliance
-- Allows tenants to configure retention for non-IRDAI-mandated tables

CREATE TABLE IF NOT EXISTS tenant_retention_overrides (
    tenant_id uuid NOT NULL REFERENCES tenant(id) ON DELETE CASCADE,
    table_name text NOT NULL,
    retention_years integer NOT NULL CHECK (retention_years >= 1 AND retention_years <= 25),
    updated_at timestamptz NOT NULL DEFAULT now(),
    updated_by uuid REFERENCES uw_user(id),
    PRIMARY KEY (tenant_id, table_name)
);

COMMENT ON TABLE tenant_retention_overrides IS 'Tenant-configurable retention overrides. IRDAI-mandated tables (policy, policy_document, uw_decision for IND/GROUP) cannot be overridden.';

COMMENT ON COLUMN tenant_retention_overrides.tenant_id IS 'Tenant this override applies to';
COMMENT ON COLUMN tenant_retention_overrides.table_name IS 'Table name (e.g., audit_event, audit_trail)';
COMMENT ON COLUMN tenant_retention_overrides.retention_years IS 'Retention period in years (1-25)';
COMMENT ON COLUMN tenant_retention_overrides.updated_at IS 'When this override was last updated';
COMMENT ON COLUMN tenant_retention_overrides.updated_by IS 'User who updated this override';

-- Index for lookups
CREATE INDEX IF NOT EXISTS idx_tenant_retention_overrides_tenant ON tenant_retention_overrides(tenant_id);

-- RLS policy: tenants can only see their own overrides, super_admin sees all
ALTER TABLE tenant_retention_overrides ENABLE ROW LEVEL SECURITY;

CREATE POLICY tenant_retention_tenant_isolation ON tenant_retention_overrides
    USING (
        tenant_id = current_setting('app.current_tenant_id')::uuid
        OR current_setting('app.current_user_roles')::text LIKE '%super_admin%'
    );

-- Grant permissions
GRANT SELECT, INSERT, UPDATE ON tenant_retention_overrides TO riskuw_app;