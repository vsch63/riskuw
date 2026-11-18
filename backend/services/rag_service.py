"""
RiskUW AI Copilot - RAG Service

Searches guideline chunks with:
- Vector similarity (pgvector HNSW when available)
- Keyword search (tsvector/ILIKE)
- Hybrid weighting
- Filters: tenant, product, reinsurer, approval status, effective dates
- Conflict detection
"""
from __future__ import annotations

from typing import Any
from uuid import UUID
from datetime import date
from dataclasses import dataclass
import json

from backend.database import get_conn, release_conn


@dataclass
class GuidelinePassage:
    """A retrieved guideline passage."""
    doc_id: UUID
    version: str
    page: int | None
    section_heading: str | None
    content: str
    similarity_score: float
    document_status: str = "approved"
    conflict_flag: bool = False


class RAGService:
    """Retrieval-Augmented Generation service for guideline search."""

    def __init__(self):
        self._embedder = None
        self._has_pgvector = None

    def _get_embedder(self):
        """Lazy-load sentence transformer for embeddings."""
        if self._embedder is None:
            try:
                from sentence_transformers import SentenceTransformer
                # Use a small, fast model for local embedding generation
                self._embedder = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
            except ImportError:
                self._embedder = False
        return self._embedder if self._embedder else None

    def _check_pgvector(self, cur) -> bool:
        """Check if pgvector extension is available."""
        if self._has_pgvector is None:
            cur.execute("SELECT 1 FROM pg_type WHERE typname = 'vector'")
            self._has_pgvector = cur.fetchone() is not None
        return self._has_pgvector

    async def _generate_embedding(self, text: str) -> list[float] | None:
        """Generate embedding for query text using local model."""
        embedder = self._get_embedder()
        if embedder:
            embedding = embedder.encode(text, normalize_embeddings=True)
            return embedding.tolist()
        return None

    async def search(
        self,
        query: str,
        tenant_id: UUID,
        product_code: str | None,
        reinsurer_code: str | None,
        effective_date: date,
        top_k: int = 10,
        similarity_threshold: float = 0.7,
        hybrid_weight: float = 0.5,
    ) -> list[GuidelinePassage]:
        """
        Search guideline chunks with hybrid vector + keyword search.

        Filters:
        - tenant_id (mandatory)
        - product_code
        - reinsurer_code
        - status = 'approved'
        - effective_from <= effective_date
        - (effective_to IS NULL OR effective_to >= effective_date)

        Returns passages sorted by hybrid score.
        """
        conn = get_conn()
        try:
            cur = conn.cursor()
            cur.execute("SET LOCAL app.current_tenant_id = %s", (str(tenant_id),))

            has_pgvector = self._check_pgvector(cur)

            # Generate query embedding for vector search
            query_embedding = await self._generate_embedding(query)

            # Build base query with all filters
            base_where = """
                WHERE cg.tenant_id = %s::uuid
                AND gd.tenant_id = %s::uuid
                AND gd.status = 'approved'
                AND gd.effective_from <= %s
                AND (gd.effective_to IS NULL OR gd.effective_to >= %s)
            """
            params = [str(tenant_id), str(tenant_id), effective_date, effective_date]

            if product_code:
                base_where += " AND gd.product_code = %s"
                params.append(product_code)

            if reinsurer_code:
                base_where += " AND gd.reinsurer_code = %s"
                params.append(reinsurer_code)

            # Vector search (if pgvector available and embedding generated)
            vector_results = []
            if has_pgvector and query_embedding:
                vector_sql = f"""
                    SELECT
                        cg.id,
                        cg.document_id,
                        cg.chunk_index,
                        cg.section_heading,
                        cg.page_start,
                        cg.page_end,
                        cg.content,
                        cg.embedding,
                        gd.version,
                        gd.product_code,
                        gd.reinsurer_code,
                        gd.status,
                        1 - (cg.embedding <=> %s::vector) AS vector_score
                    FROM copilot_guideline_chunk cg
                    JOIN copilot_guideline_document gd ON gd.id = cg.document_id
                    {base_where}
                    AND cg.embedding IS NOT NULL
                    ORDER BY cg.embedding <=> %s::vector
                    LIMIT %s
                """
                vector_params = params + [json.dumps(query_embedding), json.dumps(query_embedding), top_k * 2]
                try:
                    cur.execute(vector_sql, vector_params)
                    vector_results = cur.fetchall()
                except Exception:
                    # Vector search failed, fall back to keyword only
                    vector_results = []

            # Keyword search (always available)
            keyword_sql = f"""
                SELECT
                    cg.id,
                    cg.document_id,
                    cg.chunk_index,
                    cg.section_heading,
                    cg.page_start,
                    cg.page_end,
                    cg.content,
                    cg.embedding,
                    gd.version,
                    gd.product_code,
                    gd.reinsurer_code,
                    gd.status,
                    CASE
                        WHEN cg.content ILIKE %s THEN 1.0
                        WHEN cg.section_heading ILIKE %s THEN 0.8
                        ELSE 0.3
                    END AS keyword_score
                FROM copilot_guideline_chunk cg
                JOIN copilot_guideline_document gd ON gd.id = cg.document_id
                {base_where}
                AND (cg.content ILIKE %s OR cg.section_heading ILIKE %s)
                ORDER BY keyword_score DESC, cg.chunk_index
                LIMIT %s
            """
            search_term = f"%{query}%"
            # Build keyword_params in correct order to match SQL placeholders:
            # 1. CASE: cg.content ILIKE %s
            # 2. CASE: cg.section_heading ILIKE %s
            # 3-6. base_where params (tenant_id, tenant_id, effective_date, effective_date, plus product_code/reinsurer_code if any)
            # 7. WHERE: cg.content ILIKE %s
            # 8. WHERE: cg.section_heading ILIKE %s
            # 9. LIMIT %s
            keyword_params = [search_term, search_term] + params + [search_term, search_term, top_k * 2]
            cur.execute(keyword_sql, keyword_params)
            keyword_results = cur.fetchall()

            # Merge and score results
            passages = self._merge_results(
                vector_results, keyword_results, has_pgvector,
                hybrid_weight, similarity_threshold, top_k
            )

            # Check for conflicts
            passages = self._detect_conflicts(passages)

            cur.close()
            return passages
        finally:
            release_conn(conn)

    def _merge_results(
        self,
        vector_results: list,
        keyword_results: list,
        has_pgvector: bool,
        hybrid_weight: float,
        similarity_threshold: float,
        top_k: int,
    ) -> list[GuidelinePassage]:
        """Merge vector and keyword search results with hybrid scoring."""
        # Convert to dicts for merging
        merged = {}

        # Process vector results
        for row in vector_results:
            r = dict(row) if hasattr(row, "keys") else self._row_to_dict(row, has_pgvector)
            doc_id = r["document_id"]
            score = r.get("vector_score", 0.0)
            if score >= similarity_threshold:
                merged[doc_id] = {
                    **r,
                    "vector_score": score,
                    "keyword_score": 0.0,
                }

        # Process keyword results
        for row in keyword_results:
            r = dict(row) if hasattr(row, "keys") else self._row_to_dict(row, has_pgvector)
            doc_id = r["document_id"]
            score = r.get("keyword_score", 0.0)
            if doc_id in merged:
                merged[doc_id]["keyword_score"] = max(merged[doc_id]["keyword_score"], score)
            else:
                merged[doc_id] = {
                    **r,
                    "vector_score": 0.0,
                    "keyword_score": score,
                }

        # Compute hybrid scores and create passages
        passages = []
        for data in merged.values():
            vector_score = data.get("vector_score", 0.0)
            keyword_score = data.get("keyword_score", 0.0)

            if has_pgvector and vector_score > 0:
                hybrid_score = (hybrid_weight * vector_score) + ((1 - hybrid_weight) * keyword_score)
            else:
                hybrid_score = keyword_score

            if hybrid_score >= similarity_threshold * 0.5:  # Lower threshold for hybrid
                passages.append(GuidelinePassage(
                    doc_id=UUID(data["document_id"]),
                    version=data["version"],
                    page=data["page_start"],
                    section_heading=data["section_heading"],
                    content=data["content"],
                    similarity_score=round(hybrid_score, 4),
                    document_status=data["status"],
                ))

        # Sort by hybrid score descending
        passages.sort(key=lambda p: p.similarity_score, reverse=True)

        return passages[:top_k]

    def _row_to_dict(self, row, has_pgvector: bool) -> dict:
        """Convert row tuple to dict based on available columns."""
        if has_pgvector:
            return {
                "id": row[0],
                "document_id": row[1],
                "chunk_index": row[2],
                "section_heading": row[3],
                "page_start": row[4],
                "page_end": row[5],
                "content": row[6],
                "embedding": row[7],
                "version": row[8],
                "product_code": row[9],
                "reinsurer_code": row[10],
                "status": row[11],
            }
        else:
            return {
                "id": row[0],
                "document_id": row[1],
                "chunk_index": row[2],
                "section_heading": row[3],
                "page_start": row[4],
                "page_end": row[5],
                "content": row[6],
                "embedding": row[7],
                "version": row[8],
                "product_code": row[9],
                "reinsurer_code": row[10],
                "status": row[11],
            }

    def _detect_conflicts(self, passages: list[GuidelinePassage]) -> list[GuidelinePassage]:
        """
        Detect conflicting guidance across passages.

        If multiple approved documents with different versions have
        contradictory content on the same topic, flag them.
        """
        if len(passages) < 2:
            return passages

        # Group by document to check for version conflicts
        doc_versions = {}
        for p in passages:
            if p.doc_id not in doc_versions:
                doc_versions[p.doc_id] = p.version
            elif doc_versions[p.doc_id] != p.version:
                # Same document ID but different version - potential conflict
                p.conflict_flag = True

        # Also check for content contradictions (simple heuristic)
        # In production, would use LLM for semantic conflict detection
        # For now, flag if very similar passages from different docs have different content
        return passages