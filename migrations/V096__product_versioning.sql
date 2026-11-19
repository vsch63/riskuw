-- V096: Product versioning - config snapshots
-- Creates product_version table for storing full product configuration snapshots

-- Product version snapshots
CREATE TABLE product_version (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id uuid NOT NULL REFERENCES tenant(id) ON DELETE CASCADE,
    product_code varchar(20) NOT NULL,
    version_number int NOT NULL,  -- 1, 2, 3... per product
    snapshot jsonb NOT NULL,      -- Full product config at that point
    changed_by uuid REFERENCES uw_user(id),
    change_reason text,           -- Required for audit
    created_at timestamptz DEFAULT now(),
    deleted_at timestamptz,       -- Soft delete for GC safety
    UNIQUE (tenant_id, product_code, version_number)
);
CREATE INDEX idx_product_version_lookup ON product_version(tenant_id, product_code);

-- RLS policy
ALTER TABLE product_version ENABLE ROW LEVEL SECURITY;
CREATE POLICY product_version_isolation ON product_version
    USING (tenant_id = current_setting('app.current_tenant_id')::uuid);