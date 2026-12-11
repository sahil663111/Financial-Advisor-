"""
Regression tests for Audit Checklist v2:
- Zero silent artificial defaults on empty simulation profiles
- Standalone MCP stdio user scoping (MCP_AUTHORIZED_USER_EMAIL)
- LangGraph Business CFO & Twin RBAC + strict org_id rejection (no cross-org fallback)
- Natural-language Financial Twin parameter extraction -> simulate_financial_twin
- 660-case independent NLP benchmark & ML drift/lifecycle monitoring
"""
import asyncio
import os
import unittest
from unittest.mock import patch

from bson import ObjectId
from fastapi.testclient import TestClient
from mongomock_motor import AsyncMongoMockClient

from app.main import app
from app.database import get_db
from app.individual.ai_lab.langgraph_advisor import (
    _extract_twin_query_params,
    run_langgraph_advisor,
)
from app.individual.ai_lab.nlp_engine import evaluate_nlp_pipeline
from app.mcp_server import _resolve_user_id


class TestAuditFixesV2(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.mock_client = AsyncMongoMockClient()
        self.db = self.mock_client["test_audit_v2"]
        self._prev_overrides = dict(app.dependency_overrides)
        app.dependency_overrides.clear()
        app.dependency_overrides[get_db] = lambda: self.db
        self._patch_db_main = patch("app.database.db", self.db)
        self._patch_get_db = patch("app.individual.ai.tools.financial_tools.get_db", return_value=self.db)
        self._patch_get_db_lg = patch("app.individual.ai_lab.langgraph_advisor.get_db", return_value=self.db)
        self._patch_get_db_mcp = patch("app.mcp_server.get_db", return_value=self.db)
        self._patch_biz_db = patch("app.business.ai.tools.get_db", return_value=self.db)
        self._patch_db_main.start()
        self._patch_get_db.start()
        self._patch_get_db_lg.start()
        self._patch_get_db_mcp.start()
        self._patch_biz_db.start()
        self.client = TestClient(app)

    def tearDown(self):
        self._patch_biz_db.stop()
        self._patch_get_db_mcp.stop()
        self._patch_get_db_lg.stop()
        self._patch_get_db.stop()
        self._patch_db_main.stop()
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self._prev_overrides)

    def _register_and_login(self, email: str) -> dict:
        res = self.client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "password": "StrongPassword!123",
                "full_name": "Audit User",
                "account_type": "INDIVIDUAL",
            },
        )
        self.assertIn(res.status_code, (200, 201), res.text)
        return res.json()

    def test_simulations_no_silent_artificial_defaults(self):
        user = self._register_and_login("empty_sim@example.com")
        headers = {"Authorization": f"Bearer {user['access_token']}"}
        res = self.client.get("/api/v1/individual/simulations/baseline", headers=headers)
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()
        bp = data["baseline_params"]
        ds = data["data_status"]

        self.assertEqual(bp["monthly_income"], 0.0)
        self.assertEqual(bp["monthly_expenses"], 0.0)
        self.assertEqual(bp["current_corpus"], 0.0)
        self.assertEqual(bp["monthly_sip"], 0.0)
        self.assertFalse(ds["is_complete"])
        self.assertIn("monthly_income", ds["missing_profile_fields"])
        self.assertIn("investment_or_liquid_corpus", ds["missing_profile_fields"])

    async def test_mcp_stdio_authorized_email_scoping(self):
        user = self._register_and_login("scoped_mcp@example.com")
        # Fail closed when MCP_AUTHORIZED_USER_EMAIL is unset in standalone mode
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("MCP_AUTHORIZED_USER_EMAIL", None)
            with self.assertRaises(PermissionError):
                await _resolve_user_id("scoped_mcp@example.com")
        with patch.dict(os.environ, {"MCP_AUTHORIZED_USER_EMAIL": "scoped_mcp@example.com"}):
            uid = await _resolve_user_id(None)
            self.assertEqual(uid, user["user"]["id"])
            with self.assertRaises(PermissionError):
                await _resolve_user_id("other_user@example.com")

    async def test_langgraph_rbac_and_strict_org_resolution(self):
        owner = self._register_and_login("owner_lg@example.com")
        other = self._register_and_login("other_lg@example.com")
        owner_headers = {"Authorization": f"Bearer {owner['access_token']}"}
        other_headers = {"Authorization": f"Bearer {other['access_token']}"}

        org1_res = self.client.post(
            "/api/v1/business/organizations",
            json={"name": "Owner Org", "business_type": "STARTUP", "accounting_method": "ACCRUAL"},
            headers=owner_headers,
        )
        self.assertIn(org1_res.status_code, (200, 201), org1_res.text)
        org1_id = org1_res.json()["_id"]

        org2_res = self.client.post(
            "/api/v1/business/organizations",
            json={"name": "Other Org", "business_type": "STARTUP", "accounting_method": "ACCRUAL"},
            headers=other_headers,
        )
        self.assertIn(org2_res.status_code, (200, 201), org2_res.text)
        org2_id = org2_res.json()["_id"]

        # Owner passing unauthorized org2_id MUST NOT fall back to org1_id
        lg_unauth = self.client.post(
            "/api/v1/individual/ai-lab/langgraph/run",
            json={"query": "Check my business stress test", "focus_mode": "BUSINESS", "org_id": org2_id},
            headers=owner_headers,
        )
        self.assertEqual(lg_unauth.status_code, 200)
        bz = lg_unauth.json()["specialist_reports"]["business_cfo"]
        self.assertFalse(bz["available"])
        self.assertEqual(bz["error"], "UNAUTHORIZED_ORG")

        # Add owner as EMPLOYEE in org2 -> must fail RBAC with PERMISSION_DENIED
        await self.db.org_members.insert_one({
            "org_id": org2_id,
            "user_id": owner["user"]["id"],
            "role": "EMPLOYEE",
        })
        lg_emp = self.client.post(
            "/api/v1/individual/ai-lab/langgraph/run",
            json={"query": "Check business runway", "focus_mode": "BUSINESS", "org_id": org2_id},
            headers=owner_headers,
        )
        self.assertEqual(lg_emp.status_code, 200)
        bz_emp = lg_emp.json()["specialist_reports"]["business_cfo"]
        self.assertFalse(bz_emp["available"])
        self.assertEqual(bz_emp["error"], "PERMISSION_DENIED")

    async def test_financial_twin_query_parameter_extraction_and_execution(self):
        user = self._register_and_login("twin_params@example.com")
        headers = {"Authorization": f"Bearer {user['access_token']}"}
        org_res = self.client.post(
            "/api/v1/business/organizations",
            json={"name": "Twin Query Studio", "business_type": "STARTUP", "accounting_method": "ACCRUAL"},
            headers=headers,
        )
        org_id = org_res.json()["_id"]
        self.client.post("/api/v1/twin/links", json={"org_id": org_id}, headers=headers)

        req = _extract_twin_query_params(
            "Can I withdraw ₹80,000 per month and hire an employee at ₹45k/month for 9 months with a 20% revenue drop?",
            org_id,
        )
        self.assertEqual(req.proposed_owner_withdrawal_monthly, 80000.0)
        self.assertEqual(req.proposed_new_hire_monthly, 45000.0)
        self.assertEqual(req.horizon_months, 9)
        self.assertEqual(req.revenue_shock_pct, -20.0)

        out = await run_langgraph_advisor(
            user["user"]["id"],
            "Can I withdraw 80k/month and hire a developer at 45000/month for 9 months?",
            focus_mode="TWIN",
            org_id=org_id,
        )
        tw = out["specialist_reports"]["financial_twin"]
        self.assertTrue(tw["available"])
        self.assertEqual(tw["scenario_params"]["proposed_owner_withdrawal_monthly"], 80000.0)
        self.assertEqual(tw["scenario_params"]["proposed_new_hire_monthly"], 45000.0)
        self.assertEqual(tw["scenario_params"]["horizon_months"], 9)

    async def test_extended_660_nlp_benchmark_and_drift_monitoring(self):
        user = self._register_and_login("eval_drift@example.com")
        headers = {"Authorization": f"Bearer {user['access_token']}"}

        eval_res = self.client.get("/api/v1/individual/ai-lab/eval?extended=true", headers=headers)
        self.assertEqual(eval_res.status_code, 200, eval_res.text)
        ev = eval_res.json()
        self.assertGreaterEqual(ev["benchmark_cases"], 500)
        self.assertGreaterEqual(ev["amount_accuracy"], 0.99)
        self.assertGreaterEqual(ev["category_accuracy"], 0.85)
        self.assertIn("macro_f1", ev)
        self.assertIn("per_category", ev)

        org_res = self.client.post(
            "/api/v1/business/organizations",
            json={"name": "Drift Co", "business_type": "STARTUP", "accounting_method": "ACCRUAL"},
            headers=headers,
        )
        org_id = org_res.json()["_id"]
        mon = self.client.get(f"/api/v1/business/organizations/{org_id}/ml/monitoring", headers=headers)
        self.assertEqual(mon.status_code, 200, mon.text)
        mon_data = mon.json()
        self.assertIn("drift_monitor", mon_data)
        self.assertIn("model_lifecycle", mon_data)
        self.assertEqual(mon_data["model_lifecycle"]["stage"], "SYNTHETIC_PREVIEW_ONLY")

    async def test_native_ai_libraries_active_in_clean_env(self):
        import importlib.util
        from app.individual.ai_lab import langgraph_advisor as lg_mod
        from app.individual.ai_lab import nlp_engine as nlp_mod
        from app import mcp_server as mcp_mod

        if importlib.util.find_spec("langgraph") is not None:
            self.assertTrue(lg_mod._HAS_LANGGRAPH)
            self.assertIsNotNone(lg_mod._COMPILED_GRAPH)
        if importlib.util.find_spec("spacy") is not None:
            self.assertEqual(type(nlp_mod._NLP).__module__.split(".")[0], "spacy")
        if importlib.util.find_spec("mcp") is not None:
            self.assertTrue(type(mcp_mod.mcp).__module__.startswith("mcp."))
