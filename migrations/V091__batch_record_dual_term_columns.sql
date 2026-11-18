-- V091__batch_record_dual_term_columns.sql
-- Add benefit_term_yrs and premium_term_yrs columns to batch_record table

ALTER TABLE batch_record
  ADD COLUMN IF NOT EXISTS benefit_term_yrs integer,
  ADD COLUMN IF NOT EXISTS premium_term_yrs integer;

-- Add comments for documentation
COMMENT ON COLUMN batch_record.benefit_term_yrs IS 'Benefit term in years (coverage period)';
COMMENT ON COLUMN batch_record.premium_term_yrs IS 'Premium term in years (premium paying period)';

-- Also add to batch_job_records if it exists
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_name = 'batch_job_records') THEN
        ALTER TABLE batch_job_records
          ADD COLUMN IF NOT EXISTS benefit_term_yrs integer,
          ADD COLUMN IF NOT EXISTS premium_term_yrs integer;
    END IF;
END $$;