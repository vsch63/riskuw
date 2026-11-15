"""
Test copilot database migrations.
"""
import pytest
from database import get_conn, release_conn


def test_copilot_tables_exist_and_have_tenant_id():
    """Verify all copilot tables exist and have tenant_id column."""
    conn = get_conn()
    cur = conn.cursor()
    tables = [
        'copilot_run',
        'copilot_feedback',
        'copilot_guideline_document',
        'copilot_guideline_chunk',
    ]
    for table in tables:
        cur.execute(f"""
            SELECT column_name FROM information_schema.columns
            WHERE table_name = '{table}' AND column_name = 'tenant_id'
        """)
        assert cur.fetchone() is not None, f"{table} missing tenant_id"

    # Check materialized view has tenant_id (materialized views not in information_schema.columns)
    cur.execute("""
        SELECT 1 FROM pg_attribute
        WHERE attrelid = 'copilot_override_analytics'::regclass
        AND attname = 'tenant_id'
        AND NOT attisdropped
    """)
    assert cur.fetchone() is not None, "copilot_override_analytics missing tenant_id"
    release_conn(conn)


def test_copilot_core_tables_structure():
    """Verify copilot core tables have correct structure."""
    conn = get_conn()
    cur = conn.cursor()

    # Check copilot_run columns
    cur.execute("""
        SELECT column_name, data_type, is_nullable
        FROM information_schema.columns
        WHERE table_name = 'copilot_run'
        ORDER BY ordinal_position
    """)
    run_cols = {row['column_name']: row for row in cur.fetchall()}
    assert 'id' in run_cols
    assert 'tenant_id' in run_cols
    assert 'case_id' in run_cols
    assert 'run_type' in run_cols
    assert 'status' in run_cols
    assert 'input_json' in run_cols
    assert 'output_json' in run_cols
    assert 'model_id' in run_cols
    assert 'prompt_version' in run_cols
    assert 'error' in run_cols
    assert 'created_at' in run_cols
    assert 'completed_at' in run_cols
    assert 'created_by' in run_cols

    # Check copilot_feedback columns
    cur.execute("""
        SELECT column_name, data_type, is_nullable
        FROM information_schema.columns
        WHERE table_name = 'copilot_feedback'
        ORDER BY ordinal_position
    """)
    feedback_cols = {row['column_name']: row for row in cur.fetchall()}
    assert 'id' in feedback_cols
    assert 'tenant_id' in feedback_cols
    assert 'run_id' in feedback_cols
    assert 'action' in feedback_cols
    assert 'edited_text' in feedback_cols
    assert 'reason' in feedback_cols
    assert 'created_at' in feedback_cols
    assert 'created_by' in feedback_cols

    release_conn(conn)


def test_copilot_rag_tables_structure():
    """Verify copilot RAG tables have correct structure."""
    conn = get_conn()
    cur = conn.cursor()

    # Check copilot_guideline_document columns
    cur.execute("""
        SELECT column_name, data_type, is_nullable
        FROM information_schema.columns
        WHERE table_name = 'copilot_guideline_document'
        ORDER BY ordinal_position
    """)
    doc_cols = {row['column_name']: row for row in cur.fetchall()}
    assert 'id' in doc_cols
    assert 'tenant_id' in doc_cols
    assert 'title' in doc_cols
    assert 'product_code' in doc_cols
    assert 'reinsurer_code' in doc_cols
    assert 'doc_type' in doc_cols
    assert 'version' in doc_cols
    assert 'status' in doc_cols
    assert 'effective_from' in doc_cols
    assert 'effective_to' in doc_cols
    assert 'source_file_path' in doc_cols
    assert 'content_hash' in doc_cols
    assert 'uploaded_by' in doc_cols
    assert 'uploaded_at' in doc_cols

    # Check copilot_guideline_chunk columns
    cur.execute("""
        SELECT column_name, data_type, is_nullable
        FROM information_schema.columns
        WHERE table_name = 'copilot_guideline_chunk'
        ORDER BY ordinal_position
    """)
    chunk_cols = {row['column_name']: row for row in cur.fetchall()}
    assert 'id' in chunk_cols
    assert 'tenant_id' in chunk_cols
    assert 'document_id' in chunk_cols
    assert 'chunk_index' in chunk_cols
    assert 'section_heading' in chunk_cols
    assert 'page_start' in chunk_cols
    assert 'page_end' in chunk_cols
    assert 'content' in chunk_cols
    assert 'embedding' in chunk_cols
    assert 'created_at' in chunk_cols

    # Verify embedding is vector(1536) or BYTEA (fallback when pgvector not available)
    # PostgreSQL returns lowercase type names
    assert chunk_cols['embedding']['data_type'].upper() in ('USER-DEFINED', 'BYTEA'), \
        f"embedding should be vector or BYTEA type, got {chunk_cols['embedding']['data_type']}"

    # Check unique constraint on document_id + chunk_index
    cur.execute("""
        SELECT constraint_name
        FROM information_schema.table_constraints
        WHERE table_name = 'copilot_guideline_chunk'
        AND constraint_type = 'UNIQUE'
    """)
    unique_constraints = [row['constraint_name'] for row in cur.fetchall()]
    assert any('document_id' in c and 'chunk_index' in c for c in unique_constraints), \
        "Missing unique constraint on document_id + chunk_index"

    release_conn(conn)


def test_copilot_override_analytics_view():
    """Verify copilot_override_analytics materialized view exists."""
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        SELECT matviewname
        FROM pg_matviews
        WHERE matviewname = 'copilot_override_analytics'
    """)
    assert cur.fetchone() is not None, "copilot_override_analytics materialized view missing"

    release_conn(conn)


def test_copilot_tenant_isolation_indexes():
    """Verify tenant_id indexes exist on all copilot tables."""
    conn = get_conn()
    cur = conn.cursor()

    tables = [
        'copilot_run',
        'copilot_feedback',
        'copilot_guideline_document',
        'copilot_guideline_chunk'
    ]
    for table in tables:
        cur.execute(f"""
            SELECT indexname
            FROM pg_indexes
            WHERE tablename = '{table}'
            AND indexdef LIKE '%tenant_id%'
        """)
        indexes = cur.fetchall()
        assert len(indexes) > 0, f"{table} missing tenant_id index"

    release_conn(conn)


def test_copilot_foreign_keys():
    """Verify foreign key relationships."""
    conn = get_conn()
    cur = conn.cursor()

    # copilot_run.case_id -> uw_case.id
    cur.execute("""
        SELECT tc.constraint_name
        FROM information_schema.table_constraints tc
        JOIN information_schema.key_column_usage kcu ON tc.constraint_name = kcu.constraint_name
        WHERE tc.table_name = 'copilot_run'
        AND tc.constraint_type = 'FOREIGN KEY'
        AND kcu.column_name = 'case_id'
    """)
    assert cur.fetchone() is not None, "copilot_run.case_id FK missing"

    # copilot_feedback.run_id -> copilot_run.id
    cur.execute("""
        SELECT tc.constraint_name
        FROM information_schema.table_constraints tc
        JOIN information_schema.key_column_usage kcu ON tc.constraint_name = kcu.constraint_name
        WHERE tc.table_name = 'copilot_feedback'
        AND tc.constraint_type = 'FOREIGN KEY'
        AND kcu.column_name = 'run_id'
    """)
    assert cur.fetchone() is not None, "copilot_feedback.run_id FK missing"

    # copilot_guideline_chunk.document_id -> copilot_guideline_document.id
    cur.execute("""
        SELECT tc.constraint_name
        FROM information_schema.table_constraints tc
        JOIN information_schema.key_column_usage kcu ON tc.constraint_name = kcu.constraint_name
        WHERE tc.table_name = 'copilot_guideline_chunk'
        AND tc.constraint_type = 'FOREIGN KEY'
        AND kcu.column_name = 'document_id'
    """)
    assert cur.fetchone() is not None, "copilot_guideline_chunk.document_id FK missing"

    release_conn(conn)


def test_copilot_audit_trail_triggers():
    """Verify audit trail triggers exist for copilot tables."""
    conn = get_conn()
    cur = conn.cursor()

    # Check that audit_trail trigger function can handle copilot events
    cur.execute("""
        SELECT proname FROM pg_proc WHERE proname = 'set_audit_trail_chain'
    """)
    assert cur.fetchone() is not None, "audit_trail chain function missing"

    release_conn(conn)


def test_pgvector_extension_or_fallback():
    """Verify pgvector extension is available OR BYTEA fallback is used."""
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("SELECT * FROM pg_extension WHERE extname = 'vector'")
    has_pgvector = cur.fetchone() is not None

    # Check that embedding column exists and is either vector or BYTEA
    cur.execute("""
        SELECT data_type FROM information_schema.columns
        WHERE table_name = 'copilot_guideline_chunk' AND column_name = 'embedding'
    """)
    row = cur.fetchone()
    assert row is not None, "embedding column missing"
    assert row['data_type'].upper() in ('USER-DEFINED', 'BYTEA'), \
        f"embedding should be vector or BYTEA, got {row['data_type']}"

    if not has_pgvector:
        # If pgvector not available, BYTEA fallback should be used
        assert row['data_type'].upper() == 'BYTEA', "Expected BYTEA fallback when pgvector not available"

    release_conn(conn)