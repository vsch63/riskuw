-- ════════════════════════════════════════════════════════════════════════════
-- V080__pii_field_registry_erasure_columns.sql
-- Add erasure-specific columns to pii_field_registry for Task 7 (Erasure Engine)
-- ════════════════════════════════════════════════════════════════════════════

-- Add columns needed by ErasureEngine
ALTER TABLE public.pii_field_registry
ADD COLUMN IF NOT EXISTS erasure_action VARCHAR(20) DEFAULT 'nullify',  -- 'nullify', 'hash', 'mask', 'pseudonymize', 'delete_row'
ADD COLUMN IF NOT EXISTS is_primary_key BOOLEAN DEFAULT false,
ADD COLUMN IF NOT EXISTS is_foreign_key BOOLEAN DEFAULT false,
ADD COLUMN IF NOT EXISTS references_table VARCHAR(60),
ADD COLUMN IF NOT EXISTS references_column VARCHAR(60),
ADD COLUMN IF NOT EXISTS mask_pattern VARCHAR(100),
ADD COLUMN IF NOT EXISTS is_active BOOLEAN DEFAULT true;

-- Add index for active rules lookup
CREATE INDEX IF NOT EXISTS idx_pii_registry_active ON public.pii_field_registry(is_active) WHERE is_active = true;

-- Update existing rows with sensible defaults based on pii_category/sensitivity
UPDATE public.pii_field_registry SET
    erasure_action = CASE
        WHEN pii_category IN ('IDENTITY', 'BIOMETRIC') THEN 'hash'
        WHEN pii_category = 'CONTACT' THEN 'mask'
        WHEN pii_category IN ('HEALTH', 'FINANCIAL', 'LEGAL') THEN 'nullify'
        WHEN pii_category = 'LOCATION' THEN 'nullify'
        ELSE 'nullify'
    END,
    is_primary_key = is_direct_identifier,
    is_active = true
WHERE erasure_action IS NULL OR erasure_action = 'nullify';

-- Add specific mask patterns for contact fields
UPDATE public.pii_field_registry SET
    mask_pattern = CASE
        WHEN column_name LIKE '%phone%' THEN '***-***-****'
        WHEN column_name LIKE '%email%' THEN '***@***.***'
        WHEN column_name LIKE '%ip%' THEN 'xxx.xxx.xxx.xxx'
        ELSE '****'
    END
WHERE erasure_action = 'mask' AND mask_pattern IS NULL;