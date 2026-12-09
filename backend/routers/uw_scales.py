"""
routers/uw_scales.py
────────────────────
UW Scales & Premium Rate Scales — CRUD endpoints.

Mount in main.py:
    from routers.uw_scales import router as uw_scales_router
    app.include_router(uw_scales_router, prefix="/uw-scales", tags=["UW Scales"])
"""

import uuid
from datetime import date
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, status, Request
from pydantic import BaseModel, field_validator, model_validator

from deps import CurrentUser   # same as queue.py, batch.py, etc.

router = APIRouter()


# ── DB helper ───────────────────────────────────────────────────────────────────
# Use request-scoped connection so RLS session variables (set by middleware) are available.
# The middleware sets app.current_tenant_id via SET (session-scoped), which persists across rollback.
# Return a release function that passes the request so release_conn knows not to release
# request-scoped connections (middleware manages their lifecycle).
def _get_db(request=None):
    from database import get_conn, release_conn
    conn = get_conn(request, use_request_conn=True)
    def _release(c):
        release_conn(c, request)
    return conn, _release


# ── Constants ─────────────────────────────────────────────────────────────────
VALID_PARAMETERS = [
    "age", "gender", "smoker", "bmi",
    "bp_systolic", "bp_diastolic", "occupation_class",
    "policy_term", "sum_assured", "urine_albumin", "family_history",
]
ADMIN_ROLES = {"admin", "super_admin"}


# ── Pydantic models ───────────────────────────────────────────────────────────
class ParameterIn(BaseModel):
    parameter_name: str
    parameter_type: str = "RANGE"
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    sort_order: int = 0

    @field_validator("parameter_name")
    @classmethod
    def valid_param(cls, v: str) -> str:
        if v not in VALID_PARAMETERS:
            raise ValueError(f"parameter_name must be one of {VALID_PARAMETERS}")
        return v

    @field_validator("parameter_type")
    @classmethod
    def valid_type(cls, v: str) -> str:
        if v not in ("RANGE", "DISCRETE"):
            raise ValueError("parameter_type must be RANGE or DISCRETE")
        return v


class DetailIn(BaseModel):
    age_from: int
    age_to: int
    value: float
    sort_order: int = 0

    @model_validator(mode="after")
    def age_order(self) -> "DetailIn":
        if self.age_to < self.age_from:
            raise ValueError("age_to must be >= age_from")
        return self


class TrancheIn(BaseModel):
    description: str
    effective_date: date
    expiry_date: Optional[date] = None
    parameter_logic: str = "AND"
    sort_order: int = 0
    parameters: list[ParameterIn] = []
    details: list[DetailIn] = []

    @field_validator("parameter_logic")
    @classmethod
    def valid_logic(cls, v: str) -> str:
        if v not in ("AND", "OR"):
            raise ValueError("parameter_logic must be AND or OR")
        return v

    @model_validator(mode="after")
    def date_order(self) -> "TrancheIn":
        if self.expiry_date and self.expiry_date <= self.effective_date:
            raise ValueError("expiry_date must be after effective_date")
        return self


class ScaleIn(BaseModel):
    name: str
    description: Optional[str] = None
    scale_type: str
    premium_output_type: Optional[str] = None
    is_active: bool = True
    tranches: list[TrancheIn] = []

    @field_validator("scale_type")
    @classmethod
    def valid_scale_type(cls, v: str) -> str:
        if v not in ("UW", "PREMIUM"):
            raise ValueError("scale_type must be UW or PREMIUM")
        return v

    @model_validator(mode="after")
    def premium_needs_output_type(self) -> "ScaleIn":
        if self.scale_type == "PREMIUM" and not self.premium_output_type:
            raise ValueError("premium_output_type required when scale_type is PREMIUM")
        if self.premium_output_type and self.premium_output_type not in (
            "RATE_PER_THOUSAND", "MULTIPLIER"
        ):
            raise ValueError("premium_output_type must be RATE_PER_THOUSAND or MULTIPLIER")
        return self


class ProductScaleIn(BaseModel):
    product_code: str
    scale_id: str
    effective_from: date = date.today()


# ── Helpers ───────────────────────────────────────────────────────────────────
def _row(r: Any) -> dict:
    return dict(r) if r else {}

def _rows(rs: Any) -> list[dict]:
    return [dict(r) for r in rs]

def _require_admin(user: CurrentUser):
    if user.role not in ADMIN_ROLES:
        raise HTTPException(status_code=403, detail="Admin role required")

def _get_tenant(user: CurrentUser, *, require_tenant: bool = False) -> str | None:
    """Get tenant_id from JWT token (already validated by auth dependency).

    For super_admin users, tenant_id may be None in the token (no tenant assigned).
    If require_tenant is True (for write operations), query the database to get
    the user's tenant_id from uw_user table. This works because middleware has
    already set app.current_tenant_id session variable.

    Returns None for super_admin read operations (meaning "all tenants"),
    or the tenant_id string for write operations or non-super_admin users.
    """
    if user.tenant_id:
        return user.tenant_id

    # super_admin without tenant_id in token
    if user.role == "super_admin":
        if require_tenant:
            # Query database for user's tenant_id (middleware has set RLS session vars)
            from database import get_conn, release_conn
            conn = get_conn(use_request_conn=True)
            try:
                cur = conn.cursor()
                cur.execute("SELECT tenant_id::text FROM uw_user WHERE username=%s", (user.username,))
                row = cur.fetchone()
                cur.close()
                if row:
                    return str(row[0]) if isinstance(row, tuple) else str(row.get("tenant_id"))
            finally:
                release_conn(conn, request=None)
        return None  # For read operations: "all tenants"

    raise HTTPException(status_code=403, detail="User tenant not found in token")


# ── Scale list & detail ───────────────────────────────────────────────────────

@router.get("/", summary="List all scales")
def list_scales(
    request: Request,
    scale_type: Optional[str] = None,
    active_only: bool = True,
    user: CurrentUser = CurrentUser,
):
    conn, release = _get_db(request)
    try:
        tenant_id = _get_tenant(user)
        cur = conn.cursor()
        if tenant_id:
            q = """
                SELECT s.*, COUNT(t.id) AS tranche_count
                FROM uw_rate_scale s
                LEFT JOIN uw_scale_tranche t ON t.scale_id = s.id
                WHERE s.tenant_id = %s::uuid
            """
            params: list = [tenant_id]
        else:
            # super_admin: see all scales across all tenants
            q = """
                SELECT s.*, COUNT(t.id) AS tranche_count
                FROM uw_rate_scale s
                LEFT JOIN uw_scale_tranche t ON t.scale_id = s.id
            """
            params = []
        if scale_type:
            q += " AND s.scale_type = %s"; params.append(scale_type)
        if active_only:
            q += " AND s.is_active = true"
        q += " GROUP BY s.id ORDER BY s.created_at DESC"
        cur.execute(q, params)
        rows = _rows(cur.fetchall())
        cur.close()
        return rows
    finally:
        release(conn)


@router.get("/product-attachments/", summary="List product-scale attachments")
def list_attachments(
    request: Request,
    product_code: Optional[str] = None,
    user: CurrentUser = CurrentUser,
):
    conn, release = _get_db(request)
    try:
        tenant_id = _get_tenant(user)
        cur = conn.cursor()
        if tenant_id:
            # Join with products table to ensure we only return attachments
            # for products belonging to the current tenant.
            q = """
                SELECT ps.*, s.name AS scale_name, s.scale_type, s.premium_output_type
                FROM uw_product_scale ps
                JOIN uw_rate_scale s ON s.id = ps.scale_id
                JOIN products p ON p.product_code = ps.product_code
                WHERE p.tenant_id = %s::uuid
            """
            params: list = [tenant_id]
        else:
            # super_admin: see all attachments across all tenants
            q = """
                SELECT ps.*, s.name AS scale_name, s.scale_type, s.premium_output_type
                FROM uw_product_scale ps
                JOIN uw_rate_scale s ON s.id = ps.scale_id
                JOIN products p ON p.product_code = ps.product_code
            """
            params = []
        if product_code:
            q += " AND ps.product_code = %s"; params.append(product_code)
        q += " ORDER BY ps.created_at DESC"
        cur.execute(q, params)
        rows = _rows(cur.fetchall())
        cur.close()
        return rows
    finally:
        release(conn)


@router.get("/{scale_id}", summary="Get scale with full tranche tree")
def get_scale(request: Request, scale_id: str, user: CurrentUser = CurrentUser):
    conn, release = _get_db(request)
    try:
        tenant_id = _get_tenant(user)
        cur = conn.cursor()
        if tenant_id:
            cur.execute(
                "SELECT * FROM uw_rate_scale WHERE id=%s AND tenant_id=%s",
                (scale_id, tenant_id),
            )
        else:
            # super_admin: can access any scale
            cur.execute(
                "SELECT * FROM uw_rate_scale WHERE id=%s",
                (scale_id,),
            )
        scale = _row(cur.fetchone())
        if not scale:
            raise HTTPException(status_code=404, detail="Scale not found")

        cur.execute(
            "SELECT * FROM uw_scale_tranche WHERE scale_id=%s ORDER BY sort_order, effective_date",
            (scale_id,),
        )
        tranches = _rows(cur.fetchall())
        for t in tranches:
            tid = t["id"]  # Already a UUID object from psycopg2
            cur.execute(
                "SELECT * FROM uw_tranche_parameter WHERE tranche_id=%s ORDER BY sort_order",
                (tid,),
            )
            t["parameters"] = _rows(cur.fetchall())
            cur.execute(
                "SELECT * FROM uw_tranche_detail WHERE tranche_id=%s ORDER BY sort_order, age_from",
                (tid,),
            )
            t["details"] = _rows(cur.fetchall())

        scale["tranches"] = tranches
        cur.close()
        return scale
    finally:
        release(conn)


# ── Scale write operations ────────────────────────────────────────────────────

@router.post("/", status_code=status.HTTP_201_CREATED, summary="Create scale with tranches")
def create_scale(request: Request, body: ScaleIn, user: CurrentUser = CurrentUser):
    _require_admin(user)
    conn, release = _get_db(request)
    try:
        tenant_id = _get_tenant(user, require_tenant=True)
        if not tenant_id:
            raise HTTPException(status_code=403, detail="Unable to determine tenant for scale creation")
        cur = conn.cursor()

        scale_id = str(uuid.uuid4())
        cur.execute(
            """
            INSERT INTO uw_rate_scale
                (id, tenant_id, name, description, scale_type,
                 premium_output_type, is_active, created_by, updated_by)
            VALUES (%s::uuid,%s::uuid,%s,%s,%s,%s,%s,%s,%s)
            """,
            (scale_id, tenant_id, body.name, body.description,
             body.scale_type, body.premium_output_type,
             body.is_active, user.username, user.username),
        )

        for tranche in body.tranches:
            tranche_id = str(uuid.uuid4())
            cur.execute(
                """
                INSERT INTO uw_scale_tranche
                    (id, scale_id, description, effective_date,
                     expiry_date, parameter_logic, sort_order)
                VALUES (%s::uuid,%s::uuid,%s,%s,%s,%s,%s)
                """,
                (tranche_id, scale_id, tranche.description,
                 tranche.effective_date, tranche.expiry_date,
                 tranche.parameter_logic, tranche.sort_order),
            )
            for p in tranche.parameters:
                cur.execute(
                    """
                    INSERT INTO uw_tranche_parameter
                        (id, tranche_id, parameter_name, parameter_type,
                         min_value, max_value, sort_order)
                    VALUES (%s::uuid,%s::uuid,%s,%s,%s,%s,%s)
                    """,
                    (str(uuid.uuid4()), tranche_id,
                     p.parameter_name, p.parameter_type,
                     p.min_value, p.max_value, p.sort_order),
                )
            for d in tranche.details:
                cur.execute(
                    """
                    INSERT INTO uw_tranche_detail
                        (id, tranche_id, age_from, age_to, value, sort_order)
                    VALUES (%s::uuid,%s::uuid,%s,%s,%s,%s)
                    """,
                    (str(uuid.uuid4()), tranche_id,
                     d.age_from, d.age_to, d.value, d.sort_order),
                )

        conn.commit()
        cur.close()
        return {"scale_id": scale_id, "message": "Scale created successfully"}
    except HTTPException:
        conn.rollback(); raise
    except Exception as exc:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        release(conn)


@router.put("/{scale_id}", summary="Update scale header")
def update_scale(request: Request, scale_id: str, body: ScaleIn, user: CurrentUser = CurrentUser):
    _require_admin(user)
    conn, release = _get_db(request)
    try:
        tenant_id = _get_tenant(user, require_tenant=True)
        if not tenant_id:
            raise HTTPException(status_code=403, detail="Unable to determine tenant for scale update")
        cur = conn.cursor()
        if user.role == "super_admin":
            cur.execute("SELECT id FROM uw_rate_scale WHERE id=%s", (scale_id,))
        else:
            cur.execute(
                "SELECT id FROM uw_rate_scale WHERE id=%s AND tenant_id=%s",
                (scale_id, tenant_id),
            )
        if not cur.fetchone():
            raise HTTPException(status_code=404, detail="Scale not found")
        cur.execute(
            """
            UPDATE uw_rate_scale
            SET name=%s, description=%s, scale_type=%s,
                premium_output_type=%s, is_active=%s, updated_by=%s
            WHERE id=%s
            """,
            (body.name, body.description, body.scale_type,
             body.premium_output_type, body.is_active,
             user.username, scale_id),
        )
        conn.commit(); cur.close()
        return {"message": "Scale updated"}
    except HTTPException:
        conn.rollback(); raise
    except Exception as exc:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        release(conn)


@router.delete("/{scale_id}", summary="Delete scale")
def delete_scale(request: Request, scale_id: str, user: CurrentUser = CurrentUser):
    _require_admin(user)
    conn, release = _get_db(request)
    try:
        tenant_id = _get_tenant(user, require_tenant=True)
        if not tenant_id:
            raise HTTPException(status_code=403, detail="Unable to determine tenant for scale deletion")
        cur = conn.cursor()
        if user.role == "super_admin":
            cur.execute("DELETE FROM uw_rate_scale WHERE id=%s", (scale_id,))
        else:
            cur.execute(
                "DELETE FROM uw_rate_scale WHERE id=%s AND tenant_id=%s",
                (scale_id, tenant_id),
            )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Scale not found")
        conn.commit(); cur.close()
        return {"message": "Scale deleted"}
    except HTTPException:
        conn.rollback(); raise
    except Exception as exc:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        release(conn)


# ── Tranche operations ────────────────────────────────────────────────────────

@router.post("/{scale_id}/tranches", status_code=201, summary="Add tranche to scale")
def add_tranche(request: Request, scale_id: str, body: TrancheIn, user: CurrentUser = CurrentUser):
    _require_admin(user)
    conn, release = _get_db(request)
    try:
        tenant_id = _get_tenant(user, require_tenant=True)
        if not tenant_id:
            raise HTTPException(status_code=403, detail="Unable to determine tenant for tranche creation")
        cur = conn.cursor()
        if user.role == "super_admin":
            cur.execute("SELECT id FROM uw_rate_scale WHERE id=%s", (scale_id,))
        else:
            cur.execute(
                "SELECT id FROM uw_rate_scale WHERE id=%s AND tenant_id=%s",
                (scale_id, tenant_id),
            )
        if not cur.fetchone():
            raise HTTPException(status_code=404, detail="Scale not found")

        tranche_id = str(uuid.uuid4())
        cur.execute(
            """
            INSERT INTO uw_scale_tranche
                (id, scale_id, description, effective_date,
                 expiry_date, parameter_logic, sort_order)
            VALUES (%s::uuid,%s,%s,%s,%s,%s,%s)
            """,
            (tranche_id, scale_id, body.description,
             body.effective_date, body.expiry_date,
             body.parameter_logic, body.sort_order),
        )
        for p in body.parameters:
            cur.execute(
                """
                INSERT INTO uw_tranche_parameter
                    (id, tranche_id, parameter_name, parameter_type,
                     min_value, max_value, sort_order)
                VALUES (%s::uuid,%s,%s,%s,%s,%s,%s)
                """,
                (str(uuid.uuid4()), tranche_id,
                 p.parameter_name, p.parameter_type,
                 p.min_value, p.max_value, p.sort_order),
            )
        for d in body.details:
            cur.execute(
                """
                INSERT INTO uw_tranche_detail
                    (id, tranche_id, age_from, age_to, value, sort_order)
                VALUES (%s::uuid,%s,%s,%s,%s,%s)
                """,
                (str(uuid.uuid4()), tranche_id,
                 d.age_from, d.age_to, d.value, d.sort_order),
            )
        conn.commit(); cur.close()
        return {"tranche_id": tranche_id, "message": "Tranche added"}
    except HTTPException:
        conn.rollback(); raise
    except Exception as exc:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        release(conn)


@router.delete("/{scale_id}/tranches/{tranche_id}", summary="Delete tranche")
def delete_tranche(request: Request, scale_id: str, tranche_id: str, user: CurrentUser = CurrentUser):
    _require_admin(user)
    conn, release = _get_db(request)
    try:
        tenant_id = _get_tenant(user, require_tenant=True)
        if not tenant_id:
            raise HTTPException(status_code=403, detail="Unable to determine tenant for tranche deletion")
        cur = conn.cursor()
        if user.role == "super_admin":
            cur.execute(
                "DELETE FROM uw_scale_tranche WHERE id=%s AND scale_id=%s",
                (tranche_id, scale_id),
            )
        else:
            # Verify scale belongs to tenant first
            cur.execute(
                "SELECT 1 FROM uw_rate_scale WHERE id=%s AND tenant_id=%s",
                (scale_id, tenant_id),
            )
            if not cur.fetchone():
                raise HTTPException(status_code=404, detail="Scale not found")
            cur.execute(
                "DELETE FROM uw_scale_tranche WHERE id=%s AND scale_id=%s",
                (tranche_id, scale_id),
            )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Tranche not found")
        conn.commit(); cur.close()
        return {"message": "Tranche deleted"}
    except HTTPException:
        conn.rollback(); raise
    except Exception as exc:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        release(conn)


# ── Product ↔ Scale attachment ────────────────────────────────────────────────

@router.post("/product-attachments/", status_code=201, summary="Attach scale to product")
def attach_to_product(request: Request, body: ProductScaleIn, user: CurrentUser = CurrentUser):
    _require_admin(user)
    conn, release = _get_db(request)
    try:
        tenant_id = _get_tenant(user, require_tenant=True)
        if not tenant_id:
            raise HTTPException(status_code=403, detail="Unable to determine tenant for attachment")
        cur = conn.cursor()
        # Verify product belongs to current tenant (or any tenant for super_admin)
        if user.role == "super_admin":
            cur.execute(
                "SELECT 1 FROM products WHERE product_code = %s",
                (body.product_code,),
            )
        else:
            cur.execute(
                "SELECT 1 FROM products WHERE product_code = %s AND tenant_id = %s::uuid",
                (body.product_code, tenant_id),
            )
        if not cur.fetchone():
            raise HTTPException(status_code=404, detail=f"Product '{body.product_code}' not found")
        # Verify scale belongs to current tenant (or any tenant for super_admin)
        if user.role == "super_admin":
            cur.execute(
                "SELECT 1 FROM uw_rate_scale WHERE id = %s::uuid",
                (body.scale_id,),
            )
        else:
            cur.execute(
                "SELECT 1 FROM uw_rate_scale WHERE id = %s::uuid AND tenant_id = %s::uuid",
                (body.scale_id, tenant_id),
            )
        if not cur.fetchone():
            raise HTTPException(status_code=404, detail="Scale not found")
        cur.execute(
            """
            INSERT INTO uw_product_scale (id, product_code, scale_id, effective_from, created_by)
            VALUES (%s::uuid, %s, %s::uuid, %s, %s)
            ON CONFLICT (product_code, scale_id) DO NOTHING
            """,
            (str(uuid.uuid4()), body.product_code,
             body.scale_id, body.effective_from, user.username),
        )
        conn.commit()
        cur.close()
        return {"message": "Scale attached to product"}
    except HTTPException:
        conn.rollback()
        raise
    except Exception as exc:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        release(conn)


@router.delete("/product-attachments/{attachment_id}", summary="Remove attachment")
def detach_from_product(request: Request, attachment_id: str, user: CurrentUser = CurrentUser):
    _require_admin(user)
    conn, release = _get_db(request)
    try:
        tenant_id = _get_tenant(user, require_tenant=True)
        if not tenant_id:
            raise HTTPException(status_code=403, detail="Unable to determine tenant for detachment")
        cur = conn.cursor()
        # Verify attachment exists and belongs to a product in current tenant
        if user.role == "super_admin":
            cur.execute(
                """
                DELETE FROM uw_product_scale ps
                USING products p
                WHERE ps.id = %s::uuid
                  AND p.product_code = ps.product_code
                """,
                (attachment_id,),
            )
        else:
            cur.execute(
                """
                DELETE FROM uw_product_scale ps
                USING products p
                WHERE ps.id = %s::uuid
                  AND p.product_code = ps.product_code
                  AND p.tenant_id = %s::uuid
                """,
                (attachment_id, tenant_id),
            )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Attachment not found")
        conn.commit()
        cur.close()
        return {"message": "Attachment removed"}
    except HTTPException:
        conn.rollback()
        raise
    except Exception as exc:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        release(conn)


# ── Evaluate (called by UW engine) ────────────────────────────────────────────

@router.post("/evaluate/", summary="Evaluate a scale against applicant data")
def evaluate_scale(request: Request, body: dict, user: CurrentUser = CurrentUser):
    scale_id  = body.get("scale_id")
    applicant = body.get("applicant", {})
    today     = date.today()

    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT t.* FROM uw_scale_tranche t
            WHERE t.scale_id = %s::uuid
              AND t.effective_date <= %s
              AND (t.expiry_date IS NULL OR t.expiry_date >= %s)
            ORDER BY t.sort_order
            """,
            (scale_id, today, today),
        )
        tranches = _rows(cur.fetchall())
        matched  = []

        for tranche in tranches:
            tid = tranche["id"]  # Already a UUID object from psycopg2
            cur.execute(
                "SELECT * FROM uw_tranche_parameter WHERE tranche_id=%s", (tid,)
            )
            params  = _rows(cur.fetchall())
            results = []
            for p in params:
                app_val = applicant.get(p["parameter_name"])
                if app_val is None:
                    results.append(False); continue
                app_val = float(app_val)
                min_v   = float(p["min_value"]) if p["min_value"] is not None else None
                max_v   = float(p["max_value"]) if p["max_value"] is not None else None
                ok      = True
                if min_v is not None and app_val < min_v: ok = False
                if max_v is not None and app_val > max_v: ok = False
                results.append(ok)

            if all(results) if tranche["parameter_logic"] == "AND" else any(results):
                matched.append(tranche)

        if len(matched) > 1:
            raise HTTPException(
                status_code=409,
                detail=f"Multiple tranches matched ({len(matched)}). Fix overlapping tranche configs.",
            )
        if not matched:
            cur.close()
            return {"matched": False, "message": "No tranche matched"}

        tranche = matched[0]
        age     = applicant.get("age")
        output  = None
        if age is not None:
            cur.execute(
                """
                SELECT * FROM uw_tranche_detail
                WHERE tranche_id=%s AND age_from <= %s AND age_to >= %s
                ORDER BY sort_order LIMIT 1
                """,
                (tranche["id"], age, age),
            )
            detail = _row(cur.fetchone())
            if detail:
                output = float(detail["value"])

        cur.close()
        return {
            "matched":             True,
            "tranche_id":          str(tranche["id"]),
            "tranche_description": tranche["description"],
            "output_value":        output,
        }
    finally:
        release(conn)


# ── Scale Validation ──────────────────────────────────────────────────────────────

class ValidationResult(BaseModel):
    valid: bool
    errors: list[str] = []
    warnings: list[str] = []


@router.post("/{scale_id}/validate", summary="Validate scale configuration")
def validate_scale(request: Request, scale_id: str, user: CurrentUser = CurrentUser):
    """Validate a scale configuration for:
    - Overlapping tranches (same effective date range)
    - Missing age coverage gaps
    - Parameter completeness
    - Rating category consistency
    """
    conn, release = _get_db(request)
    try:
        tenant_id = _get_tenant(user)
        cur = conn.cursor()
        if tenant_id:
            cur.execute(
                "SELECT * FROM uw_rate_scale WHERE id=%s AND tenant_id=%s",
                (scale_id, tenant_id),
            )
        else:
            # super_admin: can validate any scale
            cur.execute(
                "SELECT * FROM uw_rate_scale WHERE id=%s",
                (scale_id,),
            )
        scale = _row(cur.fetchone())
        if not scale:
            raise HTTPException(status_code=404, detail="Scale not found")

        cur.execute(
            "SELECT * FROM uw_scale_tranche WHERE scale_id=%s ORDER BY sort_order, effective_date",
            (scale_id,),
        )
        tranches = _rows(cur.fetchall())

        errors = []
        warnings = []

        if not tranches:
            warnings.append("Scale has no tranches defined")

        # Check for overlapping effective date ranges WITH SAME PARAMETERS
        # Only flag as error if tranches have identical parameter constraints
        for i, t1 in enumerate(tranches):
            for t2 in tranches[i+1:]:
                t1_start = t1["effective_date"]
                t1_end = t1["expiry_date"] or date(9999, 12, 31)
                t2_start = t2["effective_date"]
                t2_end = t2["expiry_date"] or date(9999, 12, 31)
                if t1_start <= t2_end and t2_start <= t1_end:
                    # Check if they have different parameter constraints
                    cur.execute(
                        "SELECT parameter_name, parameter_type, min_value, max_value FROM uw_tranche_parameter WHERE tranche_id=%s ORDER BY sort_order",
                        (t1["id"],),
                    )
                    params1 = _rows(cur.fetchall())
                    cur.execute(
                        "SELECT parameter_name, parameter_type, min_value, max_value FROM uw_tranche_parameter WHERE tranche_id=%s ORDER BY sort_order",
                        (t2["id"],),
                    )
                    params2 = _rows(cur.fetchall())

                    params_differ = (params1 != params2)
                    if not params_differ:
                        errors.append(
                            f"Tranches '{t1['description']}' and '{t2['description']}' "
                            f"have overlapping effective date ranges with identical parameters"
                        )
                    else:
                        warnings.append(
                            f"Tranches '{t1['description']}' and '{t2['description']}' "
                            f"have overlapping date ranges but different parameters (OK if intentional)"
                        )

        # Check parameter completeness for each tranche
        for tranche in tranches:
            tid = tranche["id"]
            cur.execute(
                "SELECT * FROM uw_tranche_parameter WHERE tranche_id=%s ORDER BY sort_order",
                (tid,),
            )
            params = _rows(cur.fetchall())
            if not params:
                warnings.append(
                    f"Tranche '{tranche['description']}' has no parameters defined"
                )

            # Check detail coverage for age-based scales
            cur.execute(
                "SELECT * FROM uw_tranche_detail WHERE tranche_id=%s ORDER BY age_from",
                (tid,),
            )
            details = _rows(cur.fetchall())
            if details:
                # Check for gaps in age coverage
                details.sort(key=lambda d: d["age_from"])
                prev_to = -1
                for d in details:
                    if d["age_from"] > prev_to + 1 and prev_to >= 0:
                        warnings.append(
                            f"Tranche '{tranche['description']}' has age gap: "
                            f"{prev_to + 1} to {d['age_from'] - 1}"
                        )
                    prev_to = max(prev_to, d["age_to"])

        # Check rating category validity
        valid_rating_categories = {
            "STANDARD", "PREFERRED", "PREFERRED_PLUS", "STANDARD_PLUS",
            "TABLE_1", "TABLE_2", "TABLE_3", "TABLE_4", "TABLE_5", "TABLE_6",
            "TABLE_7", "TABLE_8", "TABLE_9", "TABLE_10", "TABLE_11", "TABLE_12",
            "TABLE_13", "TABLE_14", "TABLE_15", "TABLE_16",
            "FLAT_EXTRA", "PERCENTAGE_EXTRA", "TEMP_EXTRA", "PERM_EXTRA",
            "POSTPONE", "DECLINE", "REFERRAL_MEDICAL", "REFERRAL_FINANCIAL", "REFERRAL_MANUAL"
        }
        for tranche in tranches:
            if tranche["rating_category"] not in valid_rating_categories:
                errors.append(
                    f"Tranche '{tranche['description']}' has invalid rating_category: "
                    f"{tranche['rating_category']}"
                )

        # Check premium output type consistency
        if scale["scale_type"] == "PREMIUM" and not scale["premium_output_type"]:
            errors.append("PREMIUM scale must have premium_output_type set")

        cur.close()
        return ValidationResult(
            valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
        )
    finally:
        release(conn)


@router.post("/validate-new", summary="Validate a new scale configuration before creation")
def validate_new_scale(request: Request, body: ScaleIn, user: CurrentUser = CurrentUser):
    """Validate a scale configuration payload before creating it."""
    _require_admin(user)
    errors = []
    warnings = []

    # Validate tranche count
    if not body.tranches:
        warnings.append("Scale has no tranches defined")

    # Check for duplicate sort_order
    sort_orders = [t.sort_order for t in body.tranches]
    if len(sort_orders) != len(set(sort_orders)):
        warnings.append("Duplicate tranche sort_order values detected")

    # Check parameter names are valid
    for i, tranche in enumerate(body.tranches):
        param_names = [p.parameter_name for p in tranche.parameters]
        if len(param_names) != len(set(param_names)):
            warnings.append(f"Tranche {i} has duplicate parameter names")

        # Check detail age ranges
        for j, detail in enumerate(tranche.details):
            if detail.age_to < detail.age_from:
                errors.append(f"Tranche {i}, detail {j}: age_to must be >= age_from")

    # Check premium output type
    if body.scale_type == "PREMIUM" and not body.premium_output_type:
        errors.append("premium_output_type required when scale_type is PREMIUM")

    return ValidationResult(
        valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
    )


@router.get("/{scale_id}/coverage", summary="Check age coverage completeness")
def check_age_coverage(request: Request, scale_id: str, user: CurrentUser = CurrentUser):
    """Check if scale has complete age coverage across all tranches."""
    conn, release = _get_db(request)
    try:
        tenant_id = _get_tenant(user)
        cur = conn.cursor()
        if tenant_id:
            cur.execute(
                "SELECT * FROM uw_rate_scale WHERE id=%s AND tenant_id=%s",
                (scale_id, tenant_id),
            )
        else:
            # super_admin: can check any scale
            cur.execute(
                "SELECT * FROM uw_rate_scale WHERE id=%s",
                (scale_id,),
            )
        scale = _row(cur.fetchone())
        if not scale:
            raise HTTPException(status_code=404, detail="Scale not found")

        cur.execute(
            """
            SELECT td.age_from, td.age_to, td.value, td.sort_order, t.description as tranche_description
            FROM uw_tranche_detail td
            JOIN uw_scale_tranche t ON t.id = td.tranche_id
            WHERE t.scale_id = %s
            ORDER BY td.age_from
            """,
            (scale_id,),
        )
        raw_details = cur.fetchall()
        cur.close()

        # Debug: log the raw details structure
        import logging
        logger = logging.getLogger("uw_platform")
        logger.info(f"Coverage raw details type: {type(raw_details)}, first: {raw_details[0] if raw_details else 'empty'}")

        details = _rows(raw_details)
        logger.info(f"Coverage details after _rows: {details}")

        if not details:
            return {
                "complete": False,
                "gaps": [{"from": 0, "to": 100, "message": "No age details defined"}],
                "covered_ranges": [],
            }

        # Merge overlapping ranges
        details.sort(key=lambda d: d["age_from"])
        merged = []
        for d in details:
            if not merged or d["age_from"] > merged[-1]["to"] + 1:
                merged.append({"from": d["age_from"], "to": d["age_to"]})
            else:
                merged[-1]["to"] = max(merged[-1]["to"], d["age_to"])

        # Find gaps assuming 0-100 coverage expected
        gaps = []
        expected_start = 0
        for r in merged:
            if r["from"] > expected_start:
                gaps.append({"from": expected_start, "to": r["from"] - 1})
            expected_start = r["to"] + 1
        if expected_start <= 100:
            gaps.append({"from": expected_start, "to": 100})

        return {
            "complete": len(gaps) == 0,
            "gaps": gaps,
            "covered_ranges": merged,
        }
    except Exception as e:
        import logging
        logger = logging.getLogger("uw_platform")
        logger.error(f"Coverage error: {e}", exc_info=True)
        raise
    finally:
        release(conn)

# cache bust
