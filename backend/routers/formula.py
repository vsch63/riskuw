"""
routers/formula.py
──────────────────
System-level Business Formula Engine (V025):
  * uw_formula / uw_formula_step — formulas usable by ANY formula_type
    (PREMIUM, BENEFIT, FCL, SAR, MEDICAL, ...). product_code NULL = system-level
    (shared across products); non-NULL = product-specific override.
  * uw_reference_table / uw_reference_table_row — reusable BAND/EXACT
    lookups referenced by formula steps (FCL age/salary/member-count/
    employer scales, ...).

This is the generalization of the product-scoped Premium Formula Builder:
    the same engine now serves BENEFIT, FCL, SAR and (future) medical / RI
    formulas.
"""

import psycopg2.extras

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from deps import CurrentUser
from services.formula_expression import (
    FormulaExpressionError,
    parse_formula_expression,
)
from services.formula_context import get_context_field
from services.formula_registry import get_parameter_spec, metadata as formula_metadata, validate_formula_type
from backend.services.error_handler import (
    raise_unprocessable_error,
    raise_not_found_error,
    raise_formula_not_found,
    raise_formula_step_invalid,
    raise_formula_user_label_missing,
    raise_formula_ref_table_missing,
)

router = APIRouter(prefix="/formulas", tags=["Formula Engine"])


def _get_db(request=None):
    from database import get_conn, release_conn
    import psycopg2.extras
    conn = get_conn(request, use_request_conn=True)
    conn.cursor_factory = psycopg2.extras.RealDictCursor
    def _release(c):
        release_conn(c, request)
    return conn, _release


def _row(r) -> dict:
    return dict(r) if r else {}


def _active_numeric_user_labels(conn, tenant_id: str) -> dict[str, str]:
    """Return active numeric proposal-label keys for direct expressions.

    User labels are tenant configuration, so the parser must resolve them
    from the database rather than trusting a list supplied by the browser.
    Text labels are excluded because PremiumEngine converts USER_LABEL values
    to numbers before calculation.
    """
    cur = conn.cursor()
    try:
        cur.execute(
            """
            SELECT label_key
            FROM system_user_label
            WHERE tenant_id = %s::uuid
              AND is_active = true
              AND data_type <> 'TEXT'
              AND effective_date <= CURRENT_DATE
              AND (expiry_date IS NULL OR expiry_date >= CURRENT_DATE)
            """,
            (tenant_id,),
        )
        rows = cur.fetchall()
        return {
            str(row["label_key"] if hasattr(row, "keys") else row[0]):
            str(row["label_key"] if hasattr(row, "keys") else row[0])
            for row in rows
        }
    finally:
        cur.close()


def _log(conn, current, entity_type: str, entity_id: str, event_type: str,
         after: dict | None = None, before: dict | None = None,
         entity_ref: str | None = None) -> None:
    """Record a CONFIG change in the audit trail. Silent on failure."""
    try:
        from services.audit import log_event
        log_event(
            conn, event_category="CONFIG", event_type=event_type,
            actor_username=current.username, actor_role=current.role,
            tenant_id=str(current.tenant_id),
            entity_type=entity_type, entity_id=entity_id,
            entity_ref=entity_ref or entity_id,
            before_state=before, after_state=after,
        )
    except Exception:
        pass


class FormulaIn(BaseModel):
    formula_name:  str
    description:   str | None = None
    formula_type:  str = "FCL"           # PREMIUM / BENEFIT / FCL / SAR / MEDICAL / FINANCIAL / REINSURANCE / DECISION
    product_code:  str | None = None      # NULL = system-level (shared)
    is_active:     bool = True
    effective_date: str | None = None
    expiry_date:   str | None = None


class StepIn(BaseModel):
    seq_no:             int
    operator:           str                # +  -  *  /  %  >=  <=  >  <  !=  ==  |  IF  ELSE  ENDIF  GOTO
    factor:             float = 1.0
    parameter_type:     str                # USER_VALUE / CONTEXT_FIELD / AGE / ANNUAL_SALARY / SCHEME_MEMBER_COUNT / EMPLOYER_CODE / REFERENCE_TABLE
    user_value:         float | None = None
    user_label:         str | None = None  # INPUT field key for REFERENCE_TABLE / USER_LABEL
    context_key:        str | None = None  # canonical key for CONTEXT_FIELD
    scale_id:           str | None = None
    reference_table_id: str | None = None
    condition:          dict | None = None  # Phase B — typed condition tree on IF steps


class ExpressionIn(BaseModel):
    """Direct formula text used to generate the existing sentence steps."""

    expression: str = Field(min_length=1, max_length=500)
    formula_type: str | None = None
    scale_id: str | None = None  # selected RATE_SCALE used by the expression


class ReferenceTableIn(BaseModel):
    table_code: str
    table_name: str
    description: str | None = None
    key_field:  str | None = None   # applicant field this table is keyed on (age, annual_salary, ...)
    is_active:  bool = True


class ReferenceTableRowIn(BaseModel):
    match_type:   str = "BAND"             # BAND / EXACT
    band_min:     float | None = None
    band_max:     float | None = None
    match_value:  str | None = None
    output_value: float = 0
    is_active:    bool = True
    sort_order:   int = 0


def _rate_scale_output_type(cur, scale_id: str | None, tenant_id: str) -> str | None:
    """Resolve the unit of a selected rate scale for direct expressions."""
    if not scale_id:
        return None
    cur.execute(
        """
        SELECT scale_type, premium_output_type
        FROM uw_rate_scale
        WHERE id = %s::uuid AND tenant_id = %s::uuid AND is_active = true
        """,
        (scale_id, tenant_id),
    )
    row = cur.fetchone()
    if not row:
        raise FormulaExpressionError("Selected rate scale was not found or is inactive")
    scale_type = row["scale_type"] if hasattr(row, "keys") else row[0]
    output_type = row["premium_output_type"] if hasattr(row, "keys") else row[1]
    if scale_type == "PREMIUM" and not output_type:
        raise FormulaExpressionError("Selected premium scale has no output unit configured")
    return output_type


# ---------------------------------------------------------------------------
# Formulas
# ---------------------------------------------------------------------------

@router.post("/parse")
def parse_expression(request: Request, body: ExpressionIn, current: CurrentUser = CurrentUser):
    """Validate direct formula text without changing a saved formula.

    The response is the same structured sentence representation that is
    stored by ``/{formula_id}/expression``.  Keeping this endpoint separate
    lets the UI show a preview before replacing existing steps.
    """
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        output_type = _rate_scale_output_type(cur, body.scale_id, current.tenant_id)
        return parse_formula_expression(
            body.expression,
            body.formula_type,
            body.scale_id,
            _active_numeric_user_labels(conn, current.tenant_id),
            rate_scale_output_type=output_type,
        )
    except FormulaExpressionError as exc:
        raise_formula_step_invalid(0, str(exc))
    finally:
        cur.close()
        release(conn)

@router.get("")
def list_formulas(request: Request, formula_type: str | None = None,
                  product_code: str | None = None,
                  current: CurrentUser = CurrentUser):
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        sql = """
            SELECT id::text, formula_name, description, formula_type, product_code,
                   is_active, effective_date, expiry_date, version,
                   step_count
            FROM uw_formula
            WHERE tenant_id = %s::uuid
        """
        params: list = [current.tenant_id]
        if formula_type:
            sql += " AND formula_type = %s"
            params.append(formula_type)
        if product_code is not None:
            sql += " AND (product_code = %s OR product_code IS NULL)"
            params.append(product_code)
        sql += " ORDER BY formula_type, formula_name"
        cur.execute(sql, params)
        return [dict(r) for r in cur.fetchall()]
    finally:
        release(conn)


@router.post("", status_code=201)
def create_formula(request: Request, body: FormulaIn, current: CurrentUser = CurrentUser):
    conn, release = _get_db(request)
    try:
        try:
            validate_formula_type(body.formula_type)
        except ValueError as exc:
            raise_unprocessable_error("VALIDATION_INVALID_ENUM", str(exc))
        cur = conn.cursor()
        cur.execute(
            "SELECT COALESCE(MAX(version), 0) AS version FROM uw_formula "
            "WHERE formula_name = %s AND tenant_id = %s::uuid",
            (body.formula_name, current.tenant_id))
        r = cur.fetchone()
        version = int((r["version"] if hasattr(r, "keys") else r[0]) or 0) + 1
        cur.execute("""
            INSERT INTO uw_formula
                (tenant_id, formula_name, description, formula_type, product_code,
                 is_active, effective_date, expiry_date, version, created_by, updated_by)
            VALUES (%s::uuid, %s, %s, %s, %s, %s, COALESCE(%s::date, CURRENT_DATE), %s, %s, %s, %s)
            RETURNING id
        """, (
            current.tenant_id, body.formula_name, body.description, body.formula_type,
            body.product_code, body.is_active, body.effective_date, body.expiry_date,
            version, current.username, current.username,
        ))
        row = cur.fetchone()
        conn.commit()
        fid = dict(row)["id"] if hasattr(row, "keys") else row[0]
        _log(conn, current, "uw_formula", str(fid), "formula.create",
             after={"formula_name": body.formula_name, "formula_type": body.formula_type,
                    "product_code": body.product_code, "is_active": body.is_active})
        return {"ok": True, "id": fid}
    finally:
        release(conn)


@router.get("/reference-tables")
def list_reference_tables(request: Request, current: CurrentUser = CurrentUser):
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT id::text, table_code, table_name, description, key_field, is_active,
                   (SELECT COUNT(*) FROM uw_reference_table_row r WHERE r.reference_table_id = t.id) AS row_count
            FROM uw_reference_table t
            WHERE tenant_id = %s::uuid ORDER BY table_code
        """, (current.tenant_id,))
        return [dict(r) for r in cur.fetchall()]
    finally:
        release(conn)


# ---------------------------------------------------------------------------
# Reference tables
# ---------------------------------------------------------------------------

@router.post("/reference-tables", status_code=201)
def create_reference_table(request: Request, body: ReferenceTableIn, current: CurrentUser = CurrentUser):
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO uw_reference_table (tenant_id, table_code, table_name, description, key_field, is_active, created_by, updated_by)
            VALUES (%s::uuid, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (tenant_id, table_code) DO UPDATE SET
                table_name = EXCLUDED.table_name, description = EXCLUDED.description,
                key_field = EXCLUDED.key_field, is_active = EXCLUDED.is_active,
                updated_by = EXCLUDED.updated_by, updated_at = now()
            RETURNING id
        """, (
            current.tenant_id, body.table_code, body.table_name, body.description,
            body.key_field, body.is_active, current.username, current.username,
        ))
        row = cur.fetchone()
        conn.commit()
        tid = dict(row)["id"] if hasattr(row, "keys") else row[0]
        return {"ok": True, "id": tid}
    finally:
        release(conn)


@router.get("/reference-tables/{ref_table_id}")
def get_reference_table(request: Request, ref_table_id: str, current: CurrentUser = CurrentUser):
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT id::text, table_code, table_name, description, key_field, is_active
            FROM uw_reference_table WHERE id = %s::uuid AND tenant_id = %s::uuid
        """, (ref_table_id, current.tenant_id))
        header = _row(cur.fetchone())
        if not header:
            raise_not_found_error("FORMULA_REF_TABLE_MISSING", f"Reference table not found: {ref_table_id}")
        cur.execute("""
            SELECT id::text, match_type, band_min, band_max, match_value,
                   output_value, is_active, sort_order
            FROM uw_reference_table_row
            WHERE reference_table_id = %s::uuid ORDER BY sort_order, band_min NULLS LAST
        """, (ref_table_id,))
        header["rows"] = [dict(r) for r in cur.fetchall()]
        return header
    finally:
        release(conn)


@router.post("/reference-tables/{ref_table_id}/rows", status_code=201)
def add_reference_row(request: Request, ref_table_id: str, body: ReferenceTableRowIn, current: CurrentUser = CurrentUser):
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO uw_reference_table_row
                (reference_table_id, match_type, band_min, band_max, match_value,
                 output_value, is_active, sort_order)
            VALUES (%s::uuid, %s, %s, %s, %s, %s, %s, %s)
        """, (
            ref_table_id, body.match_type, body.band_min, body.band_max, body.match_value,
            body.output_value, body.is_active, body.sort_order,
        ))
        conn.commit()
        return {"ok": True}
    finally:
        release(conn)


@router.delete("/reference-tables/{ref_table_id}/rows/{row_id}")
def delete_reference_row(request: Request, ref_table_id: str, row_id: str, current: CurrentUser = CurrentUser):
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        cur.execute(
            "DELETE FROM uw_reference_table_row WHERE id = %s::uuid AND reference_table_id = %s::uuid",
            (row_id, ref_table_id))
        conn.commit()
        return {"ok": True}
    finally:
        release(conn)


@router.get("/user-labels")
def list_formula_user_labels(request: Request, product_code: str | None = None,
                             current: CurrentUser = CurrentUser):
    """User labels for the formula builder dropdown.

    User labels live at tenant level (system_user_label). The label set a
    product "knows" is derived from the labels its active formulas already
    reference. Every label carries `used_by_product` so the UI can prefer
    product-associated labels but fall back to the full list (a fresh
    product/formula may legitimately introduce a label no formula uses yet).
    """
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT label_key, label_name, data_type, default_value, prefix, suffix, description
            FROM system_user_label
            WHERE tenant_id = %s::uuid
              AND is_active = true
              AND effective_date <= CURRENT_DATE
              AND (expiry_date IS NULL OR expiry_date >= CURRENT_DATE)
            ORDER BY sort_order, label_key
        """, (current.tenant_id,))
        labels = [dict(r) for r in cur.fetchall()]
        used: set = set()
        if product_code:
            cur.execute("""
                SELECT DISTINCT s.user_label
                FROM uw_formula_step s
                JOIN uw_formula f ON f.id = s.formula_id
                WHERE f.product_code = %s
                  AND s.parameter_type = 'USER_LABEL'
                  AND s.user_label IS NOT NULL
            """, (product_code.upper(),))
            used = {r["user_label"] for r in cur.fetchall()}
        for l in labels:
            l["used_by_product"] = l["label_key"] in used
        return labels
    finally:
        release(conn)


@router.get("/context-fields")
def list_context_fields(current: CurrentUser = CurrentUser):
    """Return the server-owned typed context registry for formula editors."""
    return formula_metadata()["context_fields"]


def _validate_context_step(parameter_type: str, context_key: str | None) -> None:
    try:
        spec = get_parameter_spec(parameter_type)
    except ValueError as exc:
        raise_unprocessable_error("VALIDATION_INVALID_FORMAT", str(exc))
    if spec.code == "CONTEXT_FIELD":
        if not context_key:
            raise_unprocessable_error("VALIDATION_MISSING_FIELD", "CONTEXT_FIELD steps require context_key")
        try:
            get_context_field(context_key)
        except ValueError as exc:
            raise_formula_user_label_missing(str(exc))
    elif context_key is not None:
        raise_unprocessable_error("VALIDATION_CROSS_FIELD", "context_key is only valid for CONTEXT_FIELD steps")


@router.get("/metadata")
def get_formula_metadata(current: CurrentUser = CurrentUser):
    """Return the canonical formula type/parameter contract."""
    return formula_metadata()


@router.get("/{formula_id}")
def get_formula(request: Request, formula_id: str, current: CurrentUser = CurrentUser):
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT id::text, formula_name, description, formula_type, product_code,
                   is_active, effective_date, expiry_date
            FROM uw_formula WHERE id = %s::uuid AND tenant_id = %s::uuid
        """, (formula_id, current.tenant_id))
        header = _row(cur.fetchone())
        if not header:
            raise_formula_not_found(current.tenant_id, formula_id)
        cur.execute("""
            SELECT id::text, seq_no, description, operator, factor,
                   parameter_type, user_value, user_label, context_key, scale_id::text, reference_table_id::text,
                   condition
            FROM uw_formula_step
            WHERE formula_id = %s::uuid ORDER BY seq_no
        """, (formula_id,))
        header["steps"] = [dict(r) for r in cur.fetchall()]
        return header
    finally:
        release(conn)


@router.put("/{formula_id}")
def update_formula(request: Request, formula_id: str, body: FormulaIn, current: CurrentUser = CurrentUser):
    conn, release = _get_db(request)
    try:
        try:
            validate_formula_type(body.formula_type)
        except ValueError as exc:
            raise_unprocessable_error("VALIDATION_INVALID_ENUM", str(exc))
        cur = conn.cursor()
        cur.execute("""
            SELECT formula_name, formula_type, product_code, is_active
            FROM uw_formula WHERE id = %s::uuid AND tenant_id = %s::uuid
        """, (formula_id, current.tenant_id))
        before = _row(cur.fetchone())
        # Treat empty string or None as "clear" for date fields
        eff_date = body.effective_date if body.effective_date and body.effective_date.strip() else None
        exp_date = body.expiry_date if body.expiry_date and body.expiry_date.strip() else None
        cur.execute("""
            UPDATE uw_formula SET
                formula_name = %s, description = %s, formula_type = %s, product_code = %s,
                is_active = %s, effective_date = %s, expiry_date = %s,
                version = version + 1,
                updated_by = %s, updated_at = now()
            WHERE id = %s::uuid AND tenant_id = %s::uuid
        """, (
            body.formula_name, body.description, body.formula_type, body.product_code,
            body.is_active, eff_date, exp_date,
            current.username, formula_id, current.tenant_id,
        ))
        conn.commit()
        _log(conn, current, "uw_formula", formula_id, "formula.update",
             before=before,
             after={"formula_name": body.formula_name, "formula_type": body.formula_type,
                    "product_code": body.product_code, "is_active": body.is_active})
        return {"ok": True}
    finally:
        release(conn)


@router.delete("/{formula_id}")
def delete_formula(request: Request, formula_id: str, current: CurrentUser = CurrentUser):
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT formula_name, formula_type FROM uw_formula
            WHERE id = %s::uuid AND tenant_id = %s::uuid
        """, (formula_id, current.tenant_id))
        before = _row(cur.fetchone())
        cur.execute("DELETE FROM uw_formula WHERE id = %s::uuid AND tenant_id = %s::uuid",
                    (formula_id, current.tenant_id))
        conn.commit()
        _log(conn, current, "uw_formula", formula_id, "formula.delete",
             before=before)
        return {"ok": True}
    finally:
        release(conn)


@router.post("/{formula_id}/steps", status_code=201)
def add_step(request: Request, formula_id: str, body: StepIn, current: CurrentUser = CurrentUser):
    conn, release = _get_db(request)
    try:
        _validate_context_step(body.parameter_type, body.context_key)
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO uw_formula_step
                (formula_id, seq_no, description, operator, factor,
                 parameter_type, user_value, user_label, scale_id, reference_table_id,
                  context_key, condition)
             VALUES (%s::uuid, %s, %s, %s, %s, %s, %s, %s, %s::uuid, %s::uuid, %s, %s::jsonb)
            ON CONFLICT (formula_id, seq_no) DO UPDATE SET
                operator = EXCLUDED.operator, factor = EXCLUDED.factor,
                parameter_type = EXCLUDED.parameter_type, user_value = EXCLUDED.user_value,
                 user_label = EXCLUDED.user_label, scale_id = EXCLUDED.scale_id,
                 reference_table_id = EXCLUDED.reference_table_id,
                 context_key = EXCLUDED.context_key,
                 condition = EXCLUDED.condition
        """, (
            formula_id, body.seq_no, f"Step {body.seq_no}", body.operator, body.factor,
             body.parameter_type, body.user_value, body.user_label,
             body.scale_id, body.reference_table_id, body.context_key,
            psycopg2.extras.Json(body.condition) if body.condition else None,
        ))
        conn.commit()
        _log(conn, current, "uw_formula_step", f"{formula_id}:{body.seq_no}",
             "formula.step.upsert",
             after={"seq_no": body.seq_no, "operator": body.operator,
                     "parameter_type": body.parameter_type, "factor": body.factor,
                     "context_key": body.context_key,
                     "condition": body.condition})
        return {"ok": True}
    finally:
        release(conn)


@router.post("/{formula_id}/expression")
def apply_expression(request: Request, formula_id: str, body: ExpressionIn,
                     current: CurrentUser = CurrentUser):
    """Replace a formula's sentence steps from direct arithmetic text.

    Raw expression text is an authoring convenience only.  The persisted
    representation remains the existing typed ``uw_formula_step`` rows, so
    all existing evaluators and audit/versioning flows continue to apply.
    """
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT formula_name, formula_type, version
            FROM uw_formula
            WHERE id = %s::uuid AND tenant_id = %s::uuid
            """,
            (formula_id, current.tenant_id),
        )
        formula = _row(cur.fetchone())
        if not formula:
            raise_formula_not_found(current.tenant_id, formula_id)

        try:
            output_type = _rate_scale_output_type(cur, body.scale_id, current.tenant_id)
            parsed = parse_formula_expression(
                body.expression,
                formula["formula_type"],
                body.scale_id,
                _active_numeric_user_labels(conn, current.tenant_id),
                rate_scale_output_type=output_type,
            )
        except FormulaExpressionError as exc:
            raise_formula_step_invalid(0, str(exc))

        cur.execute(
            "DELETE FROM uw_formula_step WHERE formula_id = %s::uuid",
            (formula_id,),
        )
        for step in parsed["steps"]:
            cur.execute(
                """
                INSERT INTO uw_formula_step
                    (formula_id, seq_no, description, operator, factor,
                     parameter_type, user_value, user_label, scale_id,
                     reference_table_id, context_key, condition)
                 VALUES (%s::uuid, %s, %s, %s, %s, %s, %s, %s, %s::uuid,
                         %s::uuid, %s, %s::jsonb)
                RETURNING id
                """,
                (
                    formula_id, step["seq_no"], step["description"],
                     step["operator"], step["factor"], step["parameter_type"],
                     step["user_value"], step["user_label"], step.get("scale_id"),
                     step["reference_table_id"],
                     step.get("context_key"),
                    psycopg2.extras.Json(step["condition"])
                    if step["condition"] else None,
                ),
            )
            inserted = cur.fetchone()
            if inserted:
                step["id"] = str(
                    inserted["id"] if hasattr(inserted, "keys") else inserted[0]
                )
        cur.execute(
            """
            UPDATE uw_formula
            SET version = version + 1, updated_by = %s, updated_at = now()
            WHERE id = %s::uuid AND tenant_id = %s::uuid
            RETURNING version
            """,
            (current.username, formula_id, current.tenant_id),
        )
        version_row = cur.fetchone()
        new_version = (
            version_row["version"] if hasattr(version_row, "keys") else version_row[0]
        )
        conn.commit()
        _log(
            conn, current, "uw_formula", formula_id, "formula.expression.apply",
            after={
                "formula_name": formula["formula_name"],
                "formula_type": formula["formula_type"],
                "expression": parsed["expression"],
                "step_count": len(parsed["steps"]),
                "version": new_version,
            },
        )
        return {"ok": True, "version": new_version, **parsed}
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        raise
    finally:
        release(conn)


@router.delete("/{formula_id}/steps/{step_id}")
def delete_step(request: Request, formula_id: str, step_id: str, current: CurrentUser = CurrentUser):
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT seq_no, operator FROM uw_formula_step WHERE id = %s::uuid",
            (step_id,))
        before = _row(cur.fetchone())
        cur.execute(
            "DELETE FROM uw_formula_step WHERE id = %s::uuid AND formula_id = %s::uuid",
            (step_id, formula_id))
        conn.commit()
        _log(conn, current, "uw_formula_step", str(step_id), "formula.step.delete",
             before=before, entity_ref=str(formula_id))
        return {"ok": True}
    finally:
        release(conn)
