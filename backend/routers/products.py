"""
backend/routers/products.py
────────────────────────────
GET    /products                          — list all products
GET    /products/{code}                   — get single product
POST   /products                          — create product
PATCH  /products/{code}                   — update product
GET    /products/{code}/rules             — get rules for product
PUT    /products/{code}/rules/{rule_id}   — enable/disable rule override
GET    /products/{code}/thresholds        — get thresholds
PUT    /products/{code}/thresholds        — save thresholds
GET    /products/{code}/build-table       — get BMI build table
POST   /products/{code}/build-table       — add/upsert BMI band
DELETE /products/{code}/build-table       — delete a BMI band

Tables: products · product_rules · product_decision_thresholds · product_build_table
"""
from typing import Optional
from fastapi import APIRouter, HTTPException, UploadFile, File, Form, Request
from pydantic import BaseModel
from backend.deps import CurrentUser
import tempfile
import os
import shutil
from backend.services.product_snapshot import create_product_snapshot

router = APIRouter(prefix="/products", tags=["products"])


def _get_db(request: Request):
    from database import get_conn, release_conn
    import psycopg2.extras
    conn = get_conn(request, use_request_conn=True)
    conn.cursor_factory = psycopg2.extras.RealDictCursor
    def _release(c):
        release_conn(c, request)
    return conn, _release


# ── Schemas ────────────────────────────────────────────────────────────────────

def _join_terms(v):
    """Term lists (years) are stored comma-joined in the TEXT columns."""
    if v is None:
        return None
    if isinstance(v, (list, tuple)):
        return ",".join(str(x) for x in v)
    return v


def _product_owned(conn, code: str, tenant_id) -> bool:
    """True if a product with `code` belongs to `tenant_id`. Sub-resources
    (rules / build-table / formula-labels) live in child tables without a
    tenant column, so every one of those endpoints must guard on the parent
    product's ownership before reading or writing."""
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT COUNT(*) AS total, BOOL_OR(tenant_id=%s::uuid) AS owned "
            "FROM products WHERE product_code=%s",
            (tenant_id, code),
        )
        row = cur.fetchone()
        total, owned = (row[0], row[1]) if isinstance(row, tuple) else (row["total"], row["owned"])
        if owned and total > 1:
            # V048 permits duplicate parent codes, but legacy child tables do
            # not yet contain tenant_id. Never share/overwrite another tenant's rules.
            raise HTTPException(409, "Ambiguous product configuration: tenant-scoped child-table migration required")
        return bool(owned)
    finally:
        cur.close()


def _log(conn, current, entity_type: str, entity_id: str, event_type: str,
         after: dict | None = None, before: dict | None = None) -> None:
    """Record a CONFIG change in the audit trail. Silent on failure."""
    try:
        from services.audit import log_event
        log_event(
            conn, event_category="CONFIG", event_type=event_type,
            actor_username=current.username, actor_role=current.role,
            tenant_id=str(current.tenant_id),
            entity_type=entity_type, entity_id=entity_id,
            entity_ref=entity_id, before_state=before, after_state=after,
        )
    except Exception:
        pass


class ProductCreate(BaseModel):
    product_code:           str
    product_name:           str
    product_type:           str = "INDIVIDUAL_TERM"
    category:               str = "Individual Life"
    uw_method:              str = "FULL_UW"
    min_age:                int = 18
    max_age:                int = 65
    min_face_amount:        float = 50000
    max_face_amount:        float = 2000000
    available_terms:        Optional[list] = None
    benefit_terms:          Optional[list] = None
    premium_terms:          Optional[list] = None
    exam_required:          str = "NONE"
    non_medical_limit:      float = 500000
    reinsurance_threshold:  float = 5000000
    max_issue_age:          int = 65
    stp_threshold:          int = 50
    refer_threshold:        int = 150
    decline_threshold:      int = 300
    is_guaranteed_issue:    bool = False
    is_group_product:       bool = False
    description:            Optional[str] = None
    uw_notes:               Optional[str] = None
    effective_date:         Optional[str] = None
    expire_date:            Optional[str] = None
    is_active:              bool = True


class ProductUpdate(BaseModel):
    product_name:           Optional[str] = None
    product_type:           Optional[str] = None
    category:               Optional[str] = None
    uw_method:              Optional[str] = None
    min_age:                Optional[int] = None
    max_age:                Optional[int] = None
    min_face_amount:        Optional[float] = None
    max_face_amount:        Optional[float] = None
    available_terms:        Optional[list] = None
    benefit_terms:          Optional[list] = None
    premium_terms:          Optional[list] = None
    exam_required:          Optional[str] = None
    non_medical_limit:      Optional[float] = None
    reinsurance_threshold:  Optional[float] = None
    max_issue_age:          Optional[int] = None
    stp_threshold:          Optional[int] = None
    refer_threshold:        Optional[int] = None
    decline_threshold:      Optional[int] = None
    is_guaranteed_issue:    Optional[bool] = None
    is_group_product:       Optional[bool] = None
    description:            Optional[str] = None
    uw_notes:               Optional[str] = None
    effective_date:         Optional[str] = None
    expire_date:            Optional[str] = None
    is_active:              Optional[bool] = None


class ThresholdUpdate(BaseModel):
    stp_threshold:      int
    refer_threshold:    int
    decline_threshold:  int
    max_table_rating:   int = 16
    max_flat_extra:     float = 10.0
    change_reason:      Optional[str] = None
    effective_date:     Optional[str] = None
    expire_date:        Optional[str] = None


class RuleUpdate(BaseModel):
    is_enabled:                 bool
    debit_points_override:      Optional[int]   = None
    debit_override_active:      Optional[bool] = None
    flat_extra_override:        Optional[float] = None
    flat_extra_override_active: Optional[bool] = None


class BuildBand(BaseModel):
    bmi_min:      float
    bmi_max:      float
    debit_points: int = 0
    is_decline:   bool = False
    band_label:   Optional[str] = None


class DeleteBand(BaseModel):
    bmi_min: float
    bmi_max: float


# ── AI Product Extraction Schemas ────────────────────────────────────────────────

class ExtractResponse(BaseModel):
    draft_id: str
    product_config: dict
    evidence: list[dict]
    warnings: list[str]
    model_version: str


class DraftListItem(BaseModel):
    id: str
    filename: str
    status: str
    extracted_json: dict
    evidence_links: list[dict] | None
    model_version: str | None
    reviewer_id: str | None
    approved_at: str | None
    created_at: str


class ApproveDraftRequest(BaseModel):
    final_config: dict | None = None


# ── Product formula attachment ────────────────────────────────────────────────

@router.get("/{code}/benefit-formula")
def get_product_benefit_formula(code: str, request: Request, current: CurrentUser):
    """Return the active BENEFIT formula attached to a product, if any.

    Attachment is intentionally represented by the existing
    ``uw_formula.product_code`` column. This endpoint gives product
    configuration screens and integrations an explicit, stable way to inspect
    that attachment without introducing a second formula relationship table.
    """
    conn, release = _get_db(request)
    try:
        if not _product_owned(conn, code.upper(), current.tenant_id):
            raise HTTPException(404, f"Product '{code}' not found")
        cur = conn.cursor()
        cur.execute("""
            SELECT f.id::text, f.formula_name, f.description, f.formula_type,
                   f.product_code, f.is_active, f.effective_date, f.expiry_date,
                   COUNT(s.id) AS step_count
            FROM uw_formula f
            LEFT JOIN uw_formula_step s ON s.formula_id = f.id
            WHERE f.tenant_id = %s::uuid
              AND f.product_code = %s
              AND f.formula_type = 'BENEFIT'
              AND f.is_active = true
              AND f.effective_date <= CURRENT_DATE
              AND (f.expiry_date IS NULL OR f.expiry_date >= CURRENT_DATE)
            GROUP BY f.id
            ORDER BY f.effective_date DESC, f.version DESC
            LIMIT 1
        """, (current.tenant_id, code.upper()))
        row = cur.fetchone()
        cur.close()
        if not row:
            return {"product_code": code.upper(), "attached": False, "formula": None}
        formula = dict(row)
        formula["step_count"] = int(formula.get("step_count") or 0)
        return {"product_code": code.upper(), "attached": True, "formula": formula}
    finally:
        release(conn)


# ── Products ───────────────────────────────────────────────────────────────────

@router.get("")
def list_products(request: Request, current: CurrentUser, exclude_test: bool = False):
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        # Build query with optional test product exclusion
        base_query = """
            SELECT product_code, product_name, product_type, category,
                   uw_method, min_age, max_age, min_face_amount, max_face_amount,
                   is_active, is_guaranteed_issue, is_group_product,
                   stp_threshold, refer_threshold, decline_threshold,
                   available_terms, benefit_term_yrs, premium_term_yrs,
                   benefit_terms, premium_terms,
                   exam_required, non_medical_limit,
                   reinsurance_threshold, max_issue_age,
                   effective_date, expire_date, description, uw_notes, created_at
            FROM products
            WHERE tenant_id = %s::uuid
        """
        params = [current.tenant_id]

        if exclude_test:
            base_query += """ AND product_code NOT ILIKE 'FLOW-TEST-%%'
                AND product_code NOT ILIKE 'GC-TEST-%%'
                AND product_code NOT ILIKE 'GC-REF-%%'
                AND product_code NOT ILIKE 'GC-TENANT-%%'
                AND product_code NOT ILIKE 'TEST-%%'
                AND product_code NOT ILIKE 'FRONTEND-TEST-%%'
                AND product_code NOT ILIKE 'MANUAL-TEST-%%'
                AND product_code NOT ILIKE 'EXTRACTED-%%'
                AND product_code NOT ILIKE 'FRONTEND-TEST%%'
                AND product_code NOT ILIKE 'MANUAL-TEST%%'"""

        base_query += " ORDER BY product_code"

        # Pass params as list for RealDictCursor compatibility
        cur.execute(base_query, params)
        rows = cur.fetchall()
        cur.close()
        result = []
        for r in rows:
            d = dict(r)
            d["is_active"]           = bool(d.get("is_active", True))
            d["is_guaranteed_issue"] = bool(d.get("is_guaranteed_issue", False))
            d["is_group_product"]    = bool(d.get("is_group_product", False))
            for k in ("effective_date", "expire_date", "created_at"):
                if d.get(k):
                    d[k] = str(d[k])[:10]
            result.append(d)
        return result
    finally:
        release(conn)


# ── AI Product Extraction Drafts (must come before /{code}) ─────────────────────

@router.get("/drafts", response_model=list[DraftListItem])
async def list_product_drafts(
    status: str | None = None,
    current: CurrentUser = None,
):
    """List product extraction drafts for the current tenant."""
    from backend.services.product_extraction import list_product_drafts
    from backend.services.metrics import set_drafts_by_status

    drafts = await list_product_drafts(str(current.tenant_id), status)

    # Update Prometheus metrics for drafts by status
    if drafts:
        from collections import Counter
        status_counts = Counter(d["status"] for d in drafts)
        for st, count in status_counts.items():
            set_drafts_by_status(st, count)

    return [
        DraftListItem(
            id=str(d["id"]),
            filename=d["filename"],
            status=d["status"],
            extracted_json=d["extracted_json"],
            evidence_links=d.get("evidence_links"),
            model_version=d.get("model_version"),
            reviewer_id=str(d["reviewer_id"]) if d.get("reviewer_id") else None,
            approved_at=str(d["approved_at"])[:19] if d.get("approved_at") else None,
            created_at=str(d["created_at"])[:19],
        )
        for d in drafts
    ]


@router.get("/drafts/{draft_id}")
async def get_product_draft(
    draft_id: str,
    current: CurrentUser = None,
):
    """Get a specific product draft with full details."""
    from backend.services.product_extraction import get_product_draft

    draft = await get_product_draft(draft_id, str(current.tenant_id))
    if not draft:
        raise HTTPException(404, "Draft not found")
    return draft


@router.post("/drafts/{draft_id}/approve")
async def approve_product_draft(
    draft_id: str,
    body: ApproveDraftRequest,
    current: CurrentUser = None,
):
    """
    Approve a product draft and create the actual product.

    Optionally provide final_config to override extracted values before creating.
    """
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admins only")

    from backend.services.product_extraction import approve_product_draft
    from database import get_conn, release_conn

    # Get user UUID for reviewer_id
    conn = get_conn()
    user_uuid = None
    try:
        cur = conn.cursor()
        cur.execute("SET LOCAL app.current_tenant_id = %s", (str(current.tenant_id),))
        cur.execute("SELECT id::text FROM uw_user WHERE username = %s AND is_deleted = false", (current.username,))
        row = cur.fetchone()
        if row:
            user_uuid = row[0] if isinstance(row, tuple) else row.get("id")
        cur.close()
    finally:
        release_conn(conn)

    try:
        result = await approve_product_draft(
            draft_id=draft_id,
            tenant_id=str(current.tenant_id),
            reviewer_id=user_uuid or current.username,
            final_config=body.final_config,
        )
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, f"Approval failed: {str(e)}")


@router.post("/drafts/{draft_id}/reject")
async def reject_product_draft(
    draft_id: str,
    reason: str = Form(...),
    current: CurrentUser = None,
):
    """Reject a product draft."""
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admins only")

    from backend.services.product_extraction import reject_product_draft
    from database import get_conn, release_conn

    # Get user UUID for reviewer_id
    conn = get_conn()
    user_uuid = None
    try:
        cur = conn.cursor()
        cur.execute("SET LOCAL app.current_tenant_id = %s", (str(current.tenant_id),))
        cur.execute("SELECT id::text FROM uw_user WHERE username = %s AND is_deleted = false", (current.username,))
        row = cur.fetchone()
        if row:
            user_uuid = row[0] if isinstance(row, tuple) else row.get("id")
        cur.close()
    finally:
        release_conn(conn)

    try:
        result = await reject_product_draft(
            draft_id=draft_id,
            tenant_id=str(current.tenant_id),
            reviewer_id=user_uuid or current.username,
            reason=reason,
        )
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, f"Rejection failed: {str(e)}")


@router.delete("/drafts/{draft_id}")
async def delete_product_draft(
    draft_id: str,
    current: CurrentUser = None,
):
    """Delete a product draft (only if not approved)."""
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admins only")

    from backend.services.product_extraction import delete_product_draft
    from database import get_conn, release_conn

    # Get user UUID for reviewer_id
    conn = get_conn()
    user_uuid = None
    try:
        cur = conn.cursor()
        cur.execute("SET LOCAL app.current_tenant_id = %s", (str(current.tenant_id),))
        cur.execute("SELECT id::text FROM uw_user WHERE username = %s AND is_deleted = false", (current.username,))
        row = cur.fetchone()
        if row:
            user_uuid = row[0] if isinstance(row, tuple) else row.get("id")
        cur.close()
    finally:
        release_conn(conn)

    try:
        result = await delete_product_draft(
            draft_id=draft_id,
            tenant_id=str(current.tenant_id),
            reviewer_id=user_uuid or current.username,
        )
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, f"Deletion failed: {str(e)}")


@router.get("/{code}")
def get_product(code: str, request: Request, current: CurrentUser):
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT product_code, product_name, product_type, category,
                   uw_method, min_age, max_age, min_face_amount, max_face_amount,
                   available_terms, exam_required, non_medical_limit,
                   reinsurance_threshold, max_issue_age,
                   stp_threshold, refer_threshold, decline_threshold,
                   is_guaranteed_issue, is_group_product, is_active,
                   description, uw_notes, effective_date, expire_date, created_at
            FROM products WHERE product_code = %s AND tenant_id = %s::uuid
        """, (code.upper(), current.tenant_id))
        row = cur.fetchone()
        cur.close()
        if not row:
            raise HTTPException(404, f"Product '{code}' not found")
        d = dict(row)
        for k in ("is_active", "is_guaranteed_issue", "is_group_product"):
            d[k] = bool(d.get(k, False))
        for k in ("effective_date", "expire_date", "created_at"):
            if d.get(k):
                d[k] = str(d[k])[:10]
        return d
    finally:
        release(conn)


@router.post("", status_code=201)
def create_product(request: Request, body: ProductCreate, current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admins only")
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        cur.execute("SELECT 1 FROM products WHERE product_code=%s", (body.product_code.upper(),))
        if cur.fetchone():
            raise HTTPException(409, f"Product code '{body.product_code}' already exists")
        cur.execute("""
            INSERT INTO products (
                tenant_id, product_code, product_name, product_type, category, uw_method,
                min_age, max_age, min_face_amount, max_face_amount,
                available_terms, benefit_terms, premium_terms,
                exam_required, non_medical_limit, reinsurance_threshold, max_issue_age,
                stp_threshold, refer_threshold, decline_threshold,
                is_guaranteed_issue, is_group_product, is_active,
                description, uw_notes, effective_date, expire_date,
                created_at, updated_at
            ) VALUES (
                %s::uuid,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,
                %s::date,%s::date,now(),now()
            ) RETURNING product_code, product_name, is_active
        """, (
            current.tenant_id, body.product_code.upper(), body.product_name, body.product_type,
            body.category, body.uw_method,
            body.min_age, body.max_age, body.min_face_amount, body.max_face_amount,
            _join_terms(body.available_terms), _join_terms(body.benefit_terms),
            _join_terms(body.premium_terms),
            body.exam_required, body.non_medical_limit, body.reinsurance_threshold,
            body.max_issue_age, body.stp_threshold, body.refer_threshold, body.decline_threshold,
            body.is_guaranteed_issue, body.is_group_product, body.is_active,
            body.description, body.uw_notes,
            body.effective_date or None, body.expire_date or None,
        ))
        row = cur.fetchone()
        conn.commit()
        cur.close()
        _log(conn, current, "products", body.product_code.upper(), "product.create",
             after={"product_name": body.product_name, "min_age": body.min_age,
                    "max_age": body.max_age, "min_face_amount": body.min_face_amount,
                    "max_face_amount": body.max_face_amount,
                    "stp_threshold": body.stp_threshold,
                    "refer_threshold": body.refer_threshold,
                    "decline_threshold": body.decline_threshold})
        # Create version snapshot
        try:
            create_product_snapshot(conn, current.tenant_id, body.product_code.upper(), current.username, "Product created")
        except Exception:
            pass  # Don't fail the request if snapshot fails
        return dict(row)
    finally:
        release(conn)


@router.get("/{code}/formula-labels")
def get_product_formula_labels(code: str, request: Request, current: CurrentUser):
    """Return user label fields required by the product's active formula.

    Both BASE_PREMIUM and BENEFIT formulas can reference USER_LABEL inputs.
    """
    conn, release = _get_db(request)
    try:
        if not _product_owned(conn, code.upper(), current.tenant_id):
            raise HTTPException(404, f"Product '{code}' not found")
        cur = conn.cursor()
        cur.execute(
            """
            SELECT DISTINCT s.user_label AS label_key,
                   COALESCE(ul.label_name, s.user_label) AS label_name,
                   COALESCE(ul.data_type, 'NUMBER') AS data_type,
                   COALESCE(ul.default_value, s.user_value::text) AS default_value,
                   ul.prefix, ul.suffix,
                   COALESCE(ul.description, s.description) AS description
            FROM uw_formula_step s
            JOIN uw_formula f ON f.id = s.formula_id
            LEFT JOIN system_user_label ul ON ul.label_key = s.user_label
            WHERE f.product_code = %s
              AND f.formula_type IN ('BASE_PREMIUM', 'BENEFIT')
              AND f.is_active = true
              AND f.effective_date <= CURRENT_DATE
              AND (f.expiry_date IS NULL OR f.expiry_date >= CURRENT_DATE)
              AND s.parameter_type = 'USER_LABEL'
              AND s.user_label IS NOT NULL
            ORDER BY s.user_label
            """,
            (code.upper(),),
        )
        rows = [dict(r) for r in cur.fetchall()]
        cur.close()
        return rows
    finally:
        release(conn)


@router.patch("/{code}")
def update_product(code: str, request: Request, body: ProductUpdate, current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admins only")

    # Include fields that are explicitly set — including empty strings for dates (to clear them)
    raw = body.model_dump()
    # Filter: skip None values, skip booleans stored in string fields (frontend sends false for unset selects)
    STRING_FIELDS = {"exam_required", "product_type", "category", "uw_method",
                     "description", "uw_notes", "effective_date", "expire_date",
                     "product_name"}
    BOOL_FIELDS = {"is_guaranteed_issue", "is_group_product", "is_active"}
    updates = {}
    for k, v in raw.items():
        # Always include boolean fields even if False
        if k in BOOL_FIELDS:
            if v is not None:
                updates[k] = bool(v)
            continue
        if v is None:
            continue
        # If a string field receives a non-string (e.g. False from unset Select), skip it
        if k in STRING_FIELDS and not isinstance(v, str):
            continue
        # Term lists → comma-joined text for the TEXT columns
        if k in ("available_terms", "benefit_terms", "premium_terms"):
            updates[k] = _join_terms(v)
            continue
        updates[k] = v
    if not updates:
        raise HTTPException(400, "No fields to update")

    # Normalise date fields: empty string → NULL, non-empty → cast to date
    DATE_FIELDS = {"effective_date", "expire_date"}
    for df in DATE_FIELDS:
        if df in raw:  # field was explicitly sent
            updates[df] = raw[df] if raw[df] else None

    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        # Build SET clause with explicit ::date cast for date fields
        set_parts = []
        values = []
        for k, v in updates.items():
            if k in DATE_FIELDS:
                set_parts.append(f"{k}=%s::date")
            else:
                set_parts.append(f"{k}=%s")
            values.append(v)

        sets = ", ".join(set_parts)
        cur.execute(
            f"UPDATE products SET {sets}, updated_at=now() "
            "WHERE product_code=%s AND tenant_id=%s::uuid RETURNING product_code",
            (*values, code.upper(), current.tenant_id)
        )
        row = cur.fetchone()
        conn.commit()
        cur.close()
        if not row:
            raise HTTPException(404, f"Product '{code}' not found")
        _log(conn, current, "products", code.upper(), "product.update",
             after={k: v for k, v in updates.items()})
        # Create version snapshot
        try:
            create_product_snapshot(conn, current.tenant_id, code.upper(), current.username, "Product updated")
        except Exception:
            pass  # Don't fail the request if snapshot fails
        return {"status": "updated", "product_code": code.upper()}
    except HTTPException:
        raise
    except Exception as e:
        conn.rollback()
        raise HTTPException(500, str(e))
    finally:
        release(conn)


# ── Rules ──────────────────────────────────────────────────────────────────────

@router.get("/{code}/rules")
def get_rules(code: str, request: Request, current: CurrentUser):
    conn, release = _get_db(request)
    try:
        if not _product_owned(conn, code.upper(), current.tenant_id):
            raise HTTPException(404, f"Product '{code}' not found")
        cur = conn.cursor()
        cur.execute("""
            SELECT rule_id, rule_name, category, default_debit, is_enabled,
                   debit_points_override, debit_override_active,
                   flat_extra_override,   flat_extra_override_active
            FROM product_rules
            WHERE product_code = %s
            ORDER BY rule_id
        """, (code.upper(),))
        rows = cur.fetchall()
        cur.close()
        return [
            {
                "rule_id":                    r["rule_id"],
                "rule_name":                  r.get("rule_name") or r["rule_id"],
                "category":                   r.get("category") or "GENERAL",
                "default_debit":              r.get("default_debit") or 0,
                "is_enabled":                 bool(r["is_enabled"]),
                "debit_points_override":      r["debit_points_override"],
                "debit_override_active":      bool(r["debit_override_active"]) if r["debit_override_active"] is not None else False,
                "flat_extra_override":        r["flat_extra_override"],
                "flat_extra_override_active": bool(r["flat_extra_override_active"]) if r["flat_extra_override_active"] is not None else False,
            }
            for r in rows
        ]
    finally:
        release(conn)


@router.put("/{code}/rules/{rule_id}")
def update_rule(code: str, rule_id: str, request: Request, body: RuleUpdate, current: CurrentUser):
    """Update rule assignment — only modify fields that are explicitly provided.
    This preserves existing debit/flat-extra overrides when only is_enabled is toggled."""
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admins only")
    conn, release = _get_db(request)
    try:
        if not _product_owned(conn, code.upper(), current.tenant_id):
            raise HTTPException(404, f"Product '{code}' not found")
        cur = conn.cursor()

        # Build dynamic SET clause — only update fields that are not None
        updates = {"is_enabled": body.is_enabled}
        if body.debit_points_override is not None:
            updates["debit_points_override"] = body.debit_points_override
        if body.debit_override_active is not None:
            updates["debit_override_active"] = body.debit_override_active
        if body.flat_extra_override is not None:
            updates["flat_extra_override"] = body.flat_extra_override
        if body.flat_extra_override_active is not None:
            updates["flat_extra_override_active"] = body.flat_extra_override_active

        set_clause = ", ".join(f"{k}=%s" for k in updates.keys())
        insert_values = [
            code.upper(), rule_id,
            body.is_enabled,
            body.debit_points_override,
            body.debit_override_active,
            body.flat_extra_override,
            body.flat_extra_override_active,
        ]

        cur.execute(f"""
            INSERT INTO product_rules
                (product_code, rule_id, is_enabled, debit_points_override,
                 debit_override_active, flat_extra_override, flat_extra_override_active)
            VALUES (%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (product_code, rule_id) DO UPDATE SET
                {set_clause}
        """, (*insert_values, *updates.values()))
        conn.commit()
        cur.close()
        return {"status": "ok", "rule_id": rule_id}
    finally:
        release(conn)


@router.delete("/{code}/rules/{rule_id}")
def delete_rule_assignment(code: str, rule_id: str, request: Request, current: CurrentUser):
    """Remove a rule assignment from a product."""
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admins only")
    conn, release = _get_db(request)
    try:
        if not _product_owned(conn, code.upper(), current.tenant_id):
            raise HTTPException(404, f"Product '{code}' not found")
        cur = conn.cursor()
        cur.execute(
            "DELETE FROM product_rules WHERE product_code=%s AND rule_id=%s",
            (code.upper(), rule_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(404, f"Rule '{rule_id}' not assigned to product '{code}'")
        conn.commit()
        cur.close()
        _log(conn, current, "product_rules", f"{code.upper()}:{rule_id}", "product_rules.delete",
             before={"product_code": code.upper(), "rule_id": rule_id})
        return {"status": "deleted", "rule_id": rule_id}
    except HTTPException:
        raise
    except Exception as e:
        conn.rollback()
        raise HTTPException(500, str(e))
    finally:
        release(conn)


# ── Thresholds ─────────────────────────────────────────────────────────────────

@router.get("/{code}/thresholds")
def get_thresholds(code: str, request: Request, current: CurrentUser):
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        # Try dedicated thresholds table first
        try:
            cur.execute("""
                SELECT stp_threshold, refer_threshold, decline_threshold,
                       max_table_rating, max_flat_extra,
                       effective_date, expiry_date
                FROM product_decision_thresholds
                WHERE product_code = %s AND tenant_id = %s::uuid
                ORDER BY created_at DESC LIMIT 1
            """, (code.upper(), current.tenant_id))
            row = cur.fetchone()
            if row:
                cur.close()
                # Table column is expiry_date; frontend contract uses expire_date.
                # change_reason has no column in this table — kept as None for API compat.
                return {
                    "stp_threshold":    row["stp_threshold"],
                    "refer_threshold":  row["refer_threshold"],
                    "decline_threshold":row["decline_threshold"],
                    "max_table_rating": row["max_table_rating"],
                    "max_flat_extra":   float(row["max_flat_extra"]) if row["max_flat_extra"] else 10.0,
                    "effective_date":   str(row["effective_date"])[:10] if row["effective_date"] else None,
                    "expire_date":      str(row["expiry_date"])[:10]    if row["expiry_date"]    else None,
                    "change_reason":    None,
                }
        except Exception:
            pass  # table may not exist yet, fall through

        # Fallback to products table inline columns
        cur.execute("""
            SELECT stp_threshold, refer_threshold, decline_threshold
            FROM products WHERE product_code = %s AND tenant_id = %s::uuid
        """, (code.upper(), current.tenant_id))
        row2 = cur.fetchone()
        cur.close()
        if row2:
            return {
                "stp_threshold":    row2["stp_threshold"]    or 50,
                "refer_threshold":  row2["refer_threshold"]  or 150,
                "decline_threshold":row2["decline_threshold"] or 300,
                "max_table_rating": 16,
                "max_flat_extra":   10.0,
            }
        return {}
    finally:
        release(conn)


@router.put("/{code}/thresholds")
def save_thresholds(code: str, request: Request, body: ThresholdUpdate, current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admins only")
    if not (body.stp_threshold < body.refer_threshold < body.decline_threshold):
        raise HTTPException(400, "Must satisfy: STP < Refer < Decline")
    conn, release = _get_db(request)
    try:
        if not _product_owned(conn, code.upper(), current.tenant_id):
            raise HTTPException(404, f"Product '{code}' not found")
        cur = conn.cursor()
        # Try dedicated thresholds table first
        try:
            # Table is per-(tenant, product) with several NOT NULL risk-flag
            # columns that have no UI. Mirrors scripts/db/seed_demo_data.py.
            # change_reason has no column here; expiry_date is the column name
            # (frontend/API contract keeps calling it expire_date).
            cur.execute("""
                INSERT INTO product_decision_thresholds
                    (id, tenant_id, product_code,
                     stp_threshold, refer_threshold, decline_threshold,
                     max_table_rating, max_flat_extra,
                     allow_permanent_flat_extra, allow_exclusion_riders,
                     max_income_multiple, max_net_worth_multiple, large_face_threshold,
                     version, created_by, created_at, effective_date, expiry_date)
                VALUES
                    (gen_random_uuid(), %s::uuid, %s,
                     %s, %s, %s,
                     %s, %s,
                     false, true,
                     20, 5.0, 10000000,
                     1, %s, now(), %s, %s)
                ON CONFLICT (tenant_id, product_code) DO UPDATE SET
                    stp_threshold     = EXCLUDED.stp_threshold,
                    refer_threshold   = EXCLUDED.refer_threshold,
                    decline_threshold = EXCLUDED.decline_threshold,
                    max_table_rating  = EXCLUDED.max_table_rating,
                    max_flat_extra    = EXCLUDED.max_flat_extra,
                    effective_date    = EXCLUDED.effective_date,
                    expiry_date       = EXCLUDED.expiry_date,
                    version           = product_decision_thresholds.version + 1,
                    updated_by        = %s,
                    updated_at        = now()
            """, (
                current.tenant_id or "00000000-0000-0000-0000-000000000001", code.upper(),
                body.stp_threshold, body.refer_threshold, body.decline_threshold,
                body.max_table_rating, body.max_flat_extra,
                current.username,
                body.effective_date or None, body.expire_date or None,
                current.username,
            ))
        except Exception:
            pass  # table may not exist, fall through to products update

        # Always update products table inline columns too
        cur.execute("""
            UPDATE products
            SET stp_threshold=%s, refer_threshold=%s, decline_threshold=%s, updated_at=now()
            WHERE product_code=%s AND tenant_id=%s::uuid
        """, (body.stp_threshold, body.refer_threshold, body.decline_threshold, code.upper(), current.tenant_id))

        conn.commit()
        cur.close()
        return {"status": "saved", "product_code": code.upper()}
    except HTTPException:
        raise
    except Exception as e:
        conn.rollback()
        raise HTTPException(500, str(e))
    finally:
        release(conn)


# ── Build Table ────────────────────────────────────────────────────────────────

@router.get("/{code}/build-table")
def get_build_table(code: str, request: Request, current: CurrentUser):
    conn, release = _get_db(request)
    try:
        if not _product_owned(conn, code.upper(), current.tenant_id):
            raise HTTPException(404, f"Product '{code}' not found")
        cur = conn.cursor()
        cur.execute("""
            SELECT bmi_min, bmi_max, debit_points, is_decline, band_label
            FROM product_build_table
            WHERE product_code = %s
            ORDER BY bmi_min
        """, (code.upper(),))
        rows = cur.fetchall()
        cur.close()
        return [
            {
                "bmi_min":      float(r["bmi_min"]),
                "bmi_max":      float(r["bmi_max"]),
                "debit_points": int(r["debit_points"]),
                "is_decline":   bool(r["is_decline"]),
                "band_label":   r["band_label"] or "",
            }
            for r in rows
        ]
    finally:
        release(conn)


@router.post("/{code}/build-table")
def add_build_band(code: str, request: Request, body: BuildBand, current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admins only")
    if body.bmi_min >= body.bmi_max:
        raise HTTPException(400, "BMI Min must be less than BMI Max")
    conn, release = _get_db(request)
    try:
        if not _product_owned(conn, code.upper(), current.tenant_id):
            raise HTTPException(404, f"Product '{code}' not found")
        cur = conn.cursor()
        # Prevent overlapping BMI bands
        cur.execute("""
            SELECT 1 FROM product_build_table
            WHERE product_code = %s
              AND bmi_min < %s AND bmi_max > %s
            LIMIT 1
        """, (code.upper(), body.bmi_max, body.bmi_min))
        if cur.fetchone():
            raise HTTPException(400, "BMI band overlaps with an existing band for this product")
        cur.execute("""
            INSERT INTO product_build_table
                (product_code, bmi_min, bmi_max, debit_points, is_decline, band_label)
            VALUES (%s,%s,%s,%s,%s,%s)
            ON CONFLICT (product_code, bmi_min, bmi_max) DO UPDATE SET
                debit_points = EXCLUDED.debit_points,
                is_decline   = EXCLUDED.is_decline,
                band_label   = EXCLUDED.band_label
        """, (code.upper(), body.bmi_min, body.bmi_max, body.debit_points, body.is_decline, body.band_label))
        conn.commit()
        cur.close()
        return {"status": "saved", "product_code": code.upper()}
    finally:
        release(conn)


@router.delete("/{code}/build-table")
def delete_build_band(code: str, request: Request, body: DeleteBand, current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admins only")
    conn, release = _get_db(request)
    try:
        if not _product_owned(conn, code.upper(), current.tenant_id):
            raise HTTPException(404, f"Product '{code}' not found")
        cur = conn.cursor()
        cur.execute(
            "DELETE FROM product_build_table WHERE product_code=%s AND bmi_min=%s AND bmi_max=%s",
            (code.upper(), body.bmi_min, body.bmi_max)
        )
        conn.commit()
        cur.close()
        return {"status": "deleted"}
    finally:
        release(conn)


@router.post("/extract-from-doc", response_model=ExtractResponse)
async def extract_product_from_document(
    file: UploadFile = File(...),
    current: CurrentUser = None,
):
    """
    Extract product configuration from uploaded PDF/Word document.

    Uses AI (Ollama) with few-shot prompting to extract structured product data.
    Returns a draft for human review before creating the actual product.
    """
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admins only")

    # Validate file type
    allowed_extensions = {".pdf", ".docx", ".doc"}
    file_ext = os.path.splitext(file.filename)[1].lower()
    if file_ext not in allowed_extensions:
        raise HTTPException(400, f"Unsupported file type. Allowed: {', '.join(allowed_extensions)}")

    # Save uploaded file to temp location
    temp_dir = tempfile.mkdtemp(prefix="riskuw_extract_")
    temp_path = os.path.join(temp_dir, file.filename)

    try:
        with open(temp_path, "wb") as f:
            shutil.copyfileobj(file.file, f)

        # Run extraction
        from backend.services.product_extraction import extract_product_from_document, save_product_draft
        from database import get_conn, release_conn

        result = await extract_product_from_document(
            file_path=temp_path,
            tenant_id=str(current.tenant_id),
        )

        # Get user UUID for reviewer_id
        conn = get_conn()
        user_uuid = None
        try:
            cur = conn.cursor()
            cur.execute("SET LOCAL app.current_tenant_id = %s", (str(current.tenant_id),))
            cur.execute("SELECT id::text FROM uw_user WHERE username = %s AND is_deleted = false", (current.username,))
            row = cur.fetchone()
            if row:
                user_uuid = row[0] if isinstance(row, tuple) else row.get("id")
            cur.close()
        finally:
            release_conn(conn)

        # Save as draft
        draft_id = await save_product_draft(
            tenant_id=str(current.tenant_id),
            extraction_result=result,
            filename=file.filename,
            uploaded_by=user_uuid or current.username,  # fallback to username if UUID not found
        )

        # Prepare evidence for response
        evidence_response = [
            {
                "field": e.field,
                "value": e.value,
                "source_text": e.source_text,
                "page": e.page,
                "confidence": round(e.confidence, 2),
            }
            for e in result.evidence
        ]

        return ExtractResponse(
            draft_id=draft_id,
            product_config=result.product_config.model_dump(),
            evidence=evidence_response,
            warnings=result.warnings,
            model_version=result.model_version,
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, f"Extraction failed: {str(e)}")
    finally:
        # Cleanup temp file
        try:
            shutil.rmtree(temp_dir)
        except Exception:
            pass


# ── Internal: Bulk Rule Assignment (used by bundles router) ─────────────────────

class BulkRuleIn(BaseModel):
    rule_id: str
    source_type: str  # 'LIBRARY' or 'CUSTOM'
    is_enabled: bool = True
    debit_points_override: int | None = None
    flat_extra_override: float | None = None


def assign_bulk_rules_internal(
    tenant_id: str,
    product_code: str,
    rules: list[BulkRuleIn],
    replace_existing: bool,
    username: str,
) -> dict:
    """
    Internal function to assign multiple rules to a product.
    Used by both the product rules bulk endpoint and bundle assignment.
    """
    from database import get_conn, release_conn
    import psycopg2.extras

    conn = get_conn()
    conn.cursor_factory = psycopg2.extras.RealDictCursor
    try:
        # Verify product ownership
        cur = conn.cursor()
        if not _product_owned(conn, product_code.upper(), tenant_id):
            raise HTTPException(404, f"Product '{product_code}' not found")

        if replace_existing:
            cur.execute(
                "DELETE FROM product_rules WHERE product_code=%s",
                (product_code.upper(),),
            )

        assigned = 0
        for rule in rules:
            cur.execute(
                """
                INSERT INTO product_rules
                    (product_code, rule_id, is_enabled, debit_points_override,
                     debit_override_active, flat_extra_override, flat_extra_override_active)
                VALUES (%s,%s,%s,%s,
                        %s,%s,%s)
                ON CONFLICT (product_code, rule_id) DO UPDATE SET
                    is_enabled = EXCLUDED.is_enabled,
                    debit_points_override = EXCLUDED.debit_points_override,
                    debit_override_active = EXCLUDED.debit_override_active,
                    flat_extra_override = EXCLUDED.flat_extra_override,
                    flat_extra_override_active = EXCLUDED.flat_extra_override_active
                """,
                (
                    product_code.upper(),
                    rule.rule_id,
                    rule.is_enabled,
                    rule.debit_points_override,
                    rule.debit_points_override is not None,
                    rule.flat_extra_override,
                    rule.flat_extra_override is not None,
                ),
            )
            assigned += 1

        conn.commit()
        cur.close()

        # Audit log
        try:
            from services.audit import log_event
            log_event(
                conn,
                event_category="CONFIG",
                event_type="product_rules.bulk_assign",
                actor_username=username,
                actor_role="admin",
                tenant_id=str(tenant_id),
                entity_type="product_rules",
                entity_id=f"{product_code.upper()}:bulk",
                entity_ref=f"{product_code.upper()}:bulk",
                after_state={
                    "product_code": product_code.upper(),
                    "replace_existing": replace_existing,
                    "rules": [
                        {
                            "rule_id": r.rule_id,
                            "source_type": r.source_type,
                            "is_enabled": r.is_enabled,
                        }
                        for r in rules
                    ],
                },
            )
        except Exception:
            pass

        return {"status": "assigned", "product_code": product_code.upper(), "rules_assigned": assigned}
    finally:
        release_conn(conn)


# ── Upsert helpers for rollback ───────────────────────────────────────────────────

def _upsert_product(cur, tenant_id: str, product_code: str, data: dict, username: str):
    """Upsert product core data."""
    # Remove fields that shouldn't be updated
    for f in ("id", "created_at", "updated_at", "version", "tenant_id"):
        data.pop(f, None)

    # Build SET clause
    set_parts = []
    values = []
    DATE_FIELDS = {"effective_date", "expire_date"}
    for k, v in data.items():
        if k in DATE_FIELDS:
            set_parts.append(f"{k}=%s::date")
        else:
            set_parts.append(f"{k}=%s")
        values.append(v)

    sets = ", ".join(set_parts)
    cur.execute(
        f"UPDATE products SET {sets}, updated_at=now() "
        "WHERE product_code=%s AND tenant_id=%s::uuid",
        (*values, product_code.upper(), tenant_id)
    )


def _upsert_rules(cur, tenant_id: str, product_code: str, rules: list, username: str):
    """Upsert product rules."""
    # Delete existing rules for this product
    cur.execute("DELETE FROM product_rules WHERE product_code=%s", (product_code.upper(),))

    # Insert new rules
    for rule in rules:
        rule_code = rule.get("rule_id") or rule.get("rule_name")
        if not rule_code:
            continue
        cur.execute("""
            INSERT INTO product_rules
                (product_code, rule_id, rule_name, category, default_debit, is_enabled,
                 debit_points_override, debit_override_active, flat_extra_override, flat_extra_override_active)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (product_code, rule_id) DO UPDATE SET
                rule_name = EXCLUDED.rule_name,
                category = EXCLUDED.category,
                default_debit = EXCLUDED.default_debit,
                is_enabled = EXCLUDED.is_enabled,
                debit_points_override = EXCLUDED.debit_points_override,
                debit_override_active = EXCLUDED.debit_override_active,
                flat_extra_override = EXCLUDED.flat_extra_override,
                flat_extra_override_active = EXCLUDED.flat_extra_override_active
        """, (
            product_code.upper(),
            rule_code,
            rule.get("rule_name") or rule_code,
            rule.get("category") or "GENERAL",
            rule.get("default_debit") or 0,
            rule.get("is_enabled", True),
            rule.get("debit_points_override"),
            rule.get("debit_override_active", False),
            rule.get("flat_extra_override"),
            rule.get("flat_extra_override_active", False),
        ))


def _upsert_thresholds(cur, tenant_id: str, product_code: str, thresholds: list, username: str):
    """Upsert product thresholds."""
    for t in thresholds:
        cur.execute("""
            INSERT INTO product_decision_thresholds
                (id, tenant_id, product_code,
                 stp_threshold, refer_threshold, decline_threshold,
                 max_table_rating, max_flat_extra,
                 allow_permanent_flat_extra, allow_exclusion_riders,
                 max_income_multiple, max_net_worth_multiple, large_face_threshold,
                 version, created_by, created_at, effective_date, expiry_date)
            VALUES
                (gen_random_uuid(), %s::uuid, %s,
                 %s, %s, %s,
                 %s, %s,
                 false, true,
                 20, 5.0, 10000000,
                 1, %s, now(), %s, %s)
            ON CONFLICT (tenant_id, product_code) DO UPDATE SET
                stp_threshold     = EXCLUDED.stp_threshold,
                refer_threshold   = EXCLUDED.refer_threshold,
                decline_threshold = EXCLUDED.decline_threshold,
                max_table_rating  = EXCLUDED.max_table_rating,
                max_flat_extra    = EXCLUDED.max_flat_extra,
                effective_date    = EXCLUDED.effective_date,
                expiry_date       = EXCLUDED.expiry_date,
                version           = product_decision_thresholds.version + 1,
                updated_by        = %s,
                updated_at        = now()
        """, (
            tenant_id, product_code.upper(),
            t.get("stp_threshold", 50), t.get("refer_threshold", 150), t.get("decline_threshold", 300),
            t.get("max_table_rating", 16), t.get("max_flat_extra", 10.0),
            username,
            t.get("effective_date"), t.get("expire_date"),
            username,
        ))


def _upsert_build_table(cur, tenant_id: str, product_code: str, build_table: list, username: str):
    """Upsert product build table."""
    # Delete existing
    cur.execute("DELETE FROM product_build_table WHERE product_code=%s", (product_code.upper(),))

    for band in build_table:
        cur.execute("""
            INSERT INTO product_build_table
                (product_code, bmi_min, bmi_max, debit_points, is_decline, band_label)
            VALUES (%s,%s,%s,%s,%s,%s)
            ON CONFLICT (product_code, bmi_min, bmi_max) DO UPDATE SET
                debit_points = EXCLUDED.debit_points,
                is_decline   = EXCLUDED.is_decline,
                band_label   = EXCLUDED.band_label
        """, (
            product_code.upper(),
            band.get("bmi_min"), band.get("bmi_max"),
            band.get("debit_points", 0), band.get("is_decline", False),
            band.get("band_label", ""),
        ))


def _upsert_formulas(cur, tenant_id: str, product_code: str, formulas: list, username: str):
    """Upsert product formulas (uw_formula)."""
    for f in formulas:
        cur.execute("""
            INSERT INTO uw_formula
                (id, tenant_id, product_code, formula_name, description, formula_type,
                 is_active, effective_date, expiry_date, created_by, updated_by, version)
            VALUES
                (gen_random_uuid(), %s::uuid, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (id) DO UPDATE SET
                formula_name = EXCLUDED.formula_name,
                description = EXCLUDED.description,
                formula_type = EXCLUDED.formula_type,
                is_active = EXCLUDED.is_active,
                effective_date = EXCLUDED.effective_date,
                expiry_date = EXCLUDED.expiry_date,
                updated_by = EXCLUDED.updated_by,
                updated_at = now()
        """, (
            tenant_id, product_code.upper(),
            f.get("formula_name"), f.get("description"), f.get("formula_type", "BASE_PREMIUM"),
            f.get("is_active", True), f.get("effective_date"), f.get("expiry_date"),
            username, username, f.get("version", 1),
        ))


def _upsert_uw_scales(cur, tenant_id: str, product_code: str, uw_scales: list, username: str):
    """Upsert product UW scales (uw_product_scale -> uw_rate_scale)."""
    for scale in uw_scales:
        # Upsert uw_rate_scale first
        scale_id = scale.get("scale_id")
        if not scale_id:
            # Generate new scale_id if not provided
            import uuid
            scale_id = str(uuid.uuid4())

        cur.execute("""
            INSERT INTO uw_rate_scale
                (id, tenant_id, name, description, scale_type, premium_output_type,
                 is_active, created_by, updated_by)
            VALUES
                (%s::uuid, %s::uuid, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (id) DO UPDATE SET
                name = EXCLUDED.name,
                description = EXCLUDED.description,
                scale_type = EXCLUDED.scale_type,
                premium_output_type = EXCLUDED.premium_output_type,
                is_active = EXCLUDED.is_active,
                updated_by = EXCLUDED.updated_by,
                updated_at = now()
        """, (
            scale_id, tenant_id,
            scale.get("scale_name"), scale.get("scale_description"),
            scale.get("scale_type", "UW"), scale.get("premium_output_type"),
            scale.get("is_active", True), username, username,
        ))

        # Upsert uw_product_scale link
        cur.execute("""
            INSERT INTO uw_product_scale
                (product_code, scale_id, effective_from, created_by)
            VALUES
                (%s, %s::uuid, %s, %s)
            ON CONFLICT (product_code, scale_id) DO UPDATE SET
                effective_from = EXCLUDED.effective_from
        """, (
            product_code.upper(),
            scale_id,
            scale.get("effective_from"),
            username,
        ))
