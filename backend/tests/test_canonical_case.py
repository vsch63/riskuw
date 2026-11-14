"""Focused tests for the canonical application/case/queue transaction."""
from __future__ import annotations

import uuid

import pytest

from deps import TokenData
from routers.underwriting import EvaluateRequest
from services.canonical_case import IdempotencyConflict, persist_canonical_case
from .test_pilot_security import A, isolated_pg, security_db, sql
from .test_pilot_case_linkage import case_schema


def _install_idempotency_table(conn):
    sql(conn, """
        CREATE TABLE IF NOT EXISTS uw_submission_idempotency (
            id uuid PRIMARY KEY,
            tenant_id uuid NOT NULL,
            idempotency_key text NOT NULL,
            request_hash text NOT NULL,
            source text NOT NULL,
            status text NOT NULL,
            application_id uuid,
            case_id uuid,
            queue_id integer,
            response_json jsonb,
            created_at timestamptz DEFAULT now(),
            committed_at timestamptz,
            UNIQUE (tenant_id, idempotency_key)
        )
    """)


def _body(age=35):
    return EvaluateRequest(
        applicant_ref=f"CANONICAL-{uuid.uuid4().hex[:8]}",
        age=age,
        gender="MALE",
        state="MH",
        product_code="SYNTHETIC",
        face_amount=100000,
        coverage_term_yrs=20,
    )


def _result():
    return {
        "outcome": "REFERRED",
        "risk_class": "SUBSTANDARD",
        "net_debit_points": 80,
        "rules_fired": [{"rule_id": "SYNTHETIC", "debit_points": 80}],
    }


def test_same_idempotency_key_replays_one_committed_case(case_schema):
    _install_idempotency_table(case_schema)
    body = _body()
    current = TokenData(username="alice", role="underwriter", tenant_id=A)
    key = f"test-{uuid.uuid4()}"

    first = persist_canonical_case(body, _result(), current, idempotency_key=key)
    replay = persist_canonical_case(body, _result(), current, idempotency_key=key)

    assert first["case_id"] == replay["case_id"]
    assert first["queue_id"] == replay["queue_id"]
    assert replay["idempotent_replay"] is True
    with case_schema.cursor() as cur:
        cur.execute("SELECT count(*) AS count FROM application WHERE applicant_ref=%s", (body.applicant_ref,))
        assert cur.fetchone()["count"] == 1
        cur.execute("SELECT count(*) AS count FROM policy_admin_queue WHERE applicant_ref=%s", (body.applicant_ref,))
        assert cur.fetchone()["count"] == 1


def test_reusing_key_with_different_request_is_rejected(case_schema):
    _install_idempotency_table(case_schema)
    body = _body()
    current = TokenData(username="alice", role="underwriter", tenant_id=A)
    key = f"test-{uuid.uuid4()}"
    persist_canonical_case(body, _result(), current, idempotency_key=key)

    with pytest.raises(IdempotencyConflict):
        persist_canonical_case(_body(age=36), _result(), current, idempotency_key=key)
