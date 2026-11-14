"""Synthetic contract tests for the exact policy filter used by CasesPage.

Run: venv/bin/python frontend/tests/policy_lookup_test.py (from repository root).
The isolated router uses fake auth and database dependencies; it never imports
application settings, reads .env files, or connects to an application database.
"""
import importlib.util
import sys
import types
import unittest
from pathlib import Path
from typing import Annotated, Any
from unittest.mock import MagicMock, patch
from uuid import UUID

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

CASE_ID = UUID("00000000-0000-4000-8000-000000000042")
TENANT_ID = "00000000-0000-4000-8000-000000000001"
user = types.SimpleNamespace(role="underwriter", tenant_id=TENANT_ID)
fake_deps = types.ModuleType("deps")
fake_deps.CurrentUser = Annotated[Any, Depends(lambda: user)]
router_path = Path(__file__).resolve().parents[2] / "backend/routers/policy_admin.py"
spec = importlib.util.spec_from_file_location("isolated_policy_admin", router_path)
policy_admin = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {"deps": fake_deps}):
    spec.loader.exec_module(policy_admin)
app = FastAPI()
app.include_router(policy_admin.router)


class ExactPolicyLookupTest(unittest.TestCase):
    def setUp(self):
        user.role = "underwriter"
        self.conn = MagicMock()
        self.cur = self.conn.cursor.return_value
        self.release = MagicMock()
        self.db_patch = patch.object(policy_admin, "_get_db", return_value=(self.conn, self.release))
        self.db = self.db_patch.start()
        self.addCleanup(self.db_patch.stop)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_exact_case_filter_is_tenant_scoped_and_parameterized(self):
        self.cur.fetchall.side_effect = [
            [{"id": UUID("00000000-0000-4000-8000-000000000099"),
              "case_id": CASE_ID, "applicant_ref": "SYNTHETIC-ONLY"}],
            [{"status": "IN_FORCE", "c": 1}],
        ]
        self.cur.fetchone.return_value = {"c": 1}
        response = self.client.get("/policy/list", params={"case_id": str(CASE_ID)})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["policies"][0]["case_id"], str(CASE_ID))
        queries = self.cur.execute.call_args_list
        for query in queries[:2]:
            sql, params = query.args
            self.assertIn("tenant_id = %s", sql)
            self.assertIn("case_id = %s", sql)
            self.assertEqual(params[:2], [TENANT_ID, str(CASE_ID)])
            self.assertNotIn(str(CASE_ID), sql)
        self.release.assert_called_once_with(self.conn)

    def test_no_exact_policy_returns_empty_not_another_applicant_match(self):
        self.cur.fetchall.side_effect = [[], []]
        self.cur.fetchone.return_value = {"c": 0}
        response = self.client.get("/policy/list", params={"case_id": str(CASE_ID)})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["policies"], [])
        self.assertEqual(response.json()["total"], 0)

    def test_queue_integer_and_malformed_ids_are_rejected_before_database(self):
        for case_id in ("42", "SYNTHETIC-ONLY", "' OR TRUE --"):
            with self.subTest(case_id=case_id):
                response = self.client.get("/policy/list", params={"case_id": case_id})
                self.assertEqual(response.status_code, 422)
        self.db.assert_not_called()

    def test_existing_unfiltered_list_keeps_its_tenant_scope(self):
        self.cur.fetchall.side_effect = [[], []]
        self.cur.fetchone.return_value = {"c": 0}
        response = self.client.get("/policy/list", params={"per_page": 30})
        self.assertEqual(response.status_code, 200)
        sql, params = self.cur.execute.call_args_list[0].args
        self.assertIn("tenant_id = %s", sql)
        self.assertNotIn("case_id = %s", sql)
        self.assertEqual(params, [TENANT_ID, 30, 0])

    def test_existing_role_guard_is_preserved(self):
        user.role = "agent"
        response = self.client.get("/policy/list", params={"case_id": str(CASE_ID)})
        self.assertEqual(response.status_code, 403)
        self.db.assert_not_called()


if __name__ == "__main__":
    unittest.main()
