-- V102: UW Scales Enhancement for Industry-Standard Underwriting
-- Adds configurable fields to support 25+ industry-standard underwriting scales
-- Phase 2: Underwriting Scales Enhancement

-- 1. Add new columns to uw_rate_scale
ALTER TABLE uw_rate_scale
    ADD COLUMN IF NOT EXISTS insurance_category VARCHAR(20),
    ADD COLUMN IF NOT EXISTS applicable_product_types JSONB DEFAULT '[]'::jsonb,
    ADD COLUMN IF NOT EXISTS rating_system VARCHAR(30),
    ADD COLUMN IF NOT EXISTS version INTEGER DEFAULT 1,
    ADD COLUMN IF NOT EXISTS insurer_overrides JSONB DEFAULT '{}'::jsonb,
    ADD COLUMN IF NOT EXISTS audit_history JSONB DEFAULT '[]'::jsonb,
    ADD COLUMN IF NOT EXISTS created_by_override VARCHAR(80) DEFAULT 'enhancement_seed';

-- 2. Add check constraints for new columns
ALTER TABLE uw_rate_scale
    ADD CONSTRAINT chk_insurance_category 
        CHECK (insurance_category IS NULL OR insurance_category IN ('INDIVIDUAL', 'GROUP', 'CREDIT_LIFE'));

ALTER TABLE uw_rate_scale
    ADD CONSTRAINT chk_rating_system
        CHECK (rating_system IS NULL OR rating_system IN (
            'STANDARD', 'PREFERRED', 'SUBSTANDARD', 'TABLE_RATED',
            'FLAT_EXTRA', 'PERCENTAGE_EXTRA', 'TEMP_EXTRA', 'PERM_EXTRA',
            'POSTPONE', 'DECLINE', 'REFERRAL_MEDICAL', 'REFERRAL_FINANCIAL', 'REFERRAL_MANUAL'
        ));

-- 3. Add new columns to uw_scale_tranche
ALTER TABLE uw_scale_tranche
    ADD COLUMN IF NOT EXISTS rating_category VARCHAR(30),
    ADD COLUMN IF NOT EXISTS rating_factor NUMERIC(10,4),
    ADD COLUMN IF NOT EXISTS underwriting_outcome VARCHAR(30),
    ADD COLUMN IF NOT EXISTS referral_condition JSONB;

-- 4. Add check constraint for underwriting_outcome
ALTER TABLE uw_scale_tranche
    ADD CONSTRAINT chk_underwriting_outcome
        CHECK (underwriting_outcome IS NULL OR underwriting_outcome IN (
            'STANDARD', 'PREFERRED', 'SUBSTANDARD',
            'TABLE_1', 'TABLE_2', 'TABLE_3', 'TABLE_4', 'TABLE_5',
            'TABLE_6', 'TABLE_7', 'TABLE_8', 'TABLE_9', 'TABLE_10',
            'TABLE_11', 'TABLE_12', 'TABLE_13', 'TABLE_14', 'TABLE_15', 'TABLE_16',
            'FLAT_EXTRA', 'PERCENTAGE_EXTRA', 'TEMP_EXTRA', 'PERM_EXTRA',
            'POSTPONE', 'DECLINE', 'REFERRAL_MEDICAL', 'REFERRAL_FINANCIAL', 'REFERRAL_MANUAL'
        ));

-- 5. Add indexes for new query patterns
CREATE INDEX IF NOT EXISTS idx_uw_rate_scale_insurance_category 
    ON uw_rate_scale (insurance_category) 
    WHERE insurance_category IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_uw_rate_scale_rating_system 
    ON uw_rate_scale (rating_system) 
    WHERE rating_system IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_uw_scale_tranche_rating_category 
    ON uw_scale_tranche (rating_category) 
    WHERE rating_category IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_uw_scale_tranche_underwriting_outcome 
    ON uw_scale_tranche (underwriting_outcome) 
    WHERE underwriting_outcome IS NOT NULL;

-- 6. Add GIN index for JSONB queries
CREATE INDEX IF NOT EXISTS idx_uw_rate_scale_applicable_products 
    ON uw_rate_scale USING GIN (applicable_product_types);

CREATE INDEX IF NOT EXISTS idx_uw_rate_scale_insurer_overrides 
    ON uw_rate_scale USING GIN (insurer_overrides);

-- 7. Update existing scales to have default values
UPDATE uw_rate_scale 
SET 
    insurance_category = CASE 
        WHEN scale_type = 'UW' THEN 'INDIVIDUAL'
        ELSE 'INDIVIDUAL'
    END,
    applicable_product_types = CASE 
        WHEN scale_type = 'UW' THEN '["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT"]'::jsonb
        ELSE '["INDIVIDUAL_TERM", "WHOLE_LIFE", "ENDOWMENT"]'::jsonb
    END,
    rating_system = 'STANDARD',
    version = 1
WHERE insurance_category IS NULL;

-- 8. Add comment for documentation
COMMENT ON COLUMN uw_rate_scale.insurance_category IS 'Insurance category: INDIVIDUAL, GROUP, CREDIT_LIFE';
COMMENT ON COLUMN uw_rate_scale.applicable_product_types IS 'JSON array of product types this scale applies to';
COMMENT ON COLUMN uw_rate_scale.rating_system IS 'Rating system: STANDARD, PREFERRED, SUBSTANDARD, TABLE_RATED, FLAT_EXTRA, PERCENTAGE_EXTRA, TEMP_EXTRA, PERM_EXTRA, POSTPONE, DECLINE, REFERRAL_MEDICAL, REFERRAL_FINANCIAL, REFERRAL_MANUAL';
COMMENT ON COLUMN uw_rate_scale.version IS 'Version number for configuration management';
COMMENT ON COLUMN uw_rate_scale.insurer_overrides IS 'JSON object for insurer-specific threshold overrides';
COMMENT ON COLUMN uw_rate_scale.audit_history IS 'JSON array of configuration change audit trail';
COMMENT ON COLUMN uw_scale_tranche.rating_category IS 'Rating category within the scale (e.g., PREFERRED, STANDARD, TABLE_1)';
COMMENT ON COLUMN uw_scale_tranche.rating_factor IS 'Multiplier factor for this rating category';
COMMENT ON COLUMN uw_scale_tranche.underwriting_outcome IS 'Underwriting decision outcome for this tranche';
COMMENT ON COLUMN uw_scale_tranche.referral_condition IS 'JSON conditions that trigger referral';
