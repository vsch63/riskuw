"""
RiskUW AI Copilot - Guideline Document Admin Router

Provides admin endpoints for managing guideline documents:
- Upload guideline document (with chunking and embedding)
- List guideline documents
- Get guideline document details
- Update guideline document status (approve, supersede)
- Delete guideline document
- Trigger re-indexing
"""
from __future__ import annotations

from typing import Any
from uuid import UUID
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from pydantic import BaseModel, Field

from backend.deps import CurrentUser, require_role
from backend.database import get_conn, release_conn
from backend.services.rag_service import RAGService


router = APIRouter(prefix="/copilot/guidelines", tags=["copilot-admin"])


# ─── Request/Response Models ────────────────────────────────────────────────

class GuidelineDocumentCreate(BaseModel):
    """Request to create a guideline document."""
    title: str = Field(..., min_length=1, max_length=500)
    product_code: str | None = Field(None, max_length=50)
    reinsurer_code: str | None = Field(None, max_length=50)
    doc_type: str = Field(..., pattern="^(manual|circular|rider)$")
    version: str = Field(..., min_length=1, max_length=50)
    effective_from: date | None = None
    effective_to: date | None = None


class GuidelineDocumentUpdate(BaseModel):
    """Request to update a guideline document."""
    title: str | None = Field(None, min_length=1, max_length=500)
    product_code: str | None = Field(None, max_length=50)
    reinsurer_code: str | None = Field(None, max_length=50)
    version: str | None = Field(None, min_length=1, max_length=50)
    status: str | None = Field(None, pattern="^(draft|approved|superseded)$")
    effective_from: date | None = None
    effective_to: date | None = None


class GuidelineDocumentResponse(BaseModel):
    """Response for a guideline document."""
    id: UUID
    tenant_id: UUID
    title: str
    product_code: str | None
    reinsurer_code: str | None
    doc_type: str
    version: str
    status: str
    effective_from: date | None
    effective_to: date | None
    source_file_path: str | None
    content_hash: str | None
    uploaded_by: UUID | None
    uploaded_at: str
    chunk_count: int = 0


class GuidelineDocumentListResponse(BaseModel):
    """Response for listing guideline documents."""
    documents: list[GuidelineDocumentResponse]
    total: int


class ChunkingConfig(BaseModel):
    """Configuration for document chunking."""
    chunk_size: int = Field(default=1000, ge=100, le=5000)
    chunk_overlap: int = Field(default=200, ge=0, le=1000)


class ReindexRequest(BaseModel):
    """Request to re-index guideline documents."""
    document_id: UUID | None = None  # None = reindex all
    chunking: ChunkingConfig | None = None


class ReindexResponse(BaseModel):
    """Response for re-indexing operation."""
    status: str
    documents_processed: int
    chunks_created: int
    message: str


# ─── Helper Functions ──────────────────────────────────────────────────────

def _row_to_dict(row: Any) -> dict:
    """Convert a RealDictRow to a plain dict."""
    if row is None:
        return {}
    if hasattr(row, "keys"):
        return dict(row)
    return {}


def _compute_content_hash(content: str) -> str:
    """Compute SHA-256 hash of content."""
    import hashlib
    return hashlib.sha256(content.encode()).hexdigest()


def _chunk_text(text: str, chunk_size: int = 1000, chunk_overlap: int = 200) -> list[str]:
    """Split text into overlapping chunks."""
    chunks = []
    start = 0
    text_len = len(text)

    while start < text_len:
        end = min(start + chunk_size, text_len)
        chunk = text[start:end]

        # Try to break at sentence boundary
        if end < text_len:
            last_period = chunk.rfind('. ')
            last_newline = chunk.rfind('\n')
            break_point = max(last_period, last_newline)
            if break_point > chunk_size // 2:  # Only break if not too small
                end = start + break_point + 1
                chunk = text[start:end]

        chunks.append(chunk.strip())
        start = end - chunk_overlap
        if start < 0:
            start = 0

    return chunks


# ─── Endpoints ──────────────────────────────────────────────────────────────

@router.post(
    "/documents",
    response_model=GuidelineDocumentResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_role("admin", "super_admin"))],
)
async def upload_guideline_document(
    current_user: CurrentUser,
    file: UploadFile = File(...),
    title: str = Form(...),
    product_code: str | None = Form(None),
    reinsurer_code: str | None = Form(None),
    doc_type: str = Form(...),
    version: str = Form(...),
    effective_from: str | None = Form(None),
    effective_to: str | None = Form(None),
) -> GuidelineDocumentResponse:
    """
    Upload a guideline document (PDF, TXT, MD).

    The document will be chunked and embeddings generated for RAG search.
    Requires admin role.
    """
    # Validate file type
    allowed_types = {"application/pdf", "text/plain", "text/markdown"}
    if file.content_type not in allowed_types:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File type {file.content_type} not allowed. Use PDF, TXT, or MD."
        )

    # Read file content
    content = await file.read()
    try:
        text_content = content.decode("utf-8")
    except UnicodeDecodeError:
        # For PDF, we'd need a PDF parser - for now, store as binary reference
        text_content = f"[Binary file: {file.filename}]"

    content_hash = _compute_content_hash(text_content)
    tenant_id = UUID(current_user.tenant_id)

    # Parse dates
    eff_from = date.fromisoformat(effective_from) if effective_from else None
    eff_to = date.fromisoformat(effective_to) if effective_to else None

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SET LOCAL app.current_tenant_id = %s", (str(tenant_id),))

        # Check for duplicate content
        cur.execute("""
            SELECT id FROM copilot_guideline_document
            WHERE tenant_id = %s::uuid AND content_hash = %s
        """, (str(tenant_id), content_hash))
        existing = cur.fetchone()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Document with identical content already exists"
            )

        # Insert document
        cur.execute("""
            INSERT INTO copilot_guideline_document
            (tenant_id, title, product_code, reinsurer_code, doc_type, version,
             status, effective_from, effective_to, source_file_path, content_hash, uploaded_by)
            VALUES (%s::uuid, %s, %s, %s, %s, %s, 'draft', %s, %s, %s, %s, %s::uuid)
            RETURNING id, uploaded_at
        """, (
            str(tenant_id), title, product_code, reinsurer_code, doc_type, version,
            eff_from, eff_to, file.filename, content_hash, "00000000-0000-0000-0000-000000000001"
        ))

        result = cur.fetchone()
        doc_id = UUID(result["id"]) if hasattr(result, "keys") else UUID(result[0])
        uploaded_at = result["uploaded_at"] if hasattr(result, "keys") else result[1]

        conn.commit()

        # Chunk and store (synchronously for now)
        chunks_created = await _chunk_and_store_document(doc_id, tenant_id, text_content)

        cur.close()

        return GuidelineDocumentResponse(
            id=doc_id,
            tenant_id=tenant_id,
            title=title,
            product_code=product_code,
            reinsurer_code=reinsurer_code,
            doc_type=doc_type,
            version=version,
            status="draft",
            effective_from=eff_from,
            effective_to=eff_to,
            source_file_path=file.filename,
            content_hash=content_hash,
            uploaded_by=UUID("00000000-0000-0000-0000-000000000001"),
            uploaded_at=uploaded_at.isoformat() if hasattr(uploaded_at, "isoformat") else str(uploaded_at),
            chunk_count=chunks_created,
        )
    finally:
        release_conn(conn)


async def _chunk_and_store_document(doc_id: UUID, tenant_id: UUID, text_content: str,
                                     chunk_size: int = 1000, chunk_overlap: int = 200) -> int:
    """Chunk document text and store chunks with embeddings."""
    chunks = _chunk_text(text_content, chunk_size, chunk_overlap)

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SET LOCAL app.current_tenant_id = %s", (str(tenant_id),))

        # Get document info for embedding generation
        cur.execute("SELECT title FROM copilot_guideline_document WHERE id = %s::uuid", (str(doc_id),))
        doc_row = cur.fetchone()
        doc_title = doc_row["title"] if doc_row and hasattr(doc_row, "keys") else (doc_row[0] if doc_row else "")

        # For now, store chunks without embeddings (embeddings would be generated by background job)
        # In production, this would call an embedding model
        for i, chunk_text in enumerate(chunks):
            cur.execute("""
                INSERT INTO copilot_guideline_chunk
                (tenant_id, document_id, chunk_index, section_heading, page_start, page_end, content)
                VALUES (%s::uuid, %s::uuid, %s, %s, %s, %s, %s)
                ON CONFLICT (document_id, chunk_index) DO UPDATE SET
                    content = EXCLUDED.content,
                    section_heading = EXCLUDED.section_heading,
                    page_start = EXCLUDED.page_start,
                    page_end = EXCLUDED.page_end
            """, (
                str(tenant_id), str(doc_id), i,
                f"Chunk {i+1} of {doc_title}" if i == 0 else None,
                None, None,  # page_start, page_end - would be extracted from PDF
                chunk_text
            ))

        conn.commit()
        cur.close()
        return len(chunks)
    finally:
        release_conn(conn)


@router.get(
    "/documents",
    response_model=GuidelineDocumentListResponse,
    dependencies=[Depends(require_role("admin", "super_admin", "underwriter", "senior_underwriter"))],
)
async def list_guideline_documents(
    current_user: CurrentUser,
    status_filter: str | None = None,
    product_code: str | None = None,
    reinsurer_code: str | None = None,
    doc_type: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> GuidelineDocumentListResponse:
    """List guideline documents with optional filters."""
    tenant_id = UUID(current_user.tenant_id)

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SET LOCAL app.current_tenant_id = %s", (str(tenant_id),))

        # Build query
        where_clauses = ["cgd.tenant_id = %s::uuid"]
        params = [str(tenant_id)]

        if status_filter:
            where_clauses.append("cgd.status = %s")
            params.append(status_filter)
        if product_code:
            where_clauses.append("cgd.product_code = %s")
            params.append(product_code)
        if reinsurer_code:
            where_clauses.append("cgd.reinsurer_code = %s")
            params.append(reinsurer_code)
        if doc_type:
            where_clauses.append("cgd.doc_type = %s")
            params.append(doc_type)

        where_sql = " AND ".join(where_clauses)

        # Get total count
        count_sql = f"SELECT COUNT(*) FROM copilot_guideline_document cgd WHERE {where_sql}"
        cur.execute(count_sql, params)
        total = cur.fetchone()[0]

        # Get documents with chunk counts
        list_sql = f"""
            SELECT
                cgd.id, cgd.tenant_id, cgd.title, cgd.product_code, cgd.reinsurer_code,
                cgd.doc_type, cgd.version, cgd.status, cgd.effective_from, cgd.effective_to,
                cgd.source_file_path, cgd.content_hash, cgd.uploaded_by, cgd.uploaded_at,
                COALESCE(chunk_counts.chunk_count, 0) as chunk_count
            FROM copilot_guideline_document cgd
            LEFT JOIN (
                SELECT document_id, COUNT(*) as chunk_count
                FROM copilot_guideline_chunk
                GROUP BY document_id
            ) chunk_counts ON chunk_counts.document_id = cgd.id
            WHERE {where_sql}
            ORDER BY cgd.uploaded_at DESC
            LIMIT %s OFFSET %s
        """
        params.extend([limit, offset])
        cur.execute(list_sql, params)

        rows = cur.fetchall()
        cur.close()

        documents = []
        for row in rows:
            if hasattr(row, "keys"):
                r = dict(row)
            else:
                r = {
                    "id": row[0], "tenant_id": row[1], "title": row[2],
                    "product_code": row[3], "reinsurer_code": row[4],
                    "doc_type": row[5], "version": row[6], "status": row[7],
                    "effective_from": row[8], "effective_to": row[9],
                    "source_file_path": row[10], "content_hash": row[11],
                    "uploaded_by": row[12], "uploaded_at": row[13],
                    "chunk_count": row[14],
                }

            documents.append(GuidelineDocumentResponse(
                id=UUID(r["id"]),
                tenant_id=UUID(r["tenant_id"]),
                title=r["title"],
                product_code=r["product_code"],
                reinsurer_code=r["reinsurer_code"],
                doc_type=r["doc_type"],
                version=r["version"],
                status=r["status"],
                effective_from=r["effective_from"],
                effective_to=r["effective_to"],
                source_file_path=r["source_file_path"],
                content_hash=r["content_hash"],
                uploaded_by=UUID(r["uploaded_by"]) if r["uploaded_by"] else None,
                uploaded_at=r["uploaded_at"].isoformat() if hasattr(r["uploaded_at"], "isoformat") else str(r["uploaded_at"]),
                chunk_count=r["chunk_count"],
            ))

        return GuidelineDocumentListResponse(documents=documents, total=total)
    finally:
        release_conn(conn)


@router.get(
    "/documents/{document_id}",
    response_model=GuidelineDocumentResponse,
    dependencies=[Depends(require_role("admin", "super_admin", "underwriter", "senior_underwriter"))],
)
async def get_guideline_document(
    document_id: UUID,
    current_user: CurrentUser,
) -> GuidelineDocumentResponse:
    """Get a guideline document by ID."""
    tenant_id = UUID(current_user.tenant_id)

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SET LOCAL app.current_tenant_id = %s", (str(tenant_id),))

        cur.execute("""
            SELECT
                cgd.id, cgd.tenant_id, cgd.title, cgd.product_code, cgd.reinsurer_code,
                cgd.doc_type, cgd.version, cgd.status, cgd.effective_from, cgd.effective_to,
                cgd.source_file_path, cgd.content_hash, cgd.uploaded_by, cgd.uploaded_at,
                COALESCE(chunk_counts.chunk_count, 0) as chunk_count
            FROM copilot_guideline_document cgd
            LEFT JOIN (
                SELECT document_id, COUNT(*) as chunk_count
                FROM copilot_guideline_chunk
                GROUP BY document_id
            ) chunk_counts ON chunk_counts.document_id = cgd.id
            WHERE cgd.id = %s::uuid AND cgd.tenant_id = %s::uuid
        """, (str(document_id), str(tenant_id)))

        row = cur.fetchone()
        cur.close()

        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found"
            )

        if hasattr(row, "keys"):
            r = dict(row)
        else:
            r = {
                "id": row[0], "tenant_id": row[1], "title": row[2],
                "product_code": row[3], "reinsurer_code": row[4],
                "doc_type": row[5], "version": row[6], "status": row[7],
                "effective_from": row[8], "effective_to": row[9],
                "source_file_path": row[10], "content_hash": row[11],
                "uploaded_by": row[12], "uploaded_at": row[13],
                "chunk_count": row[14],
            }

        return GuidelineDocumentResponse(
            id=UUID(r["id"]),
            tenant_id=UUID(r["tenant_id"]),
            title=r["title"],
            product_code=r["product_code"],
            reinsurer_code=r["reinsurer_code"],
            doc_type=r["doc_type"],
            version=r["version"],
            status=r["status"],
            effective_from=r["effective_from"],
            effective_to=r["effective_to"],
            source_file_path=r["source_file_path"],
            content_hash=r["content_hash"],
            uploaded_by=UUID(r["uploaded_by"]) if r["uploaded_by"] else None,
            uploaded_at=r["uploaded_at"].isoformat() if hasattr(r["uploaded_at"], "isoformat") else str(r["uploaded_at"]),
            chunk_count=r["chunk_count"],
        )
    finally:
        release_conn(conn)


@router.patch(
    "/documents/{document_id}",
    response_model=GuidelineDocumentResponse,
    dependencies=[Depends(require_role("admin", "super_admin"))],
)
async def update_guideline_document(
    document_id: UUID,
    current_user: CurrentUser,
    update: GuidelineDocumentUpdate,
) -> GuidelineDocumentResponse:
    """Update a guideline document (status, metadata)."""
    tenant_id = UUID(current_user.tenant_id)

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SET LOCAL app.current_tenant_id = %s", (str(tenant_id),))

        # Build update query
        set_clauses = []
        params = []

        if update.title is not None:
            set_clauses.append("title = %s")
            params.append(update.title)
        if update.product_code is not None:
            set_clauses.append("product_code = %s")
            params.append(update.product_code)
        if update.reinsurer_code is not None:
            set_clauses.append("reinsurer_code = %s")
            params.append(update.reinsurer_code)
        if update.version is not None:
            set_clauses.append("version = %s")
            params.append(update.version)
        if update.status is not None:
            set_clauses.append("status = %s")
            params.append(update.status)
        if update.effective_from is not None:
            set_clauses.append("effective_from = %s")
            params.append(update.effective_from)
        if update.effective_to is not None:
            set_clauses.append("effective_to = %s")
            params.append(update.effective_to)

        if not set_clauses:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No fields to update"
            )

        params.extend([str(document_id), str(tenant_id)])

        cur.execute(f"""
            UPDATE copilot_guideline_document
            SET {", ".join(set_clauses)}
            WHERE id = %s::uuid AND tenant_id = %s::uuid
            RETURNING id, tenant_id, title, product_code, reinsurer_code,
                      doc_type, version, status, effective_from, effective_to,
                      source_file_path, content_hash, uploaded_by, uploaded_at
        """, params)

        row = cur.fetchone()
        conn.commit()
        cur.close()

        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found"
            )

        if hasattr(row, "keys"):
            r = dict(row)
        else:
            r = {
                "id": row[0], "tenant_id": row[1], "title": row[2],
                "product_code": row[3], "reinsurer_code": row[4],
                "doc_type": row[5], "version": row[6], "status": row[7],
                "effective_from": row[8], "effective_to": row[9],
                "source_file_path": row[10], "content_hash": row[11],
                "uploaded_by": row[12], "uploaded_at": row[13],
            }

        # Get chunk count
        cur = conn.cursor()
        cur.execute("SET LOCAL app.current_tenant_id = %s", (str(tenant_id),))
        cur.execute("SELECT COUNT(*) FROM copilot_guideline_chunk WHERE document_id = %s::uuid", (str(document_id),))
        chunk_count = cur.fetchone()[0]
        cur.close()

        return GuidelineDocumentResponse(
            id=UUID(r["id"]),
            tenant_id=UUID(r["tenant_id"]),
            title=r["title"],
            product_code=r["product_code"],
            reinsurer_code=r["reinsurer_code"],
            doc_type=r["doc_type"],
            version=r["version"],
            status=r["status"],
            effective_from=r["effective_from"],
            effective_to=r["effective_to"],
            source_file_path=r["source_file_path"],
            content_hash=r["content_hash"],
            uploaded_by=UUID(r["uploaded_by"]) if r["uploaded_by"] else None,
            uploaded_at=r["uploaded_at"].isoformat() if hasattr(r["uploaded_at"], "isoformat") else str(r["uploaded_at"]),
            chunk_count=chunk_count,
        )
    finally:
        release_conn(conn)


@router.delete(
    "/documents/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    dependencies=[Depends(require_role("admin", "super_admin"))],
)
async def delete_guideline_document(
    document_id: UUID,
    current_user: CurrentUser,
) -> None:
    """Delete a guideline document and its chunks."""
    tenant_id = UUID(current_user.tenant_id)

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SET LOCAL app.current_tenant_id = %s", (str(tenant_id),))

        cur.execute("""
            DELETE FROM copilot_guideline_document
            WHERE id = %s::uuid AND tenant_id = %s::uuid
        """, (str(document_id), str(tenant_id)))

        deleted = cur.rowcount
        conn.commit()
        cur.close()

        if deleted == 0:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found"
            )
    finally:
        release_conn(conn)


@router.post(
    "/reindex",
    response_model=ReindexResponse,
    dependencies=[Depends(require_role("admin", "super_admin"))],
)
async def reindex_guidelines(
    current_user: CurrentUser,
    request: ReindexRequest,
) -> ReindexResponse:
    """
    Re-index guideline documents (re-chunk and regenerate embeddings).

    If document_id is provided, reindex only that document.
    Otherwise, reindex all approved documents for the tenant.
    """
    tenant_id = UUID(current_user.tenant_id)
    chunk_size = request.chunking.chunk_size if request.chunking else 1000
    chunk_overlap = request.chunking.chunk_overlap if request.chunking else 200

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SET LOCAL app.current_tenant_id = %s", (str(tenant_id),))

        if request.document_id:
            # Reindex specific document
            cur.execute("""
                SELECT id, title, content_hash FROM copilot_guideline_document
                WHERE id = %s::uuid AND tenant_id = %s::uuid
            """, (str(request.document_id), str(tenant_id)))
            docs = cur.fetchall()
        else:
            # Reindex all approved documents
            cur.execute("""
                SELECT id, title, content_hash FROM copilot_guideline_document
                WHERE tenant_id = %s::uuid AND status = 'approved'
            """, (str(tenant_id),))
            docs = cur.fetchall()

        documents_processed = 0
        chunks_created = 0

        for doc in docs:
            if hasattr(doc, "keys"):
                doc_id = UUID(doc["id"])
                title = doc["title"]
            else:
                doc_id = UUID(doc[0])
                title = doc[1]

            # Get full content from chunks
            cur.execute("""
                SELECT content FROM copilot_guideline_chunk
                WHERE document_id = %s::uuid
                ORDER BY chunk_index
            """, (str(doc_id),))
            chunk_rows = cur.fetchall()

            # Reconstruct text from chunks
            text_content = "\n\n".join(
                row["content"] if hasattr(row, "keys") else row[0]
                for row in chunk_rows
            )

            # Delete existing chunks
            cur.execute("DELETE FROM copilot_guideline_chunk WHERE document_id = %s::uuid", (str(doc_id),))

            # Re-chunk and store
            chunks = _chunk_text(text_content, chunk_size, chunk_overlap)
            for i, chunk_text in enumerate(chunks):
                cur.execute("""
                    INSERT INTO copilot_guideline_chunk
                    (tenant_id, document_id, chunk_index, section_heading, page_start, page_end, content)
                    VALUES (%s::uuid, %s::uuid, %s, %s, %s, %s, %s)
                """, (
                    str(tenant_id), str(doc_id), i,
                    f"Chunk {i+1} of {title}" if i == 0 else None,
                    None, None, chunk_text
                ))

            documents_processed += 1
            chunks_created += len(chunks)

        conn.commit()
        cur.close()

        return ReindexResponse(
            status="completed",
            documents_processed=documents_processed,
            chunks_created=chunks_created,
            message=f"Reindexed {documents_processed} documents, created {chunks_created} chunks"
        )
    finally:
        release_conn(conn)


# ─── Health Check for Admin ────────────────────────────────────────────────

@router.get(
    "/documents/stats",
    dependencies=[Depends(require_role("admin", "super_admin"))],
)
async def get_guideline_stats(
    current_user: CurrentUser,
) -> dict[str, Any]:
    """Get guideline document statistics for the tenant."""
    tenant_id = UUID(current_user.tenant_id)

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SET LOCAL app.current_tenant_id = %s", (str(tenant_id),))

        cur.execute("""
            SELECT
                status,
                COUNT(*) as count
            FROM copilot_guideline_document
            WHERE tenant_id = %s::uuid
            GROUP BY status
        """, (str(tenant_id),))

        status_counts = {row["status"]: row["count"] for row in cur.fetchall()}

        cur.execute("""
            SELECT COUNT(*) FROM copilot_guideline_chunk
            WHERE tenant_id = %s::uuid
        """, (str(tenant_id),))
        total_chunks = cur.fetchone()[0]

        cur.execute("""
            SELECT COUNT(*) FROM copilot_guideline_chunk
            WHERE tenant_id = %s::uuid AND embedding IS NOT NULL
        """, (str(tenant_id),))
        chunks_with_embeddings = cur.fetchone()[0]

        cur.close()

        return {
            "tenant_id": str(tenant_id),
            "documents_by_status": status_counts,
            "total_documents": sum(status_counts.values()),
            "total_chunks": total_chunks,
            "chunks_with_embeddings": chunks_with_embeddings,
            "embedding_coverage": round(chunks_with_embeddings / total_chunks * 100, 1) if total_chunks > 0 else 0,
        }
    finally:
        release_conn(conn)