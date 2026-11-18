"""
RiskUW AI Copilot Service

Orchestrates Copilot operations:
- Case summary generation
- Decision explanation
- Guideline Q&A
- Feedback handling
- Override analytics
"""
from __future__ import annotations

import json
from typing import Any
from uuid import UUID, uuid4
from datetime import datetime

from fastapi import Depends
from backend.database import get_conn, release_conn, get_db
from backend.services.copilot_context import build_case_context
from backend.services.copilot_config import CopilotConfig, get_copilot_config
from backend.services.error_handler import raise_not_found_error


class CopilotService:
    """Main service for AI Copilot operations."""

    def __init__(self, config: CopilotConfig | None = None):
        self.config = config

    async def _get_user_id(self, cur, username: str, tenant_id: UUID) -> str:
        """Look up user_id from username and tenant_id."""
        cur.execute("SELECT id FROM uw_user WHERE username = %s AND tenant_id = %s::uuid", (username, str(tenant_id)))
        user_row = cur.fetchone()
        if user_row:
            # RealDictRow can be accessed by key or index
            return str(user_row["id"])
        return "00000000-0000-0000-0000-000000000001"

    async def generate_summary(
        self,
        case_id: UUID,
        tenant_id: UUID,
        user: str,
    ) -> UUID:
        """
        Generate a case summary.

        Creates a copilot_run record with status 'pending',
        then processes asynchronously (or synchronously for now).
        Returns the run_id for polling.
        """
        run_id = uuid4()
        conn = get_conn()
        try:
            cur = conn.cursor()
            cur.execute("SET LOCAL app.current_tenant_id = %s", (str(tenant_id),))

            # Build case context
            context = await build_case_context(str(case_id), str(tenant_id))

            # Look up user_id from username
            user_id = await self._get_user_id(cur, user, tenant_id)

            # Store initial run record
            cur.execute("""
                INSERT INTO copilot_run (id, tenant_id, case_id, run_type, status, input_json, created_by)
                VALUES (%s::uuid, %s::uuid, %s::uuid, 'summary', 'pending', %s::jsonb, %s::uuid)
            """, (str(run_id), str(tenant_id), str(case_id),
                  json.dumps({"context": context, "user": user}),
                  user_id))

            conn.commit()
            cur.close()

            # TODO: Trigger async processing via job queue
            # For now, process synchronously
            await self._process_summary_run(run_id, tenant_id, case_id, context, user)

            return run_id
        finally:
            release_conn(conn)

    async def _process_summary_run(
        self,
        run_id: UUID,
        tenant_id: UUID,
        case_id: UUID,
        context: dict,
        user: str,
    ) -> None:
        """Process the summary generation (synchronous for now)."""
        conn = get_conn()
        try:
            cur = conn.cursor()
            cur.execute("SET LOCAL app.current_tenant_id = %s", (str(tenant_id),))

            # Update status to running
            cur.execute("""
                UPDATE copilot_run SET status = 'running' WHERE id = %s::uuid
            """, (str(run_id),))
            conn.commit()

            from backend.services.model_gateway import ModelGateway
            from backend.services.output_validator import validate_summary

            gateway = ModelGateway()
            model_config = await self.config.get_model_config(tenant_id) if self.config else {}

            try:
                output = await gateway.complete(model_config, "summary", case_context=context)
                validated = validate_summary(output, context)
                if not validated.valid:
                    raise ValueError(f"Validation failed: {validated.errors}")
                output_json = validated.validated_output
                status = "completed"
                error = None
            except Exception as e:
                output_json = {"error": str(e)}
                status = "failed"
                error = str(e)

            cur.execute("""
                UPDATE copilot_run
                SET status = %s, output_json = %s::jsonb, completed_at = now(), error = %s, model_id = %s
                WHERE id = %s::uuid
            """, (status, json.dumps(output_json), error, model_config.get("model_id"), str(run_id)))

            conn.commit()
            cur.close()
        finally:
            release_conn(conn)

    async def explain_decision(
        self,
        case_id: UUID,
        tenant_id: UUID,
        user: str,
    ) -> UUID:
        """
        Explain why a case was referred/declined.
        """
        run_id = uuid4()
        conn = get_conn()
        try:
            cur = conn.cursor()
            cur.execute("SET LOCAL app.current_tenant_id = %s", (str(tenant_id),))

            context = await build_case_context(str(case_id), str(tenant_id))

            # Look up user_id from username
            user_id = await self._get_user_id(cur, user, tenant_id)

            cur.execute("""
                INSERT INTO copilot_run (id, tenant_id, case_id, run_type, status, input_json, created_by)
                VALUES (%s::uuid, %s::uuid, %s::uuid, 'explain', 'pending', %s::jsonb, %s::uuid)
            """, (str(run_id), str(tenant_id), str(case_id),
                  json.dumps({"context": context, "user": user}),
                  user_id))

            conn.commit()
            cur.close()

            # Process synchronously for now
            await self._process_explain_run(run_id, tenant_id, case_id, context, user)

            return run_id
        finally:
            release_conn(conn)

    async def _process_explain_run(
        self,
        run_id: UUID,
        tenant_id: UUID,
        case_id: UUID,
        context: dict,
        user: str,
    ) -> None:
        """Process the explain decision run."""
        conn = get_conn()
        try:
            cur = conn.cursor()
            cur.execute("SET LOCAL app.current_tenant_id = %s", (str(tenant_id),))

            cur.execute("""
                UPDATE copilot_run SET status = 'running' WHERE id = %s::uuid
            """, (str(run_id),))
            conn.commit()

            from backend.services.model_gateway import ModelGateway
            from backend.services.output_validator import validate_explain

            gateway = ModelGateway()
            model_config = await self.config.get_model_config(tenant_id) if self.config else {}

            try:
                output = await gateway.complete(model_config, "explain", case_context=context)
                validated = validate_explain(output, context)
                if not validated.valid:
                    raise ValueError(f"Validation failed: {validated.errors}")
                output_json = validated.validated_output
                status = "completed"
                error = None
            except Exception as e:
                output_json = {"error": str(e)}
                status = "failed"
                error = str(e)

            cur.execute("""
                UPDATE copilot_run
                SET status = %s, output_json = %s::jsonb, completed_at = now(), error = %s, model_id = %s
                WHERE id = %s::uuid
            """, (status, json.dumps(output_json), error, model_config.get("model_id"), str(run_id)))

            conn.commit()
            cur.close()
        finally:
            release_conn(conn)

    async def ask_guidelines(
        self,
        question: str,
        case_id: UUID | None,
        product_code: str | None,
        reinsurer_code: str | None,
        tenant_id: UUID,
        user: str,
    ) -> dict[str, Any]:
        """
        Ask a question about underwriting guidelines.

        Uses RAG to search approved guidelines matching the context.
        """
        run_id = uuid4()
        conn = get_conn()
        try:
            cur = conn.cursor()
            cur.execute("SET LOCAL app.current_tenant_id = %s", (str(tenant_id),))

            context = {}
            if case_id:
                context = await build_case_context(str(case_id), str(tenant_id))

            # Look up user_id from username
            user_id = await self._get_user_id(cur, user, tenant_id)

            cur.execute("""
                INSERT INTO copilot_run (id, tenant_id, case_id, run_type, status, input_json, created_by)
                VALUES (%s::uuid, %s::uuid, %s::uuid, 'guideline_qa', 'pending', %s::jsonb, %s::uuid)
            """, (str(run_id), str(tenant_id), str(case_id) if case_id else None,
                  json.dumps({"question": question, "context": context, "product_code": product_code, "reinsurer_code": reinsurer_code, "user": user}),
                  user_id))

            conn.commit()
            cur.close()

            # Process synchronously for now
            return await self._process_guideline_qa_run(
                run_id, tenant_id, case_id, question, product_code, reinsurer_code, context, user
            )
        finally:
            release_conn(conn)

    async def _process_guideline_qa_run(
        self,
        run_id: UUID,
        tenant_id: UUID,
        case_id: UUID | None,
        question: str,
        product_code: str | None,
        reinsurer_code: str | None,
        context: dict,
        user: str,
    ) -> dict[str, Any]:
        """Process the guideline Q&A run."""
        conn = get_conn()
        try:
            cur = conn.cursor()
            cur.execute("SET LOCAL app.current_tenant_id = %s", (str(tenant_id),))

            cur.execute("""
                UPDATE copilot_run SET status = 'running' WHERE id = %s::uuid
            """, (str(run_id),))
            conn.commit()

            from backend.services.rag_service import RAGService
            from backend.services.model_gateway import ModelGateway
            from backend.services.output_validator import validate_guideline_qa

            rag = RAGService()
            gateway = ModelGateway()
            model_config = await self.config.get_model_config(tenant_id) if self.config else {}
            rag_config = await self.config.get_rag_config(tenant_id) if self.config else {}

            # Search for relevant passages
            from datetime import date
            passage_objs = await rag.search(
                query=question,
                tenant_id=tenant_id,
                product_code=product_code or context.get("proposal", {}).get("product_code"),
                reinsurer_code=reinsurer_code,
                effective_date=date.today(),
            )

            # Convert GuidelinePassage objects to dicts for ModelGateway
            passages = [
                {
                    "doc_id": str(p.doc_id),
                    "version": p.version,
                    "page": p.page,
                    "section_heading": p.section_heading,
                    "content": p.content,
                    "similarity_score": p.similarity_score,
                }
                for p in passage_objs
            ]

            try:
                output = await gateway.complete(
                    model_config,
                    "guideline_qa",
                    case_context=context,
                    question=question,
                    passages=passages,
                )
                validated = validate_guideline_qa(output, context, passages)
                if not validated.valid:
                    raise ValueError(f"Validation failed: {validated.errors}")
                output_json = validated.validated_output
                status = "completed"
                error = None
            except Exception as e:
                output_json = {"answer": "Error processing question", "passages": [], "found": False, "error": str(e)}
                status = "failed"
                error = str(e)

            cur.execute("""
                UPDATE copilot_run
                SET status = %s, output_json = %s::jsonb, completed_at = now(), error = %s, model_id = %s
                WHERE id = %s::uuid
            """, (status, json.dumps(output_json), error, model_config.get("model_id"), str(run_id)))

            conn.commit()
            cur.close()

            return output_json
        finally:
            release_conn(conn)

    async def submit_feedback(
        self,
        run_id: UUID,
        action: str,
        edited_text: str | None,
        reason: str | None,
        tenant_id: UUID,
        user: str,
    ) -> UUID:
        """
        Submit feedback on a copilot run.

        Records feedback in copilot_feedback table and updates copilot_run.
        Does NOT trigger any ML training.
        """
        feedback_id = uuid4()
        conn = get_conn()
        try:
            cur = conn.cursor()
            cur.execute("SET LOCAL app.current_tenant_id = %s", (str(tenant_id),))

            # Verify run exists and belongs to tenant
            cur.execute("""
                SELECT id FROM copilot_run WHERE id = %s::uuid AND tenant_id = %s::uuid
            """, (str(run_id), str(tenant_id)))
            if not cur.fetchone():
                raise_not_found_error("COPILOT_CASE_NOT_FOUND", "Run not found")

            # Look up user_id from username
            user_id = await self._get_user_id(cur, user, tenant_id)

            # Insert feedback
            cur.execute("""
                INSERT INTO copilot_feedback (id, tenant_id, run_id, action, edited_text, reason, created_by)
                VALUES (%s::uuid, %s::uuid, %s::uuid, %s, %s, %s, %s::uuid)
            """, (str(feedback_id), str(tenant_id), str(run_id), action, edited_text, reason,
                  user_id))

            # Update run with feedback info
            cur.execute("""
                UPDATE copilot_run
                SET feedback_action = %s, feedback_at = now()
                WHERE id = %s::uuid
            """, (action, str(run_id)))

            conn.commit()
            cur.close()

            # Log to audit trail
            from backend.services.audit import log_event
            log_event(
                conn,
                event_category="COPILOT",
                event_type="FEEDBACK_RECEIVED",
                actor_username=user,
                entity_type="copilot_run",
                entity_id=str(run_id),
                after_state={"action": action, "feedback_id": str(feedback_id)},
                tenant_id=str(tenant_id),
                source="API",
            )

            return feedback_id
        finally:
            release_conn(conn)

    async def get_run(self, run_id: UUID, tenant_id: UUID) -> dict | None:
        """Get a copilot run by ID."""
        conn = get_conn()
        try:
            cur = conn.cursor()
            cur.execute("SET LOCAL app.current_tenant_id = %s", (str(tenant_id),))

            cur.execute("""
                SELECT * FROM copilot_run WHERE id = %s::uuid AND tenant_id = %s::uuid
            """, (str(run_id), str(tenant_id)))
            row = cur.fetchone()
            cur.close()

            if row and hasattr(row, "keys"):
                return dict(row)
            return None
        finally:
            release_conn(conn)

    async def get_override_analytics(self, tenant_id: UUID) -> dict[str, Any]:
        """
        Get override analytics for the tenant.

        Aggregated from uw_decision — no LLM involved (Phase 1C).
        """
        from datetime import date
        conn = get_conn()
        try:
            cur = conn.cursor()
            cur.execute("SET LOCAL app.current_tenant_id = %s", (str(tenant_id),))

            # Get data from materialized view
            cur.execute("""
                SELECT * FROM copilot_override_analytics WHERE tenant_id = %s::uuid
            """, (str(tenant_id),))
            row = cur.fetchone()
            cur.close()

            if row and hasattr(row, "keys"):
                data = dict(row)
                # Convert date objects to strings for Pydantic validation
                if isinstance(data.get("period_start"), date):
                    data["period_start"] = data["period_start"].isoformat()
                if isinstance(data.get("period_end"), date):
                    data["period_end"] = data["period_end"].isoformat()
                # Ensure numeric fields are floats (handle Decimal)
                from decimal import Decimal
                for field in ["override_rate", "turnaround_p50", "turnaround_p95"]:
                    if data.get(field) is not None:
                        data[field] = float(data[field])
                if data.get("total_decisions") is not None:
                    data["total_decisions"] = int(data["total_decisions"])
                # Also convert Decimal in nested structures
                for field in ["by_product", "by_underwriter"]:
                    if data.get(field):
                        for item in data[field]:
                            for k, v in item.items():
                                if isinstance(v, Decimal):
                                    item[k] = float(v)
                                elif isinstance(v, date):
                                    item[k] = v.isoformat()
                return data

            # Return default structure if no data
            return {
                "period_start": datetime.now().strftime("%Y-%m-%d"),
                "period_end": datetime.now().strftime("%Y-%m-%d"),
                "total_decisions": 0,
                "override_rate": 0.0,
                "by_rule": [],
                "by_product": [],
                "by_underwriter": [],
                "turnaround_p50": 0.0,
                "turnaround_p95": 0.0,
            }
        finally:
            release_conn(conn)


# Dependency injection helpers
async def get_copilot_config(db=Depends(get_db)) -> CopilotConfig:
    """Get CopilotConfig instance."""
    from backend.services.feature_flags import FeatureFlagService, get_feature_flag_service

    flag_service = await get_feature_flag_service(db)
    return CopilotConfig(flag_service)


async def get_copilot_service(config: CopilotConfig = Depends(get_copilot_config)) -> CopilotService:
    """Get CopilotService instance."""
    return CopilotService(config)
