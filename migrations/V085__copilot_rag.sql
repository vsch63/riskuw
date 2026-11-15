-- V085__copilot_rag.sql
-- RAG tables for RiskUW AI Copilot guideline retrieval

-- Ensure pgvector extension is available (also created in V084)
CREATE EXTENSION IF NOT EXISTS vector;

-- copilot_guideline_document: Stores guideline documents (manuals, circulars, riders)
CREATE TABLE copilot_guideline_document (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL,
    title VARCHAR(500) NOT NULL,
    product_code VARCHAR(50),
    reinsurer_code VARCHAR(50),
    doc_type VARCHAR(20) NOT NULL CHECK (doc_type IN ('manual', 'circular', 'rider')),
    version VARCHAR(50) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'approved', 'superseded')),
    effective_from DATE,
    effective_to DATE,
    source_file_path VARCHAR(1000),
    content_hash CHAR(64), -- SHA-256 of document content
    uploaded_by UUID REFERENCES uw_user(id),
    uploaded_at TIMESTAMPTZ DEFAULT NOW() NOT NULL
);

-- Indexes for copilot_guideline_document
CREATE INDEX idx_copilot_guideline_document_tenant ON copilot_guideline_document(tenant_id);
CREATE INDEX idx_copilot_guideline_document_tenant_status ON copilot_guideline_document(tenant_id, status);
CREATE INDEX idx_copilot_guideline_document_tenant_product ON copilot_guideline_document(tenant_id, product_code);
CREATE INDEX idx_copilot_guideline_document_tenant_reinsurer ON copilot_guideline_document(tenant_id, reinsurer_code);
CREATE INDEX idx_copilot_guideline_document_content_hash ON copilot_guideline_document(content_hash);
CREATE INDEX idx_copilot_guideline_document_effective ON copilot_guideline_document(effective_from, effective_to);

-- copilot_guideline_chunk: Stores document chunks with embeddings for vector search
CREATE TABLE copilot_guideline_chunk (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL,
    document_id UUID NOT NULL REFERENCES copilot_guideline_document(id) ON DELETE CASCADE,
    chunk_index INT NOT NULL,
    section_heading VARCHAR(500),
    page_start INT,
    page_end INT,
    content TEXT NOT NULL,
    embedding VECTOR(1536), -- pgvector embedding for semantic search
    created_at TIMESTAMPTZ DEFAULT NOW() NOT NULL,
    -- Unique constraint: one chunk per index per document
    UNIQUE (document_id, chunk_index)
);

-- Indexes for copilot_guideline_chunk
CREATE INDEX idx_copilot_guideline_chunk_tenant ON copilot_guideline_chunk(tenant_id);
CREATE INDEX idx_copilot_guideline_chunk_document ON copilot_guideline_chunk(document_id);
CREATE INDEX idx_copilot_guideline_chunk_tenant_document ON copilot_guideline_chunk(tenant_id, document_id);

-- pgvector HNSW index for fast approximate nearest neighbor search
-- Using cosine distance for text embeddings
CREATE INDEX idx_copilot_guideline_chunk_embedding
    ON copilot_guideline_chunk
    USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

-- Alternative IVFFlat index (commented out - HNSW preferred for most cases)
-- CREATE INDEX idx_copilot_guideline_chunk_embedding_ivfflat
--     ON copilot_guideline_chunk
--     USING ivfflat (embedding vector_cosine_ops)
--     WITH (lists = 100);

-- Function to search guideline chunks by vector similarity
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

-- Grant permissions
GRANT SELECT, INSERT, UPDATE, DELETE ON copilot_guideline_document TO riskuw_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON copilot_guideline_chunk TO riskuw_app;
GRANT EXECUTE ON FUNCTION search_guideline_chunks(UUID, VECTOR(1536), INT, VARCHAR, VARCHAR, VARCHAR) TO riskuw_app;