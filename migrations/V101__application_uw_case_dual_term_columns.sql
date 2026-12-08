-- ============================================================
-- V101__application_uw_case_dual_term_columns.sql
-- Add benefit_term_yrs and premium_term_yrs columns to application and uw_case tables.
-- These columns are written by canonical_case.py persistence but were never added via migration.
-- Idempotent — re-apply-safe.
-- ============================================================

-- Add to application table
ALTER TABLE public.application
    ADD COLUMN IF NOT EXISTS benefit_term_yrs integer;

ALTER TABLE public.application
    ADD COLUMN IF NOT EXISTS premium_term_yrs integer;

COMMENT ON COLUMN public.application.benefit_term_yrs IS 'Benefit term in years (coverage period)';
COMMENT ON COLUMN public.application.premium_term_yrs IS 'Premium term in years (premium paying period)';

-- Add to uw_case table
ALTER TABLE public.uw_case
    ADD COLUMN IF NOT EXISTS benefit_term_yrs integer;

ALTER TABLE public.uw_case
    ADD COLUMN IF NOT EXISTS premium_term_yrs integer;

COMMENT ON COLUMN public.uw_case.benefit_term_yrs IS 'Benefit term in years (coverage period)';
COMMENT ON COLUMN public.uw_case.premium_term_yrs IS 'Premium term in years (premium paying period)';