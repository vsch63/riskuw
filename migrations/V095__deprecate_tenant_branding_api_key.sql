-- V095: Deprecate tenant.branding and tenant.api_key_hash columns
-- Migrate any existing data to new normalized tables, then make old columns nullable

-- 1. Migrate tenant.branding jsonb → tenant_branding (only if branding has data)
-- updated_by is nullable UUID FK to uw_user, so we use NULL for migration
INSERT INTO tenant_branding (tenant_id, logo_url, primary_color, secondary_color,
                             favicon_url, company_name, support_email, updated_at, updated_by)
SELECT id,
       branding->>'logo_url',
       branding->>'primary_color',
       branding->>'secondary_color',
       branding->>'favicon_url',
       branding->>'company_name',
       branding->>'support_email',
       now(),
       NULL
FROM tenant
WHERE branding IS NOT NULL
  AND branding != '{}'::jsonb
  AND (branding->>'primary_color' IS NOT NULL
       OR branding->>'company_name' IS NOT NULL
       OR branding->>'logo_url' IS NOT NULL)
ON CONFLICT (tenant_id) DO NOTHING;

-- 2. Migrate tenant.api_key_hash → api_key (only if api_key_hash has data)
-- Note: old api_key_hash format was ruw_live_*, new format is rk_live_*
-- We'll store the old hash with a special prefix to distinguish
-- created_by is nullable UUID FK to uw_user, so we use NULL for migration
INSERT INTO api_key (tenant_id, name, key_hash, key_prefix, scopes, created_by, created_at)
SELECT id,
       'Migrated API Key',
       api_key_hash,
       'ruw_migrated_',
       '{}'::text[],
       NULL,
       now()
FROM tenant
WHERE api_key_hash IS NOT NULL
  AND api_key_hash != ''
ON CONFLICT DO NOTHING;

-- 3. Make old columns nullable (deprecate, don't drop yet for rollback safety)
-- This allows existing code that may still reference them to continue working
-- while new code uses the normalized tables
ALTER TABLE tenant ALTER COLUMN branding DROP NOT NULL;
ALTER TABLE tenant ALTER COLUMN api_key_hash DROP NOT NULL;

-- 4. Add comments to document deprecation
COMMENT ON COLUMN tenant.branding IS 'DEPRECATED: Use tenant_branding table instead. Will be removed in future version.';
COMMENT ON COLUMN tenant.api_key_hash IS 'DEPRECATED: Use api_key table instead. Will be removed in future version.';