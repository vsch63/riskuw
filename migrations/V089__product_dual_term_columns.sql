-- V089 — Add benefit_term_yrs and premium_term_yrs columns to products table
-- These columns store the benefit term (coverage period) and premium term (premium paying period) in years
-- as integers, for use in evaluate screen, batch processing, and product configuration

ALTER TABLE products
  ADD COLUMN IF NOT EXISTS benefit_term_yrs integer,
  ADD COLUMN IF NOT EXISTS premium_term_yrs integer;

-- Add comments for documentation
COMMENT ON COLUMN products.benefit_term_yrs IS 'Benefit term in years (coverage period)';
COMMENT ON COLUMN products.premium_term_yrs IS 'Premium term in years (premium paying period)';

-- Migrate existing data from benefit_terms/premium_terms text columns if they contain single integer values
UPDATE products
SET benefit_term_yrs = benefit_terms::int
WHERE benefit_terms ~ '^\d+$';

UPDATE products
SET premium_term_yrs = premium_terms::int
WHERE premium_terms ~ '^\d+$';

-- For products where premium_term_yrs is null, default to benefit_term_yrs (common case where they're the same)
UPDATE products
SET premium_term_yrs = benefit_term_yrs
WHERE premium_term_yrs IS NULL AND benefit_term_yrs IS NOT NULL;