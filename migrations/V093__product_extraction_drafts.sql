-- V093 — Product Extraction AI Onboarding: product_draft table
-- Stores extracted product configurations pending human review/approval

CREATE TABLE IF NOT EXISTS public.product_draft (
    id uuid NOT NULL DEFAULT gen_random_uuid(),
    tenant_id uuid NOT NULL,
    filename text NOT NULL,
    status text NOT NULL DEFAULT 'pending_review'
        CHECK (status IN ('pending_review', 'approved', 'rejected', 'archived')),
    extracted_json jsonb NOT NULL,
    evidence_links jsonb,
    model_version text,
    reviewer_id uuid,
    approved_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL DEFAULT now(),
    updated_at timestamp with time zone NOT NULL DEFAULT now(),
    CONSTRAINT product_draft_pkey PRIMARY KEY (id)
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_product_draft_tenant ON public.product_draft (tenant_id);
CREATE INDEX IF NOT EXISTS idx_product_draft_status ON public.product_draft (status);
CREATE INDEX IF NOT EXISTS idx_product_draft_created ON public.product_draft (created_at DESC);

-- Updated_at trigger
CREATE TRIGGER update_product_draft_updated_at
    BEFORE UPDATE ON public.product_draft
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- RLS Policy
ALTER TABLE public.product_draft ENABLE ROW LEVEL SECURITY;

CREATE POLICY product_draft_tenant_isolation ON public.product_draft
    USING (tenant_id = (current_setting('app.current_tenant_id', true))::uuid)
    WITH CHECK (tenant_id = (current_setting('app.current_tenant_id', true))::uuid);

-- Grant permissions
GRANT SELECT, INSERT, UPDATE ON public.product_draft TO uw_user;

-- Comments
COMMENT ON TABLE public.product_draft IS 'AI-extracted product configurations pending human review';
COMMENT ON COLUMN public.product_draft.extracted_json IS 'Full ProductConfigSchema as JSON';
COMMENT ON COLUMN public.product_draft.evidence_links IS 'Array of ExtractionEvidence objects with field->source mapping';
COMMENT ON COLUMN public.product_draft.status IS 'pending_review | approved | rejected | archived';