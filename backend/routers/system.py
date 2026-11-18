"""
backend/routers/system.py
──────────────────────────
GET  /system/config                      — list all system_config rows for tenant
POST /system/config                      — upsert a config key
GET  /system/smtp                        — smtp_config as dict
POST /system/smtp                        — save smtp_config key-value pairs
POST /system/smtp/test                   — send test email
POST /system/smtp/test-connection        — test SMTP connection only (no email)
GET  /system/states                      — state_codes list
GET  /system/error-codes                 — error_codes table
POST /system/error-codes                 — add error code
GET  /system/rates/products              — rated products list
GET  /system/rates                       — rates for a product
POST /system/rates/add                   — add single rate
DELETE /system/rates/product/{code}      — delete all rates for product
POST /system/rates/upload-csv            — bulk upload rates from CSV
GET  /system/letter-templates            — list letter templates
POST /system/letter-templates            — create letter template
PUT  /system/letter-templates/{id}       — update letter template
PATCH /system/letter-templates/{id}      — partial update (e.g. set active)
DELETE /system/letter-templates/{id}     — delete letter template
GET  /system/output-interface            — get output interface config
POST /system/output-interface            — save output interface config
GET  /system/output-interface/stats      — queue stats
GET  /system/output-interface/failed     — failed push records
POST /system/output-interface/test       — test webhook with sample payload
POST /system/output-interface/push       — push all pending to PAS
POST /system/output-interface/push/{id}  — retry single failed record
POST /system/output-interface/extract    — CSV/Excel file extract download
GET  /system/output-interface/preview    — preview unprocessed records

Tables: system_config · smtp_config · state_codes · error_codes
        premium_rates · letter_templates · policy_admin_queue
"""
from __future__ import annotations
import io
import json
import csv
import uuid
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import Optional, List
from deps import CurrentUser, require_role

# These tables/settings are global, not tenant-scoped. Tenant administrators
# must not read credentials, alter delivery targets or push another tenant's data.
_PLATFORM_ADMIN = [Depends(require_role("super_admin"))]

router = APIRouter(prefix="/system", tags=["system"])


def _get_db():
    from database import get_conn, release_conn
    return get_conn(), release_conn


def _row(r) -> dict:
    return dict(r) if hasattr(r, "keys") else {}


def _rows(rs) -> list:
    return [_row(r) for r in rs]


# ── system_config ──────────────────────────────────────────────────────────────

@router.get("/config")
def list_config(current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Administrator access required")
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        if current.tenant_id:
            cur.execute(
                "SELECT config_key, config_value, config_type, description "
                "FROM system_config WHERE tenant_id=%s::uuid ORDER BY config_key",
                (current.tenant_id,),
            )
        else:
            cur.execute(
                "SELECT config_key, config_value, config_type, description "
                "FROM system_config ORDER BY config_key"
            )
        rows = cur.fetchall()
        cur.close()
        return [_row(r) for r in rows]
    finally:
        release(conn)


class ConfigUpsert(BaseModel):
    config_key: str
    config_value: str
    config_type: Optional[str] = "string"
    description: Optional[str] = None


@router.post("/config")
def upsert_config(body: ConfigUpsert, current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Administrator access required")
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        if current.tenant_id:
            cur.execute(
                """
                INSERT INTO system_config
                    (id, tenant_id, config_key, config_value, config_type, description, updated_by)
                VALUES (gen_random_uuid(), %s::uuid, %s, %s, %s, %s, %s)
                ON CONFLICT (tenant_id, config_key) DO UPDATE
                    SET config_value=%s, updated_by=%s, updated_at=now()
                """,
                (current.tenant_id, body.config_key, body.config_value,
                 body.config_type, body.description, current.username,
                 body.config_value, current.username),
            )
        else:
            cur.execute(
                """
                INSERT INTO system_config (config_key, config_value, updated_by)
                VALUES (%s, %s, %s)
                ON CONFLICT (config_key) DO UPDATE
                    SET config_value=%s, updated_by=%s, updated_at=now()
                """,
                (body.config_key, body.config_value, current.username,
                 body.config_value, current.username),
            )
        conn.commit()
        cur.close()
        return {"status": "saved", "key": body.config_key}
    finally:
        release(conn)


# ── smtp_config ────────────────────────────────────────────────────────────────

@router.get("/smtp", dependencies=_PLATFORM_ADMIN)
def get_smtp(current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Administrator access required")
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        cur.execute("SELECT key, value FROM smtp_config")
        rows = cur.fetchall()
        cur.close()
        result = {}
        for r in rows:
            k, v = (r[0], r[1]) if isinstance(r, tuple) else (r["key"], r["value"])
            result[k] = "********" if "password" in k.lower() else v
        return result
    finally:
        release(conn)


class SmtpSave(BaseModel):
    smtp_host:      Optional[str] = None
    smtp_port:      Optional[str] = None
    smtp_user:      Optional[str] = None
    smtp_password:  Optional[str] = None
    smtp_from:      Optional[str] = None
    smtp_from_name: Optional[str] = None
    smtp_use_tls:   Optional[bool] = True


@router.post("/smtp", dependencies=_PLATFORM_ADMIN)
def save_smtp(body: SmtpSave, current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Administrator access required")
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        fields = {k: str(v) for k, v in body.model_dump(exclude_none=True).items()}
        for key, value in fields.items():
            if "password" in key.lower() and value == "********":
                continue  # round-tripped redaction is not a replacement secret
            cur.execute(
                "INSERT INTO smtp_config (key, value) VALUES (%s, %s) "
                "ON CONFLICT (key) DO UPDATE SET value=%s",
                (key, value, value),
            )
        conn.commit()
        cur.close()
        return {"status": "saved", "keys": list(fields.keys())}
    finally:
        release(conn)


class TestEmail(BaseModel):
    to_email: str


@router.post("/smtp/test", dependencies=_PLATFORM_ADMIN)
def test_smtp(body: TestEmail, current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Administrator access required")
    conn, release = _get_db()
    try:
        from services.notification import send_email
        ok, msg = send_email(
            conn, body.to_email,
            subject="RiskUW — SMTP Test",
            html_body="<p>Your RiskUW SMTP configuration is working correctly.</p>",
            event="SMTP_TEST",
        )
        if not ok:
            raise HTTPException(400, msg)
        return {"status": "sent", "message": msg}
    finally:
        release(conn)


@router.post("/smtp/test-connection", dependencies=_PLATFORM_ADMIN)
def test_smtp_connection(current: CurrentUser, body: Optional[SmtpSave] = None):
    """Test SMTP connection without sending email.

    When a body is sent (the SMTP form posts its current values), test THOSE
    credentials — not a stale snapshot from smtp_config. Previously the body
    was ignored, so "Test Connection" validated whatever was last saved: a user
    typing a fresh app password saw success/failure against the OLD config and
    was misled. Falls back to the DB config when called without a body.
    """
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        cur.execute("SELECT key, value FROM smtp_config")
        rows = cur.fetchall()
        cur.close()
        cfg = {(r[0] if isinstance(r, tuple) else r["key"]): (r[1] if isinstance(r, tuple) else r["value"]) for r in rows}
        release(conn)

        if body is not None:
            for k, v in body.model_dump(exclude_none=True).items():
                cfg[k] = "True" if v is True else "False" if v is False else str(v)

        import smtplib
        host = cfg.get("smtp_host", "")
        port = int(cfg.get("smtp_port", 587))
        use_tls = cfg.get("smtp_use_tls", "True").lower() not in ("false", "0")
        user = cfg.get("smtp_user", "")
        pwd  = cfg.get("smtp_password", "")

        if not host:
            raise HTTPException(400, "SMTP host not configured")

        if use_tls:
            srv = smtplib.SMTP(host, port, timeout=10)
            srv.starttls()
        else:
            srv = smtplib.SMTP_SSL(host, port, timeout=10)
        if user and pwd:
            srv.login(user, pwd)
        srv.quit()
        return {"status": "ok", "message": "SMTP connection successful"}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(400, f"SMTP connection failed: {e}")


# ── state_codes ────────────────────────────────────────────────────────────────

@router.get("/states")
def list_states(
    current: CurrentUser,
    country_code: Optional[str] = None,
    all: bool = False
):
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        where, params = [], []
        if not all:
            where.append("is_active=true")
        if country_code:
            where.append("country_code=%s")
            params.append(country_code.upper())
        sql = "SELECT id, country_code, state_code, state_name, is_active FROM state_codes"
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY country_code, state_name"
        cur.execute(sql, params)
        rows = cur.fetchall()
        cur.close()
        return [_row(r) for r in rows]
    finally:
        release(conn)


@router.post("/states", status_code=201)
def create_state(body: dict, current: CurrentUser):
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO state_codes (country_code, state_code, state_name, is_active)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (country_code, state_code)
            DO UPDATE SET state_name=EXCLUDED.state_name, is_active=EXCLUDED.is_active
            RETURNING id
        """, (
            body.get("country_code","IN").upper(),
            body.get("state_code","").upper(),
            body.get("state_name",""),
            body.get("is_active", True),
        ))
        conn.commit()
        row = cur.fetchone()
        cur.close()
        return {"id": _row(row).get("id") if row else None, "message": "Saved"}
    except Exception as e:
        conn.rollback()
        raise HTTPException(400, str(e))
    finally:
        release(conn)


@router.put("/states/{state_id}")
def update_state(state_id: int, body: dict, current: CurrentUser):
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        cur.execute(
            "UPDATE state_codes SET state_name=%s, is_active=%s WHERE id=%s",
            (body.get("state_name"), body.get("is_active", True), state_id)
        )
        conn.commit()
        cur.close()
        return {"message": "Updated"}
    finally:
        release(conn)


@router.delete("/states/{state_id}")
def delete_state(state_id: int, current: CurrentUser):
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM state_codes WHERE id=%s", (state_id,))
        conn.commit()
        cur.close()
        return {"message": "Deleted"}
    finally:
        release(conn)


@router.post("/states/load-preset")
def load_state_preset(body: dict, current: CurrentUser):
    country = body.get("country_code", "IN").upper()
    PRESETS = {
        "IN": [
            ("AN","Andaman and Nicobar Islands"),("AP","Andhra Pradesh"),
            ("AR","Arunachal Pradesh"),("AS","Assam"),("BR","Bihar"),
            ("CH","Chandigarh"),("CT","Chhattisgarh"),("DL","Delhi"),
            ("DN","Dadra and Nagar Haveli and Daman and Diu"),("GA","Goa"),
            ("GJ","Gujarat"),("HR","Haryana"),("HP","Himachal Pradesh"),
            ("JK","Jammu and Kashmir"),("JH","Jharkhand"),("KA","Karnataka"),
            ("KL","Kerala"),("LA","Ladakh"),("LD","Lakshadweep"),
            ("MP","Madhya Pradesh"),("MH","Maharashtra"),("MN","Manipur"),
            ("ML","Meghalaya"),("MZ","Mizoram"),("NL","Nagaland"),
            ("OR","Odisha"),("PY","Puducherry"),("PB","Punjab"),
            ("RJ","Rajasthan"),("SK","Sikkim"),("TN","Tamil Nadu"),
            ("TG","Telangana"),("TR","Tripura"),("UP","Uttar Pradesh"),
            ("UT","Uttarakhand"),("WB","West Bengal"),
        ],
        "US": [
            ("AL","Alabama"),("AK","Alaska"),("AZ","Arizona"),("AR","Arkansas"),
            ("CA","California"),("CO","Colorado"),("CT","Connecticut"),("DE","Delaware"),
            ("FL","Florida"),("GA","Georgia"),("HI","Hawaii"),("ID","Idaho"),
            ("IL","Illinois"),("IN","Indiana"),("IA","Iowa"),("KS","Kansas"),
            ("KY","Kentucky"),("LA","Louisiana"),("ME","Maine"),("MD","Maryland"),
            ("MA","Massachusetts"),("MI","Michigan"),("MN","Minnesota"),("MS","Mississippi"),
            ("MO","Missouri"),("MT","Montana"),("NE","Nebraska"),("NV","Nevada"),
            ("NH","New Hampshire"),("NJ","New Jersey"),("NM","New Mexico"),("NY","New York"),
            ("NC","North Carolina"),("ND","North Dakota"),("OH","Ohio"),("OK","Oklahoma"),
            ("OR","Oregon"),("PA","Pennsylvania"),("RI","Rhode Island"),("SC","South Carolina"),
            ("SD","South Dakota"),("TN","Tennessee"),("TX","Texas"),("UT","Utah"),
            ("VT","Vermont"),("VA","Virginia"),("WA","Washington"),("WV","West Virginia"),
            ("WI","Wisconsin"),("WY","Wyoming"),("DC","District of Columbia"),
            ("PR","Puerto Rico"),("GU","Guam"),("VI","U.S. Virgin Islands"),
        ],
        "GB": [
            ("ENG","England"),("SCT","Scotland"),("WLS","Wales"),("NIR","Northern Ireland"),
        ],
        "AE": [
            ("AZ","Abu Dhabi"),("AJ","Ajman"),("DU","Dubai"),("FU","Fujairah"),
            ("RA","Ras Al Khaimah"),("SH","Sharjah"),("UQ","Umm Al Quwain"),
        ],
        "SG": [
            ("01","Central Singapore"),("02","North East"),("03","North West"),
            ("04","South East"),("05","South West"),
        ],
        "AU": [
            ("NSW","New South Wales"),("VIC","Victoria"),("QLD","Queensland"),
            ("WA","Western Australia"),("SA","South Australia"),("TAS","Tasmania"),
            ("ACT","Australian Capital Territory"),("NT","Northern Territory"),
        ],
        "CA": [
            ("AB","Alberta"),("BC","British Columbia"),("MB","Manitoba"),
            ("NB","New Brunswick"),("NL","Newfoundland and Labrador"),("NS","Nova Scotia"),
            ("ON","Ontario"),("PE","Prince Edward Island"),("QC","Quebec"),
            ("SK","Saskatchewan"),("NT","Northwest Territories"),("NU","Nunavut"),
            ("YT","Yukon"),
        ],
        "ZA": [
            ("EC","Eastern Cape"),("FS","Free State"),("GP","Gauteng"),
            ("KZN","KwaZulu-Natal"),("LP","Limpopo"),("MP","Mpumalanga"),
            ("NW","North West"),("NC","Northern Cape"),("WC","Western Cape"),
        ],
    }
    states = PRESETS.get(country, [])
    if not states:
        raise HTTPException(400, f"No preset available for {country}")
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        inserted = 0
        for code, name in states:
            cur.execute("""
                INSERT INTO state_codes (country_code, state_code, state_name, is_active)
                VALUES (%s,%s,%s,true)
                ON CONFLICT (country_code, state_code) DO NOTHING
            """, (country, code, name))
            inserted += cur.rowcount
        conn.commit()
        cur.close()
        return {"message": f"Loaded {inserted} state codes for {country}"}
    finally:
        release(conn)


# ── error_codes ────────────────────────────────────────────────────────────────

@router.get("/error-codes")
def list_error_codes(current: CurrentUser):
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT id, error_number, error_code AS code,
                   category, severity, description AS message,
                   resolution_hint AS resolution, is_active, created_at
            FROM error_codes ORDER BY error_number, error_code
        """)
        rows = cur.fetchall()
        cur.close()
        return [_row(r) for r in rows]
    finally:
        release(conn)


class ErrorCodeCreate(BaseModel):
    code:       str
    category:   str
    severity:   str = "ERROR"
    message:    str
    resolution: Optional[str] = None


class ErrorCodeUpdate(BaseModel):
    category:   Optional[str] = None
    severity:   Optional[str] = None
    message:    Optional[str] = None
    resolution: Optional[str] = None
    is_active:  Optional[bool] = None


@router.post("/error-codes", status_code=201)
def create_error_code(body: ErrorCodeCreate, current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admins only")
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO error_codes (error_code, category, severity, description, resolution_hint, is_active)
            VALUES (%s, %s, %s, %s, %s, true)
            ON CONFLICT (error_code) DO UPDATE SET
                category=EXCLUDED.category, severity=EXCLUDED.severity,
                description=EXCLUDED.description, resolution_hint=EXCLUDED.resolution_hint
            """,
            (body.code.upper(), body.category, body.severity, body.message, body.resolution),
        )
        conn.commit()
        cur.close()
        return {"status": "saved", "code": body.code.upper()}
    finally:
        release(conn)


@router.put("/error-codes/{code}")
def update_error_code(code: str, body: ErrorCodeUpdate, current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admins only")
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        # Build dynamic update query
        updates = []
        params = []
        if body.category is not None:
            updates.append("category = %s")
            params.append(body.category)
        if body.severity is not None:
            updates.append("severity = %s")
            params.append(body.severity)
        if body.message is not None:
            updates.append("description = %s")
            params.append(body.message)
        if body.resolution is not None:
            updates.append("resolution_hint = %s")
            params.append(body.resolution)
        if body.is_active is not None:
            updates.append("is_active = %s")
            params.append(body.is_active)

        if not updates:
            raise HTTPException(400, "No fields to update")

        params.append(code.upper())
        cur.execute(
            f"UPDATE error_codes SET {', '.join(updates)} WHERE error_code = %s",
            params,
        )
        if cur.rowcount == 0:
            raise HTTPException(404, "Error code not found")
        conn.commit()
        cur.close()
        return {"status": "updated", "code": code.upper()}
    finally:
        release(conn)


# ── premium_rates ──────────────────────────────────────────────────────────────

@router.get("/rates/products")
def list_rated_products(current: CurrentUser):
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT product_code, COUNT(*) as rate_count "
            "FROM premium_rates GROUP BY product_code ORDER BY product_code"
        )
        rows = cur.fetchall()
        cur.close()
        return [_row(r) if hasattr(r, "keys") else {"product_code": r[0], "rate_count": r[1]} for r in rows]
    except Exception:
        return []
    finally:
        release(conn)


@router.get("/rates")
def get_rates(product_code: str = Query(...), current: CurrentUser = None):
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT * FROM premium_rates WHERE product_code=%s ORDER BY gender, tobacco_status, age_min",
            (product_code.upper(),)
        )
        rows = cur.fetchall()
        cur.close()
        return [_row(r) for r in rows]
    except Exception:
        return []
    finally:
        release(conn)


class RateAdd(BaseModel):
    product_code:   str
    gender:         str
    tobacco_status: str = "NON_TOBACCO"
    age_min:        int
    age_max:        int
    term_years:     Optional[int] = None
    risk_class:     str = "STANDARD"
    table_rating:   int = 0
    rate_per_thou:  float
    flat_extra_rate:float = 0.0
    rate_label:     Optional[str] = None
    effective_date: Optional[str] = None
    expiry_date:    Optional[str] = None


@router.post("/rates/add", status_code=201)
def add_rate(body: RateAdd, current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admins only")
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO premium_rates
                (product_code, gender, tobacco_status, age_min, age_max, term_years,
                 risk_class, table_rating, rate_per_thou, flat_extra_rate,
                 rate_label, effective_date, expiry_date, created_at)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::date,%s::date,now())
            RETURNING id
            """,
            (body.product_code.upper(), body.gender, body.tobacco_status,
             body.age_min, body.age_max, body.term_years,
             body.risk_class, body.table_rating, body.rate_per_thou, body.flat_extra_rate,
             body.rate_label, body.effective_date or None, body.expiry_date or None),
        )
        row = cur.fetchone()
        conn.commit()
        cur.close()
        return {"status": "added", "id": row[0] if row else None}
    finally:
        release(conn)


@router.delete("/rates/product/{code}")
def delete_product_rates(code: str, current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admins only")
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM premium_rates WHERE product_code=%s", (code.upper(),))
        rows_deleted = cur.rowcount
        conn.commit()
        cur.close()
        return {"status": "deleted", "rows_deleted": rows_deleted, "product_code": code.upper()}
    finally:
        release(conn)


@router.post("/rates/upload-csv")
async def upload_rates_csv(
    file: UploadFile = File(...),
    product_code: str = Query(...),
    replace_existing: bool = Query(True),
    effective_date: Optional[str] = Query(None),
    expiry_date: Optional[str] = Query(None),
    current: CurrentUser = None,
):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admins only")
    content = await file.read()
    text    = content.decode("utf-8")
    reader  = csv.DictReader(io.StringIO(text))
    code    = product_code.upper()
    inserted = 0
    errors: list = []

    conn, release = _get_db()
    try:
        cur = conn.cursor()
        if replace_existing:
            cur.execute("DELETE FROM premium_rates WHERE product_code=%s", (code,))

        for i, row in enumerate(reader):
            try:
                cur.execute(
                    """
                    INSERT INTO premium_rates
                        (product_code, gender, tobacco_status, age_min, age_max, term_years,
                         risk_class, table_rating, rate_per_thou, flat_extra_rate,
                         rate_label, effective_date, expiry_date, created_at)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::date,%s::date,now())
                    """,
                    (
                        code,
                        row.get("gender", "MALE"),
                        row.get("tobacco_status", "NON_TOBACCO"),
                        int(row.get("age_min", 0)),
                        int(row.get("age_max", 99)),
                        int(row["term_years"]) if row.get("term_years") else None,
                        row.get("risk_class", "STANDARD"),
                        int(row.get("table_rating", 0)),
                        float(row.get("rate_per_thou", 0)),
                        float(row.get("flat_extra_rate", 0)),
                        row.get("rate_label") or None,
                        row.get("effective_date") or effective_date or None,
                        row.get("expiry_date") or expiry_date or None,
                    ),
                )
                inserted += 1
            except Exception as e:
                errors.append(f"Row {i+2}: {e}")

        conn.commit()
        cur.close()
        return {"status": "ok", "product_code": code, "inserted": inserted, "errors": errors}
    finally:
        release(conn)


# ── letter_templates ───────────────────────────────────────────────────────────

def _ensure_letter_templates_table(conn):
    try:
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS letter_templates (
                id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                template_name   VARCHAR NOT NULL,
                outcome         VARCHAR NOT NULL,
                is_active       BOOLEAN DEFAULT false,
                version         INTEGER DEFAULT 1,
                header_company_name VARCHAR,
                header_tagline  VARCHAR,
                contact_email   VARCHAR,
                contact_phone   VARCHAR,
                body_text       TEXT,
                next_steps      JSONB,
                footer_text     TEXT,
                created_at      TIMESTAMP DEFAULT now(),
                updated_at      TIMESTAMP DEFAULT now()
            )
        """)
        conn.commit()
        cur.close()
    except Exception:
        conn.rollback()


@router.get("/letter-templates")
def list_letter_templates(current: CurrentUser):
    conn, release = _get_db()
    try:
        _ensure_letter_templates_table(conn)
        cur = conn.cursor()
        cur.execute("""
            SELECT id::text, template_name, outcome, is_active, version,
                   header_company_name, header_tagline, contact_email, contact_phone,
                   body_text, next_steps, footer_text,
                   created_at, updated_at
            FROM letter_templates ORDER BY outcome, version DESC
        """)
        rows = cur.fetchall()
        cur.close()
        cols = ["id","template_name","outcome","is_active","version",
                "header_company_name","header_tagline","contact_email","contact_phone",
                "body_text","next_steps","footer_text","created_at","updated_at"]
        result = []
        for r in rows:
            d = dict(zip(cols, r)) if not hasattr(r, "keys") else dict(r)
            d["is_active"] = bool(d.get("is_active", False))
            if d.get("next_steps") and isinstance(d["next_steps"], str):
                try: d["next_steps"] = json.loads(d["next_steps"])
                except: d["next_steps"] = []
            for k in ("created_at","updated_at"):
                if d.get(k): d[k] = str(d[k])[:10]
            result.append(d)
        return result
    finally:
        release(conn)


class LetterTemplateCreate(BaseModel):
    template_name:       str
    outcome:             str
    is_active:           bool = True
    header_company_name: Optional[str] = None
    header_tagline:      Optional[str] = None
    contact_email:       Optional[str] = None
    contact_phone:       Optional[str] = None
    body_text:           Optional[str] = None
    next_steps:          Optional[list] = None
    footer_text:         Optional[str] = None


class LetterTemplateUpdate(BaseModel):
    template_name:       Optional[str] = None
    outcome:             Optional[str] = None
    is_active:           Optional[bool] = None
    header_company_name: Optional[str] = None
    header_tagline:      Optional[str] = None
    contact_email:       Optional[str] = None
    contact_phone:       Optional[str] = None
    body_text:           Optional[str] = None
    next_steps:          Optional[list] = None
    footer_text:         Optional[str] = None


@router.post("/letter-templates", status_code=201)
def create_letter_template(body: LetterTemplateCreate, current: CurrentUser):
    conn, release = _get_db()
    try:
        _ensure_letter_templates_table(conn)
        cur = conn.cursor()
        if body.is_active:
            cur.execute(
                "UPDATE letter_templates SET is_active=false WHERE outcome=%s",
                (body.outcome,)
            )
        cur.execute(
            """
            INSERT INTO letter_templates
                (id, template_name, outcome, is_active, version,
                 header_company_name, header_tagline, contact_email, contact_phone,
                 body_text, next_steps, footer_text)
            VALUES (gen_random_uuid(),%s,%s,%s,1,%s,%s,%s,%s,%s,%s::jsonb,%s)
            RETURNING id::text, template_name, outcome
            """,
            (body.template_name, body.outcome, body.is_active,
             body.header_company_name, body.header_tagline,
             body.contact_email, body.contact_phone,
             body.body_text, json.dumps(body.next_steps or []), body.footer_text),
        )
        row = cur.fetchone()
        conn.commit()
        cur.close()
        return _row(row) if hasattr(row, "keys") else {"id": row[0], "template_name": row[1], "outcome": row[2]}
    finally:
        release(conn)


@router.put("/letter-templates/{tid}")
def update_letter_template(tid: str, body: LetterTemplateUpdate, current: CurrentUser):
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        if body.is_active:
            outcome = body.outcome
            if not outcome:
                cur.execute("SELECT outcome FROM letter_templates WHERE id=%s::uuid", (tid,))
                row = cur.fetchone()
                outcome = (row[0] if isinstance(row, tuple) else row["outcome"]) if row else None
            if outcome:
                cur.execute("UPDATE letter_templates SET is_active=false WHERE outcome=%s AND id!=%s::uuid", (outcome, tid))
        updates = {k: v for k, v in body.model_dump().items() if v is not None}
        if "next_steps" in updates:
            updates["next_steps"] = json.dumps(updates["next_steps"])
        if not updates:
            raise HTTPException(400, "No fields to update")
        sets = ", ".join(f"{k}=%s" for k in updates)
        cur.execute(
            f"UPDATE letter_templates SET {sets}, version=version+1, updated_at=now() WHERE id=%s::uuid",
            (*updates.values(), tid)
        )
        conn.commit()
        cur.close()
        return {"status": "updated", "id": tid}
    finally:
        release(conn)


@router.patch("/letter-templates/{tid}")
def patch_letter_template(tid: str, body: LetterTemplateUpdate, current: CurrentUser):
    return update_letter_template(tid, body, current)


@router.delete("/letter-templates/{tid}")
def delete_letter_template(tid: str, current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admins only")
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM letter_templates WHERE id=%s::uuid", (tid,))
        conn.commit()
        cur.close()
        return {"status": "deleted"}
    finally:
        release(conn)


# ── output_interface ───────────────────────────────────────────────────────────

OIC_KEY = "output_interface_config"


def _load_oic(conn) -> dict:
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT config_value FROM system_config WHERE config_key=%s LIMIT 1",
            (OIC_KEY,)
        )
        row = cur.fetchone()
        cur.close()
        if row:
            val = row[0] if isinstance(row, tuple) else row["config_value"]
            return json.loads(val) if val else {}
    except Exception:
        pass
    return {}


def _save_oic(conn, data: dict, username: str):
    cur = conn.cursor()
    val = json.dumps(data)
    cur.execute(
        """
        INSERT INTO system_config (config_key, config_value, updated_by)
        VALUES (%s, %s, %s)
        ON CONFLICT (config_key) DO UPDATE SET config_value=%s, updated_by=%s, updated_at=now()
        """,
        (OIC_KEY, val, username, val, username)
    )
    conn.commit()
    cur.close()


@router.get("/output-interface", dependencies=_PLATFORM_ADMIN)
def get_output_interface(current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Administrator access required")
    conn, release = _get_db()
    try:
        cfg = _load_oic(conn)
        # Parse JSON sub-fields
        if isinstance(cfg.get("columns"), str):
            try: cfg["columns"] = json.loads(cfg["columns"])
            except: cfg["columns"] = []
        if isinstance(cfg.get("webhook_field_map"), str):
            try: cfg["webhook_field_map"] = json.loads(cfg["webhook_field_map"])
            except: cfg["webhook_field_map"] = {}
        return cfg
    finally:
        release(conn)


@router.post("/output-interface", dependencies=_PLATFORM_ADMIN)
def save_output_interface(body: dict, current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Administrator access required")
    conn, release = _get_db()
    try:
        _save_oic(conn, body, current.username)
        return {"status": "saved"}
    finally:
        release(conn)


@router.get("/output-interface/stats", dependencies=_PLATFORM_ADMIN)
def output_interface_stats(current: CurrentUser):
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT
                COUNT(*)                                            AS total,
                COUNT(*) FILTER(WHERE push_status='PUSHED')       AS pushed,
                COUNT(*) FILTER(WHERE push_status='PENDING')      AS pending,
                COUNT(*) FILTER(WHERE push_status='PUSH_FAILED')  AS failed,
                COUNT(*) FILTER(WHERE status='UNPROCESSED')       AS unprocessed
            FROM policy_admin_queue
        """)
        row = cur.fetchone()
        cur.close()
        if not row:
            return {"total":0,"pushed":0,"pending":0,"failed":0,"unprocessed":0}
        if hasattr(row, "keys"):
            return dict(row)
        return {"total":row[0],"pushed":row[1],"pending":row[2],"failed":row[3],"unprocessed":row[4]}
    except Exception:
        return {"total":0,"pushed":0,"pending":0,"failed":0,"unprocessed":0}
    finally:
        release(conn)


@router.get("/output-interface/failed", dependencies=_PLATFORM_ADMIN)
def output_interface_failed(current: CurrentUser):
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT id, applicant_ref, applicant_name, outcome,
                   push_attempts, push_last_error, push_last_at, created_at
            FROM policy_admin_queue
            WHERE push_status='PUSH_FAILED'
            ORDER BY push_last_at DESC NULLS LAST LIMIT 30
        """)
        rows = cur.fetchall()
        cur.close()
        cols = ["id","applicant_ref","applicant_name","outcome","push_attempts","push_last_error","push_last_at","created_at"]
        result = []
        for r in rows:
            d = dict(zip(cols, r)) if not hasattr(r, "keys") else dict(r)
            for k in ("push_last_at","created_at"):
                if d.get(k): d[k] = str(d[k])[:16]
            result.append(d)
        return result
    except Exception:
        return []
    finally:
        release(conn)


@router.get("/output-interface/preview", dependencies=_PLATFORM_ADMIN)
def output_interface_preview(current: CurrentUser):
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT applicant_ref, applicant_name, product_code,
                   outcome, decision_date, push_status, source, created_at
            FROM policy_admin_queue
            WHERE status='UNPROCESSED'
            ORDER BY created_at DESC LIMIT 50
        """)
        rows = cur.fetchall()
        cur.close()
        cols = ["applicant_ref","applicant_name","product_code","outcome","decision_date","push_status","source","created_at"]
        result = []
        for r in rows:
            d = dict(zip(cols, r)) if not hasattr(r, "keys") else dict(r)
            for k in ("decision_date","created_at"):
                if d.get(k): d[k] = str(d[k])[:16]
            result.append(d)
        return result
    except Exception:
        return []
    finally:
        release(conn)


@router.post("/output-interface/test", dependencies=_PLATFORM_ADMIN)
def test_output_interface(body: dict, current: CurrentUser):
    conn, release = _get_db()
    try:
        cfg = _load_oic(conn)
        release(conn)
        url = cfg.get("webhook_url", "").strip()
        if not url:
            raise HTTPException(400, "No webhook URL configured")
        import requests as _req
        method    = cfg.get("webhook_method", "POST").upper()
        auth_type = cfg.get("webhook_auth_type", "NONE")
        auth_val  = cfg.get("webhook_auth_value", "")
        timeout   = int(cfg.get("webhook_timeout", 15))
        key_hdr   = cfg.get("webhook_api_key_header", "X-API-Key")
        envelope  = cfg.get("webhook_envelope_key", "").strip()
        custom_h  = {}
        try: custom_h = json.loads(cfg.get("webhook_custom_headers", "{}") or "{}")
        except: pass
        headers = {"Content-Type": "application/json", **custom_h}
        if auth_type == "BEARER":
            headers["Authorization"] = f"Bearer {auth_val}"
        elif auth_type == "API_KEY":
            headers[key_hdr] = auth_val
        elif auth_type == "BASIC":
            import base64
            headers["Authorization"] = "Basic " + base64.b64encode(auth_val.encode()).decode()
        payload = body if not envelope else {envelope: body}
        fn = _req.post if method == "POST" else _req.put
        resp = fn(url, json=payload, headers=headers, timeout=timeout)
        if resp.status_code < 400:
            return {"status": "ok", "http_status": resp.status_code}
        raise HTTPException(400, f"Webhook returned {resp.status_code}: {resp.text[:200]}")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(400, f"Test failed: {e}")


@router.post("/output-interface/push", dependencies=_PLATFORM_ADMIN)
def push_to_pas(current: CurrentUser):
    conn, release = _get_db()
    try:
        cfg = _load_oic(conn)
        url = cfg.get("webhook_url", "").strip()
        if not url:
            raise HTTPException(400, "No webhook URL configured")

        import requests as _req
        method    = cfg.get("webhook_method", "POST").upper()
        auth_type = cfg.get("webhook_auth_type", "NONE")
        auth_val  = cfg.get("webhook_auth_value", "")
        timeout   = int(cfg.get("webhook_timeout", 15))
        key_hdr   = cfg.get("webhook_api_key_header", "X-API-Key")
        envelope  = cfg.get("webhook_envelope_key", "").strip()
        max_retry = int(cfg.get("webhook_max_retries", 3))
        try: field_map = json.loads(cfg.get("webhook_field_map", "{}") or "{}")
        except: field_map = {}
        custom_h = {}
        try: custom_h = json.loads(cfg.get("webhook_custom_headers", "{}") or "{}")
        except: pass
        headers = {"Content-Type": "application/json", **custom_h}
        if auth_type == "BEARER":  headers["Authorization"] = f"Bearer {auth_val}"
        elif auth_type == "API_KEY": headers[key_hdr] = auth_val
        elif auth_type == "BASIC":
            import base64
            headers["Authorization"] = "Basic " + base64.b64encode(auth_val.encode()).decode()

        cur = conn.cursor()
        cur.execute("""
            SELECT id, applicant_ref, applicant_name, applicant_email,
                   case_id, job_id, product_code, face_amount, age, gender, state,
                   outcome, risk_class, net_debit_points, approved_premium,
                   effective_date, expire_date, decision_date, reason, source
            FROM policy_admin_queue
            WHERE push_status IN ('PENDING','PUSH_FAILED') AND push_attempts < %s
            ORDER BY created_at LIMIT 200
        """, (max_retry,))
        records = cur.fetchall()
        cols = ["id","applicant_ref","applicant_name","applicant_email","case_id","job_id",
                "product_code","face_amount","age","gender","state","outcome","risk_class",
                "net_debit_points","approved_premium","effective_date","expire_date",
                "decision_date","reason","source"]

        pushed = 0; failed = 0
        for row in records:
            rec = dict(zip(cols, row)) if not hasattr(row, "keys") else dict(row)
            rid = rec.pop("id")

            # ── Enrich with multi-benefit data if proposal exists ─────────────
            try:
                cur2 = conn.cursor()
                cur2.execute("""
                    SELECT p.proposal_ref, p.overall_status, p.total_annual_premium,
                           pb.benefit_type, pb.product_code, pb.face_amount,
                           pb.outcome, pb.risk_class, pb.net_debit_points,
                           pb.annual_premium, pb.exclusions, pb.linked_decline
                    FROM proposal p
                    JOIN proposal_benefit pb ON pb.proposal_id = p.id
                    WHERE p.applicant_ref = %s
                    ORDER BY p.created_at DESC, pb.benefit_type
                    LIMIT 20
                """, (rec.get("applicant_ref",""),))
                benefit_rows = cur2.fetchall()
                cur2.close()
                if benefit_rows:
                    bcols = ["proposal_ref","overall_status","total_annual_premium",
                             "benefit_type","product_code","face_amount","outcome",
                             "risk_class","net_debit_points","annual_premium",
                             "exclusions","linked_decline"]
                    benefits = []
                    proposal_ref    = None
                    overall_status  = None
                    total_premium   = None
                    for br in benefit_rows:
                        bd = dict(zip(bcols, br)) if not hasattr(br,"keys") else dict(br)
                        proposal_ref   = bd.get("proposal_ref")
                        overall_status = bd.get("overall_status")
                        total_premium  = bd.get("total_annual_premium")
                        benefits.append({
                            "benefit_type":     bd.get("benefit_type"),
                            "product_code":     bd.get("product_code"),
                            "face_amount":      float(bd["face_amount"]) if bd.get("face_amount") else None,
                            "outcome":          bd.get("outcome"),
                            "risk_class":       bd.get("risk_class"),
                            "net_debit_points": bd.get("net_debit_points"),
                            "annual_premium":   float(bd["annual_premium"]) if bd.get("annual_premium") else None,
                            "exclusions":       bd.get("exclusions"),
                            "linked_decline":   bd.get("linked_decline", False),
                        })
                    rec["proposal_ref"]        = proposal_ref
                    rec["overall_status"]      = overall_status
                    rec["total_annual_premium"] = float(total_premium) if total_premium else None
                    rec["benefits"]            = benefits
                    rec["is_multi_benefit"]    = True
                else:
                    rec["benefits"]         = [{
                        "benefit_type":     "BASE",
                        "product_code":     rec.get("product_code"),
                        "face_amount":      float(rec["face_amount"]) if rec.get("face_amount") else None,
                        "outcome":          rec.get("outcome"),
                        "risk_class":       rec.get("risk_class"),
                        "net_debit_points": rec.get("net_debit_points"),
                        "annual_premium":   float(rec["approved_premium"]) if rec.get("approved_premium") else None,
                        "exclusions":       None,
                        "linked_decline":   False,
                    }]
                    rec["is_multi_benefit"] = False
            except Exception as be:
                import logging
                logging.getLogger("uw_platform").warning(f"Benefit enrichment failed: {be}")
                rec["benefits"] = []
                rec["is_multi_benefit"] = False

            # Apply field mapping
            mapped = {field_map.get(k, k): v for k, v in rec.items()}
            payload = {envelope: mapped} if envelope else mapped
            fn = _req.post if method == "POST" else _req.put
            try:
                resp = fn(url, json=payload, headers=headers, timeout=timeout)
                ok = resp.status_code < 400
            except Exception as e:
                ok = False; err = str(e)
            if ok:
                cur.execute("""
                    UPDATE policy_admin_queue SET push_status='PUSHED', status='PROCESSED',
                        push_attempts=push_attempts+1, push_last_at=now(), push_last_error=NULL,
                        processed_at=now()
                    WHERE id=%s
                """, (rid,)); pushed += 1
            else:
                err = resp.text[:500] if ok is False and 'resp' in dir() else err
                cur.execute("""
                    UPDATE policy_admin_queue SET push_status='PUSH_FAILED',
                        push_attempts=push_attempts+1, push_last_at=now(), push_last_error=%s
                    WHERE id=%s
                """, (err[:500], rid)); failed += 1
        conn.commit(); cur.close()
        return {"pushed": pushed, "failed": failed}
    finally:
        release(conn)


@router.post("/output-interface/push/{record_id}", dependencies=_PLATFORM_ADMIN)
def repush_single(record_id: int, current: CurrentUser):
    conn, release = _get_db()
    try:
        cfg = _load_oic(conn)
        url = cfg.get("webhook_url", "").strip()
        if not url:
            raise HTTPException(400, "No webhook URL configured")
        import requests as _req
        method   = cfg.get("webhook_method", "POST").upper()
        auth_type= cfg.get("webhook_auth_type", "NONE")
        auth_val = cfg.get("webhook_auth_value", "")
        timeout  = int(cfg.get("webhook_timeout", 15))
        key_hdr  = cfg.get("webhook_api_key_header", "X-API-Key")
        envelope = cfg.get("webhook_envelope_key", "").strip()
        try: field_map = json.loads(cfg.get("webhook_field_map", "{}") or "{}")
        except: field_map = {}
        custom_h = {}
        try: custom_h = json.loads(cfg.get("webhook_custom_headers", "{}") or "{}")
        except: pass
        headers = {"Content-Type": "application/json", **custom_h}
        if auth_type == "BEARER":  headers["Authorization"] = f"Bearer {auth_val}"
        elif auth_type == "API_KEY": headers[key_hdr] = auth_val
        elif auth_type == "BASIC":
            import base64
            headers["Authorization"] = "Basic " + base64.b64encode(auth_val.encode()).decode()

        cur = conn.cursor()
        cur.execute("""
            SELECT applicant_ref, applicant_name, applicant_email, case_id, job_id,
                   product_code, face_amount, age, gender, state, outcome, risk_class,
                   net_debit_points, approved_premium, effective_date, expire_date,
                   decision_date, reason, source
            FROM policy_admin_queue WHERE id=%s
        """, (record_id,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(404, "Record not found")
        cols = ["applicant_ref","applicant_name","applicant_email","case_id","job_id",
                "product_code","face_amount","age","gender","state","outcome","risk_class",
                "net_debit_points","approved_premium","effective_date","expire_date",
                "decision_date","reason","source"]
        rec = dict(zip(cols, row)) if not hasattr(row, "keys") else dict(row)
        mapped  = {field_map.get(k, k): v for k, v in rec.items()}
        payload = {envelope: mapped} if envelope else mapped
        fn = _req.post if method == "POST" else _req.put
        try:
            resp = fn(url, json=payload, headers=headers, timeout=timeout)
            ok = resp.status_code < 400
            err = None if ok else resp.text[:500]
        except Exception as e:
            ok = False; err = str(e)
        if ok:
            cur.execute("""
                UPDATE policy_admin_queue SET push_status='PUSHED', status='PROCESSED',
                    push_attempts=push_attempts+1, push_last_at=now(), push_last_error=NULL, processed_at=now()
                WHERE id=%s
            """, (record_id,))
        else:
            cur.execute("""
                UPDATE policy_admin_queue SET push_status='PUSH_FAILED',
                    push_attempts=push_attempts+1, push_last_at=now(), push_last_error=%s
                WHERE id=%s
            """, (err, record_id))
        conn.commit(); cur.close()
        if ok:
            return {"status": "pushed", "http_status": resp.status_code}
        raise HTTPException(400, f"Push failed: {err}")
    finally:
        release(conn)


@router.post("/output-interface/extract")
def extract_to_file(body: dict, current: CurrentUser):
    """Generate CSV or Excel extract of unprocessed records."""
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Administrator access required")
    conn, release = _get_db()
    try:
        cfg         = _load_oic(conn)
        file_format = body.get("file_format", cfg.get("file_format", "csv"))
        delim       = body.get("delimiter",   cfg.get("delimiter",   ","))
        fn_prefix   = body.get("filename_prefix", cfg.get("filename_prefix", "policy_admin"))
        try: cols_sel = json.loads(cfg.get("columns", "[]") or "[]")
        except: cols_sel = []
        allowed_columns = {
            "applicant_ref", "applicant_name", "product_code", "outcome",
            "risk_class", "face_amount", "approved_premium", "decision_date", "source",
        }
        # Configuration is data, not SQL. Only known export columns may be selected.
        cols_sel = [c for c in cols_sel if isinstance(c, str) and c in allowed_columns]
        if not cols_sel:
            cols_sel = ["applicant_ref","applicant_name","product_code","outcome",
                        "risk_class","face_amount","approved_premium","decision_date","source"]
        try: field_map = json.loads(cfg.get("webhook_field_map", "{}") or "{}")
        except: field_map = {}

        cur = conn.cursor()
        cur.execute(f"""
            SELECT {', '.join(cols_sel)}
            FROM policy_admin_queue
            WHERE status='UNPROCESSED' AND tenant_id=%s
            ORDER BY created_at DESC LIMIT 10000
        """, (current.tenant_id,))
        rows = cur.fetchall()

        cur.close()
        # Download generation is not an acknowledgement from the policy system.
        # Keep records pending until an explicit downstream delivery succeeds.
        if file_format not in {"csv", "excel"}:
            raise HTTPException(400, "Unsupported export format")
        if not isinstance(delim, str) or len(delim) != 1 or delim in "\r\n":
            raise HTTPException(400, "CSV delimiter must be one non-newline character")
        import re
        fn_prefix = re.sub(r"[^A-Za-z0-9_-]", "_", str(fn_prefix))[:80] or "policy_admin"
        if not isinstance(field_map, dict):
            field_map = {}

        def cell(value):
            if value is None:
                return ""
            # Prevent spreadsheet formula execution from applicant-controlled text.
            if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r", "\n")):
                return "'" + value
            return str(value)

        values = [[cell(row.get(c)) for c in cols_sel] if hasattr(row, "keys")
                  else [cell(v) for v in row] for row in rows]
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        headers_out = [cell(field_map.get(c, c)) for c in cols_sel]

        if file_format == "excel":
            try:
                import openpyxl
                wb = openpyxl.Workbook()
                ws = wb.active
                ws.append(headers_out)
                for row in values:
                    ws.append(row)
                buf = io.BytesIO()
                wb.save(buf)
                buf.seek(0)
                filename = f"{fn_prefix}_{ts}.xlsx"
                return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})
            except ImportError:
                raise HTTPException(400, "openpyxl not installed — pip install openpyxl")
        else:
            buf = io.StringIO()
            writer = csv.writer(buf, delimiter=delim)
            writer.writerow(headers_out)
            for row in values:
                writer.writerow(row)
            buf.seek(0)
            filename = f"{fn_prefix}_{ts}.csv"
            return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                headers={"Content-Disposition": f'attachment; filename="{filename}"'})
    finally:
        release(conn)


# ── Letter Generation ──────────────────────────────────────────────────────────

@router.get("/letter-templates/{tid}/generate")
def generate_letter(
    tid:            str,
    applicant_ref:  str = Query(...),
    applicant_name: str = Query(default=""),
    product_name:   str = Query(default=""),
    product_code:   str = Query(default=""),
    face_amount:    float = Query(default=0),
    premium:        float = Query(default=0),
    risk_class:     str = Query(default=""),
    outcome:        str = Query(default=""),
    case_number:    str = Query(default=""),
    current:        CurrentUser = None,
):
    """Generate an HTML decision letter using a template."""
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM letter_templates WHERE id=%s AND is_active=true", (tid,))
        row = cur.fetchone()
        cur.close()
        if not row:
            raise HTTPException(404, f"Template {tid} not found")
        t = dict(row) if hasattr(row, "keys") else {}
    finally:
        release(conn)

    from datetime import datetime
    from fastapi.responses import HTMLResponse

    today = datetime.now().strftime("%d %B %Y")
    ref   = applicant_ref.upper()

    # Format currency
    def fmt_inr(amt):
        if not amt: return "—"
        return f"₹{amt:,.0f}"

    next_steps_html = "".join(
        f"<li>{s.strip()}</li>"
        for s in (t.get("next_steps") or "").split("\n")
        if s.strip()
    )

    outcome_color = {
        "APPROVED": "#16a34a", "APPROVED_STP": "#16a34a",
        "DECLINED": "#dc2626", "REFERRED": "#d97706",
        "APS_REQUEST": "#2563eb",
    }.get(outcome.upper(), "#374151")

    outcome_label = {
        "APPROVED": "APPROVED", "APPROVED_STP": "APPROVED — STRAIGHT THROUGH",
        "DECLINED": "DECLINED", "REFERRED": "PENDING REVIEW",
        "APS_REQUEST": "APS REQUESTED",
    }.get(outcome.upper(), outcome.upper())

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"/>
<title>UW Decision Letter — {ref}</title>
<style>
  * {{ margin:0; padding:0; box-sizing:border-box; }}
  body {{ font-family: Georgia, serif; color: #1f2937; background: #fff; padding: 40px; max-width: 800px; margin: 0 auto; }}
  .header {{ border-bottom: 3px solid #0f766e; padding-bottom: 20px; margin-bottom: 30px; display:flex; justify-content:space-between; align-items:flex-start; }}
  .company-name {{ font-size: 24px; font-weight: bold; color: #0f766e; }}
  .tagline {{ font-size: 12px; color: #6b7280; margin-top: 4px; }}
  .contact {{ text-align: right; font-size: 12px; color: #6b7280; line-height: 1.8; }}
  .date-ref {{ margin-bottom: 24px; font-size: 13px; color: #6b7280; }}
  .applicant {{ background: #f9fafb; border: 1px solid #e5e7eb; border-radius: 8px; padding: 16px 20px; margin-bottom: 24px; }}
  .applicant h3 {{ font-size: 11px; text-transform: uppercase; letter-spacing: 0.1em; color: #9ca3af; margin-bottom: 8px; }}
  .applicant-name {{ font-size: 18px; font-weight: bold; color: #111827; }}
  .applicant-ref {{ font-size: 12px; color: #6b7280; margin-top: 4px; font-family: monospace; }}
  .decision-badge {{ display: inline-block; background: {outcome_color}; color: white; padding: 8px 20px; border-radius: 6px; font-size: 13px; font-weight: bold; letter-spacing: 0.05em; margin-bottom: 24px; }}
  .policy-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-bottom: 24px; }}
  .policy-item {{ background: #f9fafb; border: 1px solid #e5e7eb; border-radius: 6px; padding: 12px 16px; }}
  .policy-label {{ font-size: 10px; text-transform: uppercase; letter-spacing: 0.08em; color: #9ca3af; margin-bottom: 4px; }}
  .policy-value {{ font-size: 15px; font-weight: 600; color: #111827; }}
  .section {{ margin-bottom: 24px; }}
  .section h2 {{ font-size: 13px; font-weight: bold; text-transform: uppercase; letter-spacing: 0.08em; color: #374151; margin-bottom: 10px; border-bottom: 1px solid #e5e7eb; padding-bottom: 6px; }}
  .body-text {{ font-size: 13px; line-height: 1.8; color: #374151; }}
  .next-steps {{ font-size: 13px; line-height: 2; color: #374151; padding-left: 20px; }}
  .footer {{ border-top: 1px solid #e5e7eb; padding-top: 16px; margin-top: 32px; font-size: 11px; color: #9ca3af; line-height: 1.6; }}
  .print-btn {{ position: fixed; top: 20px; right: 20px; background: #0f766e; color: white; border: none; padding: 10px 20px; border-radius: 6px; cursor: pointer; font-size: 13px; font-weight: 600; }}
  @media print {{ .print-btn {{ display: none; }} body {{ padding: 20px; }} }}
</style>
</head>
<body>
<button class="print-btn" onclick="window.print()">🖨️ Print / Save PDF</button>

<div class="header">
  <div>
    <div class="company-name">{t.get("header_company_name") or "RiskUW Insurance"}</div>
    <div class="tagline">{t.get("header_tagline") or "Automated Underwriting Decision"}</div>
  </div>
  <div class="contact">
    {t.get("contact_email") or ""}<br/>
    {t.get("contact_phone") or ""}<br/>
    IRDAI Reg. No. XXX
  </div>
</div>

<div class="date-ref">
  <strong>Date:</strong> {today} &nbsp;&nbsp;&nbsp;
  <strong>Ref:</strong> {case_number or ref} &nbsp;&nbsp;&nbsp;
  <strong>Application:</strong> {ref}
</div>

<div class="applicant">
  <h3>Applicant</h3>
  <div class="applicant-name">{applicant_name or "Applicant"}</div>
  <div class="applicant-ref">Ref: {ref}</div>
</div>

<div class="decision-badge">{outcome_label}</div>

<div class="policy-grid">
  <div class="policy-item">
    <div class="policy-label">Product</div>
    <div class="policy-value">{product_name or product_code or "—"}</div>
  </div>
  <div class="policy-item">
    <div class="policy-label">Sum Assured</div>
    <div class="policy-value">{fmt_inr(face_amount)}</div>
  </div>
  <div class="policy-item">
    <div class="policy-label">Annual Premium</div>
    <div class="policy-value">{fmt_inr(premium)}</div>
  </div>
  <div class="policy-item">
    <div class="policy-label">Risk Class</div>
    <div class="policy-value">{risk_class or "—"}</div>
  </div>
</div>

<div class="section">
  <h2>Decision</h2>
  <p class="body-text">{t.get("body_text") or ""}</p>
</div>

{"" if not next_steps_html else f'''<div class="section">
  <h2>Next Steps</h2>
  <ol class="next-steps">{next_steps_html}</ol>
</div>'''}

<div class="footer">
  {t.get("footer_text") or ""}
</div>
</body>
</html>"""

    return HTMLResponse(content=html, status_code=200)


@router.get("/notification-config", dependencies=_PLATFORM_ADMIN)
def get_notification_config(current: CurrentUser):
    from database import get_conn, release_conn
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT event, enabled, recipients, subject_tpl FROM notification_config ORDER BY event")
        rows = cur.fetchall()
        cur.close()
        return [dict(r) if hasattr(r,"keys") else
                {"event":r[0],"enabled":r[1],"recipients":r[2],"subject_tpl":r[3]}
                for r in rows]
    finally:
        release_conn(conn)


@router.post("/notification-config", dependencies=_PLATFORM_ADMIN)
def save_notification_config(body: dict, current: CurrentUser):
    if current.role not in ("admin","super_admin"):
        from fastapi import HTTPException
        raise HTTPException(403, "Admins only")
    from database import get_conn, release_conn
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO notification_config (event, enabled, updated_at)
            VALUES (%s, %s, now())
            ON CONFLICT (event) DO UPDATE
            SET enabled=EXCLUDED.enabled, updated_at=now()
        """, (body.get("event"), body.get("enabled", True)))
        conn.commit()
        cur.close()
        return {"status": "saved", "event": body.get("event"), "enabled": body.get("enabled")}
    finally:
        release_conn(conn)


@router.get("/notification-log", dependencies=_PLATFORM_ADMIN)
def get_notification_log(current: CurrentUser, limit: int = 20):
    from database import get_conn, release_conn
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT id, event, recipient, subject, status, error_code, error_msg,
                   applicant_ref, sent_at
            FROM notification_log
            ORDER BY sent_at DESC LIMIT %s
        """, (limit,))
        rows = [dict(r) if hasattr(r,"keys") else
                {"id":r[0],"event":r[1],"recipient":r[2],"subject":r[3],
                 "status":r[4],"error_code":r[5],"error_msg":r[6],
                 "applicant_ref":r[7],"sent_at":str(r[8]) if r[8] else None}
                for r in cur.fetchall()]
        cur.close()
        for r in rows:
            if r.get("sent_at") and not isinstance(r["sent_at"], str):
                r["sent_at"] = str(r["sent_at"])
        return rows
    finally:
        release_conn(conn)
