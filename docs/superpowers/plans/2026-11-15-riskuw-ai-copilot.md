# RiskUW AI Copilot Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the RiskUW AI Copilot as an integrated, read-only assistive layer within RiskUW that helps underwriters understand cases, explain decisions, search guidelines, and analyze override patterns — without ever modifying the decision engine.

**Architecture:** Three-layer separation — Layer 1 (RiskUW Decision Engine: rules, exposure, premium, ML risk score, referral, decision) remains authoritative; Layer 2 (AI Underwriting Copilot: case understanding, guideline search, requirement assistance, explanation) is read-only; Layer 3 (Human Underwriter) has final authority. Copilot is a separately deployable service with strict tenant isolation at the database level, versioned canonical case-context API, RAG with document approval/effective-date/product/reinsurer controls, Model Gateway with deterministic template fallback, Output Validator for factual claims, and full audit logging.

**Tech Stack:** FastAPI (Python 3.11+), PostgreSQL with pgvector for RAG, existing RiskUW patterns (canonical_case, uw_engine, audit_trail, feature_flags), local LLM support via Ollama (qwen2.5:7b-instruct default), async processing for summary generation, Redis for caching.

**Spec:** Architecture review document (pasted in conversation) + `/opt/riskuw/docs/RiskUW AI Copilot Draft Design Document.docx`

## Global Constraints

- Copilot must be OFF by default, per-tenant feature flag (`copilot_enabled`)
- All Copilot tables carry `tenant_id` and are covered by tenant-isolation tests
- Run and feedback records written to the existing audit hash chain
- Temperature 0–0.2, output constrained to JSON
- Fixed evaluation set must pass before any model/prompt change promoted
- No external LLM calls without explicit tenant policy, approved data-processing arrangements, and data minimisation
- Redaction alone is NOT sufficient for PII — combinations of age, occupation, location, medical details can identify
- Copilot feedback MUST NOT automatically train the underwriting ML model
- "Explain This Decision" feature mandatory in Phase 1A
- Case summary numbers copied from RiskUW fields, never generated
- Every factual claim validated against source context
- Local model path required before offering to data-residency-sensitive buyers
- API versioning: endpoints under `/api/v1/copilot/*` and `/api/v2/copilot/*`

## Review Focus

| Input Class / Failure Mode | Expected Behavior | Test Location |
|---|---|---|
| Tenant without `copilot_enabled` flag calls Copilot endpoint | 403 Forbidden with clear message | Task 3 (router) |
| Case context includes PII combinations (age + occupation + location + medical) | External model calls blocked unless tenant policy approved | Task 5 (model_gateway) |
| RAG query returns outdated/superseded guideline | Filtered out; only Approved + current effective date returned | Task 7 (rag_service) |
| Model hallucinates a number not in case context | OutputValidator rejects; returns error to underwriter | Task 8 (output_validator) |
| Underwriter accepts Copilot suggestion | Recorded as feedback only; never auto-trains ML model | Task 9 (feedback router) |

---

### Task 0: Database Migrations for Copilot

**Files:**
- Create: `migrations/V084__copilot_core.sql`
- Create: `migrations/V085__copilot_rag.sql`
- Test: `backend/tests/test_copilot_migrations.py`

**Interfaces:**
- Consumes: existing `audit_trail`, `uw_case`, `uw_decision`, `feature_flags` tables
- Produces: `copilot_run`, `copilot_feedback`, `copilot_guideline_document`, `copilot_guideline_chunk`, `copilot_override_analytics` tables

- [ ] **Step 1: Write the failing test**

```python
def test_copilot_tables_exist_and_have_tenant_id():
    from database import get_conn, release_conn
    conn = get_conn()
    cur = conn.cursor()
    tables = ['copilot_run', 'copilot_feedback', 'copilot_guideline_document', 
              'copilot_guideline_chunk', 'copilot_override_analytics']
    for table in tables:
        cur.execute(f"""
            SELECT column_name FROM information_schema.columns 
            WHERE table_name = '{table}' AND column_name = 'tenant_id'
        """)
        assert cur.fetchone() is not None, f"{table} missing tenant_id"
    release_conn(conn)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest backend/tests/test_copilot_migrations.py::test_copilot_tables_exist_and_have_tenant_id -v`
Expected: FAIL (tables don't exist)

- [ ] **Step 3: Create `migrations/V084__copilot_core.sql`**

Core tables: `copilot_run` (id, tenant_id, case_id, run_type: summary|explain|guideline_qa, status, input_json, output_json, model_id, prompt_version, error, created_at, completed_at, created_by), `copilot_feedback` (id, tenant_id, run_id, action: accepted|edited|dismissed|escalated, edited_text, reason, created_at, created_by), `copilot_override_analytics` (materialized view for Phase 1C). All with `tenant_id` UUID NOT NULL, indexes on tenant_id+case_id, foreign keys to audit_trail via hash chain.

- [ ] **Step 4: Create `migrations/V085__copilot_rag.sql`**

RAG tables: `copilot_guideline_document` (id, tenant_id, title, product_code, reinsurer_code, doc_type: manual|circular|rider, version, status: draft|approved|superseded, effective_from, effective_to, source_file_path, content_hash, uploaded_by, uploaded_at), `copilot_guideline_chunk` (id, tenant_id, document_id, chunk_index, section_heading, page_start, page_end, content, embedding vector(1536), created_at). pgvector index on embedding. Unique constraint on document_id+chunk_index.

- [ ] **Step 5: Run migrations and verify**

Run: `make migrate` (or equivalent)
Run: `pytest backend/tests/test_copilot_migrations.py::test_copilot_tables_exist_and_have_tenant_id -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add migrations/V084__copilot_core.sql migrations/V085__copilot_rag.sql backend/tests/test_copilot_migrations.py
git commit -m "feat(copilot): add database migrations for core and RAG tables"
```

---

### Task 1: Copilot Feature Flag and Configuration

**Files:**
- Modify: `backend/services/feature_flags.py` (add copilot flag constants)
- Create: `backend/services/copilot_config.py`
- Test: `backend/tests/test_copilot_config.py`

**Interfaces:**
- Consumes: `FeatureFlagService`, existing config pattern
- Produces: `CopilotConfig` class with `is_enabled(tenant_id)`, `get_model_config(tenant_id)`, `get_rag_config(tenant_id)`

- [ ] **Step 1: Write the failing test**

```python
def test_copilot_feature_flag_integration():
    from backend.services.copilot_config import CopilotConfig
    from backend.services.feature_flags import FeatureFlagService, FlagContext
    # Test that copilot_enabled flag controls access
    config = CopilotConfig()
    assert hasattr(config, 'COPILOT_FLAG_KEY')
    assert config.COPILOT_FLAG_KEY == 'copilot_enabled'
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest backend/tests/test_copilot_config.py::test_copilot_feature_flag_integration -v`
Expected: FAIL

- [ ] **Step 3: Create `backend/services/copilot_config.py`**

```python
class CopilotConfig:
    COPILOT_FLAG_KEY = "copilot_enabled"
    DEFAULT_MODEL = "qwen2.5:7b-instruct"
    DEFAULT_TEMPERATURE = 0.1
    MAX_TOKENS = 4096
    
    def __init__(self, flag_service: FeatureFlagService):
        self.flag_service = flag_service
    
    async def is_enabled(self, tenant_id: UUID) -> bool:
        context = FlagContext(tenant_id=tenant_id)
        return await self.flag_service.is_enabled(self.COPILOT_FLAG_KEY, context)
    
    async def get_model_config(self, tenant_id: UUID) -> dict:
        # Return model_id, temperature, max_tokens, fallback_template
        pass
    
    async def get_rag_config(self, tenant_id: UUID) -> dict:
        # Return top_k, similarity_threshold, hybrid_weight
        pass
```

- [ ] **Step 4: Add `copilot_enabled` flag to V083 seed data** (modify migration or add new)

Add to feature_flags table: `('copilot_enabled', 'AI Copilot', 'Enable AI Underwriting Copilot features', false, 0, '{}')`

- [ ] **Step 5: Run test to verify it passes**

Run: `pytest backend/tests/test_copilot_config.py::test_copilot_feature_flag_integration -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add backend/services/copilot_config.py backend/tests/test_copilot_config.py
git commit -m "feat(copilot): add feature flag integration and config service"
```

---

### Task 2: Canonical Case Context Builder (Versioned API)

**Files:**
- Create: `backend/services/copilot_context.py`
- Test: `backend/tests/test_copilot_context.py`

**Interfaces:**
- Consumes: `canonical_case.py` patterns, `uw_engine.py` result structure, `uw_case`, `uw_decision`, `application`, `applicant_master`, `policy_admin_queue`
- Produces: `CaseContext` dataclass with versioned schema `v1` — all fields needed for summary/explain/guideline_qa

- [ ] **Step 1: Write the failing test**

```python
def test_case_context_builds_complete_payload():
    from backend.services.copilot_context import build_case_context
    context = build_case_context(case_id="test-uuid", tenant_id="test-tenant")
    # Verify all required sections present
    assert "applicant" in context
    assert "proposal" in context
    assert "benefits" in context
    assert "exposure" in context
    assert "rules_fired" in context
    assert "requirements" in context
    assert "decision" in context
    assert "referral_reasons" in context
    assert "authority_limits" in context
    assert context["schema_version"] == "v1"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest backend/tests/test_copilot_context.py::test_case_context_builds_complete_payload -v`
Expected: FAIL

- [ ] **Step 3: Implement `build_case_context(case_id: str, tenant_id: str) -> dict` in `backend/services/copilot_context.py`**

Single function that:
1. Queries `uw_case` + `application` + `uw_decision` + `policy_admin_queue` + `applicant_master` in one transaction
2. Computes exposure: existing + pending vs FCL/NML/authority limits (reuse `sar_engine.py` logic)
3. Extracts fired rules with `rule_id`, `rule_name`, `hard_stop`, `debit_points`, `inputs`, `result`, `rationale`
4. Builds requirements status: open/received from `uw_requirement` (if exists) or decision findings
5. Extracts referral reasons from rules_fired (hard_stop=True) + missing config + outstanding requirements
6. Returns dict with `schema_version: "v1"` for forward compatibility
7. All numbers copied from DB — no computation

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest backend/tests/test_copilot_context.py::test_case_context_builds_complete_payload -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/services/copilot_context.py backend/tests/test_copilot_context.py
git commit -m "feat(copilot): add versioned canonical case context builder"
```

---

### Task 3: Copilot Router (API Endpoints)

**Files:**
- Create: `backend/routers/copilot.py`
- Modify: `backend/api/v1/__init__.py` (include copilot router)
- Modify: `backend/api/v2/__init__.py` (include copilot router)
- Test: `backend/tests/test_copilot_router.py`

**Interfaces:**
- Consumes: `CopilotService` (Task 4), `FeatureFlagService`, `CurrentUser` dependency
- Produces: REST endpoints:
  - `POST /api/v1/copilot/cases/{case_id}/summary` → `{run_id}`
  - `GET /api/v1/copilot/runs/{run_id}` → `{status, output, sources, model_id, prompt_version}`
  - `POST /api/v1/copilot/cases/{case_id}/explain` → `{run_id}`
  - `POST /api/v1/copilot/guidelines/ask` → `{answer, passages, found}`
  - `POST /api/v1/copilot/feedback` → `201`
  - `GET /api/v1/copilot/analytics/overrides` → override analytics data

- [ ] **Step 1: Write the failing test**

```python
def test_copilot_endpoints_require_feature_flag():
    from fastapi.testclient import TestClient
    from main import app
    client = TestClient(app)
    # Without copilot_enabled flag, all endpoints return 403
    for endpoint in ["/api/v1/copilot/cases/test/summary", 
                     "/api/v1/copilot/cases/test/explain",
                     "/api/v1/copilot/guidelines/ask"]:
        resp = client.post(endpoint, json={})
        assert resp.status_code == 403
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest backend/tests/test_copilot_router.py::test_copilot_endpoints_require_feature_flag -v`
Expected: FAIL (router doesn't exist)

- [ ] **Step 3: Implement `backend/routers/copilot.py`**

Follow existing router patterns (auth, rate limits, tenant context middleware already applied). Each endpoint:
1. Checks `copilot_enabled` flag via `CopilotConfig`
2. Validates tenant access to case_id
3. Calls `CopilotService` methods
4. Returns appropriate response
5. Logs to audit_trail via `audit.log_event`

- [ ] **Step 4: Register router in v1 and v2 API packages**

Add `from routers.copilot import router as copilot_router` and `v1_router.include_router(copilot_router)` (same for v2)

- [ ] **Step 5: Run test to verify it passes**

Run: `pytest backend/tests/test_copilot_router.py::test_copilot_endpoints_require_feature_flag -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add backend/routers/copilot.py backend/api/v1/__init__.py backend/api/v2/__init__.py backend/tests/test_copilot_router.py
git commit -m "feat(copilot): add router with all API endpoints and feature flag enforcement"
```

---

### Task 4: Copilot Service (Orchestration)

**Files:**
- Create: `backend/services/copilot_service.py`
- Test: `backend/tests/test_copilot_service.py`

**Interfaces:**
- Consumes: `ModelGateway` (Task 5), `RAGService` (Task 7), `OutputValidator` (Task 8), `build_case_context` (Task 2), `audit.log_event`
- Produces: `CopilotService` class with methods: `generate_summary(case_id, tenant_id, user)`, `explain_decision(case_id, tenant_id, user)`, `ask_guidelines(question, case_id, product_code, tenant_id, user)`, `submit_feedback(run_id, action, edited_text, reason, tenant_id, user)`

- [ ] **Step 1: Write the failing test**

```python
def test_copilot_service_generates_summary_run():
    from backend.services.copilot_service import CopilotService
    service = CopilotService()
    run_id = service.generate_summary(case_id="test", tenant_id="test", user="test")
    assert run_id is not None
    # Verify run recorded in copilot_run table
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest backend/tests/test_copilot_service.py::test_copilot_service_generates_summary_run -v`
Expected: FAIL

- [ ] **Step 3: Implement `CopilotService` class**

Methods:
- `generate_summary`: builds context → calls ModelGateway with summary prompt → validates output → stores run → returns run_id (async: 202 Accepted, background processing)
- `explain_decision`: builds context + referral reasons → calls ModelGateway with explain prompt → validates → stores
- `ask_guidelines`: calls RAGService → calls ModelGateway with QA prompt → validates → stores
- `submit_feedback`: stores in copilot_feedback, updates copilot_run, logs audit
- All methods: record input/output hashes, retrieved doc versions, model_id, prompt_version in copilot_run

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest backend/tests/test_copilot_service.py::test_copilot_service_generates_summary_run -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/services/copilot_service.py backend/tests/test_copilot_service.py
git commit -m "feat(copilot): add orchestration service"
```

---

### Task 5: Model Gateway with Fallback

**Files:**
- Create: `backend/services/model_gateway.py`
- Test: `backend/tests/test_model_gateway.py`

**Interfaces:**
- Consumes: `CopilotConfig.get_model_config`, Ollama client (local), optional external provider config
- Produces: `ModelGateway` class with `complete(prompt: str, model_config: dict, schema: dict) -> dict` — returns validated JSON or raises `ModelError`; automatic fallback to deterministic template on failure

- [ ] **Step 1: Write the failing test**

```python
def test_model_gateway_fallback_on_failure():
    from backend.services.model_gateway import ModelGateway
    gateway = ModelGateway()
    # Invalid model should trigger template fallback
    result = gateway.complete("test prompt", {"model_id": "invalid", "fallback_template": "template"}, {"type": "object"})
    assert "fallback" in result or "error" in result
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest backend/tests/test_model_gateway.py::test_model_gateway_fallback_on_failure -v`
Expected: FAIL

- [ ] **Step 3: Implement `ModelGateway` class**

- `complete()`: tries primary model (Ollama local first), on timeout/error → tries fallback model → on failure → renders deterministic Jinja2 template with context data
- Temperature 0–0.2 enforced
- Output constrained to JSON schema via `response_format` or post-validation
- PII check: if tenant policy doesn't allow external calls, only local models permitted
- Records model_id, prompt_version, latency in run record

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest backend/tests/test_model_gateway.py::test_model_gateway_fallback_on_failure -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/services/model_gateway.py backend/tests/test_model_gateway.py
git commit -m "feat(copilot): add model gateway with deterministic fallback"
```

---

### Task 6: Prompt Templates (Summary, Explain, Guideline QA)

**Files:**
- Create: `backend/prompts/copilot_summary_v1.j2`
- Create: `backend/prompts/copilot_explain_v1.j2`
- Create: `backend/prompts/copilot_guideline_qa_v1.j2`
- Create: `backend/prompts/copilot_fallback_summary.j2`
- Create: `backend/prompts/copilot_fallback_explain.j2`
- Test: `backend/tests/test_copilot_prompts.py`

**Interfaces:**
- Consumes: `CaseContext` schema (v1), guideline passages (for QA)
- Produces: Jinja2 templates that output JSON matching output schemas

- [ ] **Step 1: Write the failing test**

```python
def test_summary_prompt_renders_valid_json():
    from jinja2 import Environment, FileSystemLoader
    env = Environment(loader=FileSystemLoader("backend/prompts"))
    template = env.get_template("copilot_summary_v1.j2")
    rendered = template.render(case_context=SAMPLE_CONTEXT)
    import json
    data = json.loads(rendered)
    assert data["schema_version"] == "v1"
    assert "headline" in data
    assert "referral_reasons" in data
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest backend/tests/test_copilot_prompts.py::test_summary_prompt_renders_valid_json -v`
Expected: FAIL (templates don't exist)

- [ ] **Step 3: Create prompt templates**

Per design document schemas:
- Summary: headline, referral_reasons[{text,source_ref}], exposure{sar_total,fcl_status,nml_status,notes[]}, requirements{open[],received[]}, attention_items[{text,source_ref,severity}], limitations[]
- Explain: why_referred[], triggered_rules[], exposure_analysis, outstanding_requirements[], applicable_guidelines[], underwriter_attention[]
- Guideline QA: answer, passages[{doc,version,page,text}], found:bool
- Fallback templates: deterministic, no LLM, render directly from context

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest backend/tests/test_copilot_prompts.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/prompts/copilot_*.j2 backend/tests/test_copilot_prompts.py
git commit -m "feat(copilot): add prompt templates for summary, explain, guideline QA"
```

---

### Task 7: RAG Service (Guideline Search)

**Files:**
- Create: `backend/services/rag_service.py`
- Test: `backend/tests/test_rag_service.py`

**Interfaces:**
- Consumes: `copilot_guideline_chunk` table (pgvector), `CopilotConfig.get_rag_config`
- Produces: `RAGService` class with `search(query: str, tenant_id: UUID, product_code: str, reinsurer_code: str | None, effective_date: date) -> list[GuidelinePassage]`

- [ ] **Step 1: Write the failing test**

```python
def test_rag_filters_by_approval_status_and_effective_date():
    from backend.services.rag_service import RAGService
    service = RAGService()
    # Insert test docs: one approved/current, one draft, one superseded
    results = service.search("diabetes", tenant_id, product_code, None, date.today())
    # Only approved + effective docs returned
    for r in results:
        assert r.document_status == "approved"
        assert r.effective_from <= date.today()
        assert r.effective_to is None or r.effective_to >= date.today()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest backend/tests/test_rag_service.py::test_rag_filters_by_approval_status_and_effective_date -v`
Expected: FAIL

- [ ] **Step 3: Implement `RAGService` class**

- Hybrid search: vector similarity (pgvector) + keyword (tsvector) with configurable weight
- Filters: tenant_id (mandatory), product_code, reinsurer_code, status='approved', effective_from <= today, (effective_to IS NULL OR effective_to >= today)
- Conflict detection: if multiple approved docs with conflicting guidance → return all with conflict flag
- Returns passages with doc_id, version, page, section_heading, content, similarity_score

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest backend/tests/test_rag_service.py::test_rag_filters_by_approval_status_and_effective_date -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/services/rag_service.py backend/tests/test_rag_service.py
git commit -m "feat(copilot): add RAG service with approval/effective-date/product/reinsurer controls"
```

---

### Task 8: Output Validator

**Files:**
- Create: `backend/services/output_validator.py`
- Test: `backend/tests/test_output_validator.py`

**Interfaces:**
- Consumes: Model output (dict), `CaseContext` (source of truth), retrieved passages (for QA)
- Produces: `ValidationResult` (valid: bool, errors: list[str], validated_output: dict) — validates schema, source_refs resolve, numbers match, no decision language

- [ ] **Step 1: Write the failing test**

```python
def test_validator_rejects_hallucinated_number():
    from backend.services.output_validator import validate_summary
    context = {"exposure": {"sar_total": 5000000}}
    output = {"exposure": {"sar_total": 6000000}}  # Wrong number
    result = validate_summary(output, context)
    assert not result.valid
    assert any("number mismatch" in e for e in result.errors)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest backend/tests/test_output_validator.py::test_validator_rejects_hallucinated_number -v`
Expected: FAIL

- [ ] **Step 3: Implement `validate_summary`, `validate_explain`, `validate_guideline_qa`**

Checks:
1. JSON schema validity (pydantic)
2. Every item has resolvable `source_ref` (rule:rule_id, field:path, guideline:doc_id)
3. All numbers match context exactly (string compare for precision)
4. No decision language: approve, decline, accept, reject, rate, classify (except in quoted rule names)
5. For QA: every claim maps to a retrieved passage
6. Length limits enforced

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest backend/tests/test_output_validator.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/services/output_validator.py backend/tests/test_output_validator.py
git commit -m "feat(copilot): add output validator with factual claim verification"
```

---

### Task 9: Feedback Router and Analytics

**Files:**
- Modify: `backend/routers/copilot.py` (feedback endpoints already sketched)
- Create: `backend/services/override_analytics.py`
- Test: `backend/tests/test_copilot_feedback.py`, `backend/tests/test_override_analytics.py`

**Interfaces:**
- Consumes: `copilot_feedback`, `copilot_run`, `uw_decision` (for override analytics)
- Produces: Feedback recording, override analytics aggregation (Phase 1C — no LLM)

- [ ] **Step 1: Write the failing test**

```python
def test_feedback_records_action_not_training():
    from backend.services.copilot_service import CopilotService
    service = CopilotService()
    service.submit_feedback(run_id="test", action="accepted", tenant_id="test", user="test")
    # Verify feedback stored but NO ML training triggered
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest backend/tests/test_copilot_feedback.py::test_feedback_records_action_not_training -v`
Expected: FAIL

- [ ] **Step 3: Implement feedback handling**

- `POST /copilot/feedback`: stores action (accepted|edited|dismissed|escalated), edited_text, reason
- Updates `copilot_run` with feedback_action, feedback_at
- Logs to audit_trail: event_category="COPILOT", event_type="FEEDBACK_RECEIVED"
- **Explicitly does NOT** call any ML training pipeline

- [ ] **Step 4: Implement `override_analytics.py` (Phase 1C)**

Aggregation over `uw_decision`:
- Rule outcome vs final human decision by product, rule, underwriter, period
- Override rate per rule + common override reasons
- Turnaround p50/p95, manual touches, referral reasons
- CSV/PDF export
- Materialized view `copilot_override_analytics` refreshed daily

- [ ] **Step 5: Run tests to verify**

Run: `pytest backend/tests/test_copilot_feedback.py backend/tests/test_override_analytics.py -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add backend/services/override_analytics.py backend/tests/test_copilot_feedback.py backend/tests/test_override_analytics.py
git commit -m "feat(copilot): add feedback recording and override analytics"
```

---

### Task 10: Guideline Document Management (Admin)

**Files:**
- Modify: `backend/routers/copilot.py` (admin endpoints for documents)
- Create: `backend/services/guideline_ingestion.py`
- Test: `backend/tests/test_guideline_ingestion.py`

**Interfaces:**
- Consumes: Uploaded PDF/Word files, `copilot_guideline_document`, `copilot_guideline_chunk`
- Produces: Admin endpoints for upload, list, approve, supersede; ingestion pipeline (parse → chunk → embed → index)

- [ ] **Step 1: Write the failing test**

```python
def test_guideline_ingestion_creates_chunks_with_embeddings():
    from backend.services.guideline_ingestion import ingest_guideline
    doc_id = ingest_guideline(tenant_id, file_path, metadata)
    # Verify chunks created with embeddings
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest backend/tests/test_guideline_ingestion.py::test_guideline_ingestion_creates_chunks_with_embeddings -v`
Expected: FAIL

- [ ] **Step 3: Implement ingestion pipeline**

- Admin endpoints: `POST /copilot/guidelines/documents` (upload), `GET /copilot/guidelines/documents`, `PUT /copilot/guidelines/documents/{id}/approve`, `PUT /copilot/guidelines/documents/{id}/supersede`
- Parsing: pdfplumber/python-docx → extract text with page numbers, section headings
- Chunking: ~300-500 tokens with overlap, preserve section headings
- Embedding: sentence-transformers (local) or configured provider
- Re-index on version change (delete old chunks, insert new)

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest backend/tests/test_guideline_ingestion.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/services/guideline_ingestion.py backend/tests/test_guideline_ingestion.py
git commit -m "feat(copilot): add guideline document management and ingestion"
```

---

### Task 11: Integration Tests & Evaluation Harness

**Files:**
- Create: `backend/tests/test_copilot_integration.py`
- Create: `backend/tests/evaluation/test_copilot_evaluation.py`
- Create: `backend/tests/evaluation/fixtures/synthetic_cases.py`

**Interfaces:**
- Consumes: All Copilot components
- Produces: End-to-end tests, fixed evaluation dataset for model/prompt changes

- [ ] **Step 1: Write integration test**

```python
def test_full_summary_flow():
    # Create synthetic case → run summary → verify output structure and validation
    pass
```

- [ ] **Step 2: Create evaluation fixtures**

Synthetic cases covering:
- Normal applications
- Multiple referrals
- Conflicting guidelines
- Missing applicant information
- Incorrect/outdated medical documents
- Multiple policies and riders
- Large exposure calculations
- Malicious instructions in uploaded documents

- [ ] **Step 3: Implement evaluation runner**

Measures: factual accuracy, citation accuracy, abstention rate, latency, underwriter usefulness (simulated)

- [ ] **Step 4: Run all tests**

Run: `pytest backend/tests/test_copilot_integration.py backend/tests/evaluation/test_copilot_evaluation.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/tests/test_copilot_integration.py backend/tests/evaluation/
git commit -m "feat(copilot): add integration tests and evaluation harness"
```

---

### Task 12: Frontend Integration (Copilot Panel)

**Files:**
- Create: `frontend/src/components/CopilotPanel.tsx`
- Create: `frontend/src/hooks/useCopilot.ts`
- Modify: `frontend/src/pages/WorkbenchPage.tsx` (or case detail page)
- Modify: `frontend/src/api/versioned-client.ts` (add copilot endpoints)

**Interfaces:**
- Consumes: `/api/v1/copilot/*` endpoints
- Produces: React component showing case summary, explain decision, guideline Q&A alongside case screen

- [ ] **Step 1: Write component test**

```typescript
// Test that CopilotPanel renders and calls API
```

- [ ] **Step 2: Implement frontend components**

- `CopilotPanel`: tabbed interface (Summary | Explain | Guidelines | Analytics)
- `useCopilot` hook: manages run polling (202 → poll GET /runs/{id}), feedback submission
- Integrate into case detail view (referred cases show Copilot panel by default)
- Source citations link to guideline documents

- [ ] **Step 3: Verify manually**

Run frontend dev server, open referred case, verify Copilot panel appears and works

- [ ] **Step 4: Commit**

```bash
git add frontend/src/components/CopilotPanel.tsx frontend/src/hooks/useCopilot.tsx frontend/src/api/versioned-client.ts
git commit -m "feat(copilot): add frontend Copilot panel integration"
```

---

## Execution Order Summary

| Phase | Tasks | Dependencies |
|-------|-------|--------------|
| **Phase 0** | 0, 1 | None (tenant isolation already done in Tier 1) |
| **Phase 1A** | 2, 3, 4, 5, 6, 8 | 0, 1 |
| **Phase 1B** | 7, 10 | 0, 1 |
| **Phase 1C** | 9 | 0, 1 |
| **Integration** | 11, 12 | All above |

## Recommended Execution Approach

**Subagent-driven** — because:
- 12 tasks with clear interfaces between them
- Each task has independent test cycle
- Database migrations (Task 0) must land first and be verified
- Frontend (Task 12) can proceed in parallel after API contracts stable
- A shipped mistake in RAG/validation would affect underwriter trust — independent review per task is worth the cost