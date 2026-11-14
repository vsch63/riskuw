-- ============================================================
-- V077__application_add_broker_columns.sql
-- Add broker tracking columns to application table.
-- These columns were added to the EvaluateRequest model and
-- canonical_case persistence but the DB columns were missing.
-- Idempotent — re-apply-safe.
-- ============================================================

ALTER TABLE public.application
    ADD COLUMN IF NOT EXISTS broker_id VARCHAR(100);

ALTER TABLE public.application
    ADD COLUMN IF NOT EXISTS broker_name VARCHAR(200);

ALTER TABLE public.application
    ADD COLUMN IF NOT EXISTS broker_code VARCHAR(100);

COMMENT ON COLUMN public.application.broker_id IS 'Broker identifier for commission tracking';
COMMENT ON COLUMN public.application.broker_name IS 'Broker name for display and audit';
COMMENT ON COLUMN public.application.broker_code IS 'Broker code for commission systems';