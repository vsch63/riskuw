-- V086__copilot_fixes.sql
-- Fixes for Copilot migrations:
-- 1. Add tenant_id to copilot_guideline_chunk (if missing)
-- 2. Create copilot_override_analytics materialized view
-- 3. Handle pgvector gracefully

-- 1. Add tenant_id to copilot_guideline_chunk if not exists
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns 
        WHERE table_name = 'copilot_guideline_chunk' AND column_name = 'tenant_id'
    ) THEN
        ALTER TABLE copilot_guideline_chunk ADD COLUMN tenant_id UUID NOT NULL DEFAULT '00000000-0000-0000-0000-000000000000'::uuid;
        CREATE INDEX idx_copilot_guideline_chunk_tenant ON copilot_guideline_chunk(tenant_id);
    END IF;
END $$;

-- 2. Create copilot_override_analytics materialized view if not exists
DROP MATERIALIZED VIEW IF EXISTS copilot_override_analytics;
CREATE MATERIALIZED VIEW copilot_override_analytics AS
SELECT
    cr.tenant_id,
    cr.case_id,
    cr.run_type,
    cr.id AS run_id,
    cr.model_id,
    cr.prompt_version,
    cr.created_at AS run_created_at,
    cf.action AS feedback_action,
    cf.edited_text,
    cf.reason,
    cf.created_at AS feedback_created_at,
    cf.created_by AS feedback_by,
    CASE WHEN cf.action IN ('edited', 'escalated') THEN true ELSE false END AS is_override,
    EXTRACT(EPOCH FROM (cf.created_at - cr.created_at)) AS feedback_latency_seconds
FROM copilot_run cr
LEFT JOIN copilot_feedback cf ON cf.run_id = cr.id AND cf.tenant_id = cr.tenant_id
WHERE cr.status = 'completed';

CREATE INDEX idx_copilot_override_analytics_tenant ON copilot_override_analytics(tenant_id);
CREATE INDEX idx_copilot_override_analytics_run ON copilot_override_analytics(run_id);
CREATE INDEX idx_copilot_override_analytics_override ON copilot_override_analytics(is_override);

-- Function to refresh the materialized view
CREATE OR REPLACE FUNCTION refresh_copilot_override_analytics()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    REFRESH MATERIALIZED VIEW CONCURRENTLY copilot_override_analytics;
    RETURN NULL;
END $$;

-- Triggers to auto-refresh on relevant changes
DROP TRIGGER IF EXISTS trg_copilot_run_refresh_analytics ON copilot_run;
CREATE TRIGGER trg_copilot_run_refresh_analytics
    AFTER INSERT OR UPDATE ON copilot_run
    FOR EACH STATEMENT EXECUTE FUNCTION refresh_copilot_override_analytics();

DROP TRIGGER IF EXISTS trg_copilot_feedback_refresh_analytics ON copilot_feedback;
CREATE TRIGGER trg_copilot_feedback_refresh_analytics
    AFTER INSERT OR UPDATE ON copilot_feedback
    FOR EACH STATEMENT EXECUTE FUNCTION refresh_copilot_override_analytics();

-- 3. Handle pgvector - try to create extension, if fails use BYTEA as fallback
DO $$
BEGIN
    -- Try to create pgvector extension
    BEGIN
        CREATE EXTENSION IF NOT EXISTS vector;
    EXCEPTION WHEN OTHERS THEN
        -- Extension creation failed, will use fallback
        RAISE NOTICE 'pgvector extension not available: %', SQLERRM;
    END;
END $$;

-- 4. Create copilot_guideline_chunk table if not exists (with fallback embedding type)
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_name = 'copilot_guideline_chunk') THEN
        -- Check if vector type exists
        IF EXISTS (SELECT 1 FROM pg_type WHERE typname = 'vector') THEN
            EXECUTE '
                CREATE TABLE copilot_guideline_chunk (
                    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    tenant_id UUID NOT NULL,
                    document_id UUID NOT NULL REFERENCES copilot_guideline_document(id) ON DELETE CASCADE,
                    chunk_index INT NOT NULL,
                    section_heading VARCHAR(500),
                    page_start INT,
                    page_end INT,
                    content TEXT NOT NULL,
                    embedding VECTOR(1536),
                    created_at TIMESTAMPTZ DEFAULT NOW() NOT NULL,
                    UNIQUE (document_id, chunk_index)
                )';
        ELSE
            EXECUTE '
                CREATE TABLE copilot_guideline_chunk (
                    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    tenant_id UUID NOT NULL,
                    document_id UUID NOT NULL REFERENCES copilot_guideline_document(id) ON DELETE CASCADE,
                    chunk_index INT NOT NULL,
                    section_heading VARCHAR(500),
                    page_start INT,
                    page_end INT,
                    content TEXT NOT NULL,
                    embedding BYTEA, -- fallback when pgvector not available
                    created_at TIMESTAMPTZ DEFAULT NOW() NOT NULL,
                    UNIQUE (document_id, chunk_index)
                )';
        END IF;
        
        CREATE INDEX idx_copilot_guideline_chunk_tenant ON copilot_guideline_chunk(tenant_id);
        CREATE INDEX idx_copilot_guideline_chunk_document ON copilot_guideline_chunk(document_id);
        CREATE INDEX idx_copilot_guideline_chunk_tenant_document ON copilot_guideline_chunk(tenant_id, document_id);
        
        -- Only create vector index if pgvector is available
        IF EXISTS (SELECT 1 FROM pg_type WHERE typname = 'vector') THEN
            EXECUTE 'CREATE INDEX idx_copilot_guideline_chunk_embedding ON copilot_guideline_chunk USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64)';
        END IF;
    END IF;
END $$;

-- 5. Create search_guideline_chunks function if pgvector available
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_type WHERE typname = 'vector') THEN
        CREATE OR REPLACE FUNCTION search_guideline_chunks(
            p_tenant_id UUID,
            p_embedding VECTOR(1536),
            p_limit INT DEFAULT 10,
            p_product_code VARCHAR(50) DEFAULT NULL,
            p_reinsurer_code VARCHAR(50) DEFAULT NULL,
            p_doc_type VARCHAR(20) DEFAULT NULL
        )
        RETURNS TABLE (
            chunk_id UUID,
            document_id UUID,
            chunk_index INT,
            section_heading VARCHAR(500),
            page_start INT,
            page_end INT,
            content TEXT,
            similarity FLOAT
        )
        LANGUAGE plpgsql STABLE AS $$
        BEGIN
            RETURN QUERY
            SELECT
                cgc.id AS chunk_id,
                cgc.document_id,
                cgc.chunk_index,
                cgc.section_heading,
                cgc.page_start,
                cgc.page_end,
                cgc.content,
                1 - (cgc.embedding <=> p_embedding) AS similarity
            FROM copilot_guideline_chunk cgc
            JOIN copilot_guideline_document cgd ON cgd.id = cgc.document_id
            WHERE cgc.tenant_id = p_tenant_id
              AND cgd.status = 'approved'
              AND (p_product_code IS NULL OR cgd.product_code = p_product_code)
              AND (p_reinsurer_code IS NULL OR cgd.reinsurer_code = p_reinsurer_code)
              AND (p_doc_type IS NULL OR cgd.doc_type = p_doc_type)
              AND cgc.embedding IS NOT NULL
            ORDER BY cgc.embedding <=> p_embedding
            LIMIT p_limit;
        END $$;
        
        GRANT EXECUTE ON FUNCTION search_guideline_chunks(UUID, VECTOR(1536), INT, VARCHAR, VARCHAR, VARCHAR) TO riskuw_app;
    END IF;
END $$;

-- Grant permissions on new tables
GRANT SELECT, INSERT, UPDATE, DELETE ON copilot_guideline_chunk TO riskuw_app;
GRANT SELECT ON copilot_override_analytics TO riskuw_app;
