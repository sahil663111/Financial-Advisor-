"""
Comprehensive tests for all 10 newly integrated ML subsystems:
  1. Mid-month Budget Overrun Forecaster (Ridge pace + overrun probability)
  2. Personal Credit Scorer v2 (GradientBoosting + feature attributions)
  3. Portfolio Risk, Correlation Clustering & 95% VaR Analyzer
  4. Dynamic Emergency Buffer Sizer (CV volatility + 500-path bootstrap survival)
  5. Business Credit Risk GBDT cash-crunch probability
  6. Business Customer Payment-Behavior Segmentation (KMeans + HHI)
  7. Learned Bank Reconciliation Ranker (TF-IDF + online LogisticRegression)
  8. Duplicate Invoice/Expense Detector & Merchant Entity Normalization
  9. JARVIS Semantic Intent Router (TF-IDF + LogisticRegression)
 10. MLOps PSI + KS Two-Sample Distribution Drift Monitoring
"""
from datetime import datetime, timedelta
import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from mongomock_motor import AsyncMongoMockClient

os.environ.setdefault("MONGODB_URI", "mongodb://localhost:27017")
os.environ.setdefault("JWT_SECRET", "test-secret-key-for-ml-integrations")
os.environ.setdefault("ENVIRONMENT", "development")

import app.database as database_mod
from app.auth.service import _FAILED_LOGINS
from app.database import get_db
from app.jarvis.semantic_router import get_semantic_router
from app.main import app
from app.ml.budget_forecaster import BudgetOverrunForecaster
from app.ml.credit_model.scorer import CreditScorer
from app.ml.duplicate_detector import detect_duplicate_records, normalize_merchant
from app.ml.emergency_buffer import size_dynamic_emergency_buffer
from app.ml.portfolio_risk import analyze_portfolio_risk


class TestMLIntegrations(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.mock_client = AsyncMongoMockClient()
        self.db = self.mock_client["test_ml_integrations"]
        database_mod.db = self.db
        database_mod.client = self.mock_client
        _FAILED_LOGINS.clear()
        self._prev_overrides = dict(app.dependency_overrides)
        app.dependency_overrides.clear()
        app.dependency_overrides[get_db] = lambda: self.db
        self._patch_db = patch("app.database.db", self.db)
        self._patch_db.start()
        self.client = TestClient(app)

    async def asyncTearDown(self):
        self._patch_db.stop()
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self._prev_overrides)

    def _register(self, email: str) -> dict:
        res = self.client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": "StrongPassword!123", "full_name": "ML Tester", "account_type": "BUSINESS"},
        )
        self.assertIn(res.status_code, (200, 201), res.text)
        return res.json()

    def test_unit_ml_engines_credit_portfolio_budget_buffer_dedup_and_router(self):
        # 1. Credit Scorer v2 (GBDT + attributions)
        scorer = CreditScorer()
        low_risk = scorer.score(120000, 100000, 10000, 15.0, 99.0, 4, 0)
        high_risk = scorer.score(40000, 600000, 26000, 88.0, 62.0, 1, 4)
        self.assertEqual(low_risk["model_version"], "gbdt-credit-v2")
        self.assertEqual(low_risk["training_source"], "synthetic_calibration")
        self.assertGreater(low_risk["estimated_credit_score"], high_risk["estimated_credit_score"])
        self.assertLess(low_risk["distress_probability"], high_risk["distress_probability"])
        self.assertGreaterEqual(len(low_risk["feature_contributions"]), 5)

        # 2. Portfolio Risk Clustering & VaR
        risk = analyze_portfolio_risk([
            {"name": "Nifty 50 ETF", "asset_type": "ETF", "quantity": 100, "current_price": 250},
            {"name": "Infosys Ltd", "asset_type": "STOCKS", "quantity": 20, "current_price": 1500},
            {"name": "Gold Bees", "asset_type": "GOLD", "quantity": 200, "current_price": 60},
            {"name": "HDFC FD", "asset_type": "FD", "quantity": 1, "current_price": 40000},
        ])
        self.assertTrue(risk["has_holdings"])
        self.assertGreater(risk["annualized_volatility_pct"], 0)
        self.assertGreater(risk["monthly_var_95_inr"], 0)
        self.assertGreaterEqual(len(risk["clusters"]), 2)

        # 3. Budget Overrun Forecaster (Ridge pace regression)
        now = datetime(2026, 12, 15)
        hist_expenses = []
        for mo in (9, 10, 11):
            for day in (2, 5, 10, 15, 20, 26):
                hist_expenses.append({"category": "FOOD", "amount": 1800.0, "date": datetime(2026, mo, day)})
        # Current month high spend pace
        for day in (2, 6, 10, 14):
            hist_expenses.append({"category": "FOOD", "amount": 2600.0, "date": datetime(2026, 12, day)})
        fc = BudgetOverrunForecaster().forecast_all(
            [{"category": "FOOD", "monthly_limit": 9000.0, "spent": 10400.0 - 1500.0}],
            hist_expenses,
            reference_date=now,
        )
        food_fc = fc["by_category"]["FOOD"]
        self.assertEqual(food_fc["method"], "ridge_pace_regression")
        self.assertGreater(food_fc["projected_month_end"], 10000.0)
        self.assertGreater(food_fc["overrun_probability"], 0.7)

        # 4. Dynamic Emergency Buffer Sizer
        buf = size_dynamic_emergency_buffer(
            liquid_assets=180000.0,
            incomes=[
                {"amount": 80000, "date": datetime(2026, 9, 1)},
                {"amount": 140000, "date": datetime(2026, 10, 1)},
                {"amount": 50000, "date": datetime(2026, 11, 1)},
            ],
            expenses=[
                {"amount": 42000, "date": datetime(2026, 9, 15)},
                {"amount": 48000, "date": datetime(2026, 10, 15)},
                {"amount": 45000, "date": datetime(2026, 11, 15)},
            ],
            monthly_emi=15000.0,
        )
        self.assertTrue(buf["available"])
        self.assertGreaterEqual(buf["recommended_months"], 5)
        self.assertIsNotNone(buf["shock_survival_prob_6m"])

        # 5. Merchant entity normalization + Duplicate detector
        self.assertEqual(normalize_merchant("SWIGGY*INSTAMART 89342"), "Swiggy")
        self.assertEqual(normalize_merchant("AMZN MKTP IN*91283"), "Amazon")
        dup = detect_duplicate_records([
            {"_id": "e1", "amount": 2400.0, "vendor_name": "AWS Cloud India", "description": "Hosting Dec", "date": datetime(2026, 12, 10)},
            {"_id": "e2", "amount": 2400.0, "vendor_name": "AWS*WEB SERVICES", "description": "Hosting Dec", "date": datetime(2026, 12, 11)},
            {"_id": "e3", "amount": 550.0, "vendor_name": "Uber", "description": "Airport cab", "date": datetime(2026, 12, 11)},
        ])
        self.assertGreaterEqual(dup["duplicate_count"], 1)

        # 6. JARVIS Semantic Router offline evaluation
        sem = get_semantic_router()
        eval_res = sem.evaluate_training_corpus()
        self.assertEqual(eval_res["accuracy"], 1.0)
        pred = sem.predict("Could my budgets overshoot before month end?")
        self.assertIsNotNone(pred)
        self.assertEqual(pred["tool"], "budget.ml_forecast")

    async def test_api_and_jarvis_end_to_end_ml_endpoints(self):
        u = self._register("ml_e2e@example.com")
        headers = {"X-Access-Token": u["access_token"]}
        uid = u["user"]["id"]

        # Create org
        org_res = self.client.post(
            "/api/v1/business/organizations",
            json={"name": "ML Ops Co", "business_type": "STARTUP", "accounting_method": "ACCRUAL"},
            headers=headers,
        )
        self.assertEqual(org_res.status_code, 201, org_res.text)
        org_id = org_res.json()["_id"]

        # Seed individual budget + expenses + holdings + incomes
        now = datetime.utcnow()
        await self.db.ind_budgets.insert_one({"user_id": uid, "category": "FOOD", "monthly_limit": 5000.0, "alert_threshold_pct": 80.0})
        await self.db.expenses.insert_many([
            {"user_id": uid, "amount": 4200.0, "category": "FOOD", "description": "Swiggy orders", "date": now},
            {"user_id": uid, "amount": 3500.0, "category": "FOOD", "description": "Groceries", "date": now - timedelta(days=32)},
        ])
        await self.db.investments.insert_many([
            {"user_id": uid, "asset_type": "ETF", "name": "Nifty ETF", "quantity": 50, "purchase_price": 200, "current_price": 240},
            {"user_id": uid, "asset_type": "GOLD", "name": "Gold ETF", "quantity": 100, "purchase_price": 50, "current_price": 60},
        ])
        await self.db.income.insert_one({"user_id": uid, "source": "SALARY", "amount": 90000.0, "frequency": "MONTHLY", "date": now})

        b_fc = self.client.get("/api/v1/individual/budgets/ml-forecast", headers=headers)
        self.assertEqual(b_fc.status_code, 200, b_fc.text)
        self.assertEqual(b_fc.json()["model_version"], "ridge-pace-v1")

        p_risk = self.client.get("/api/v1/individual/investments/ml-risk", headers=headers)
        self.assertEqual(p_risk.status_code, 200, p_risk.text)
        self.assertTrue(p_risk.json()["has_holdings"])

        ef_buf = self.client.get("/api/v1/individual/financial-health/emergency-buffer", headers=headers)
        self.assertEqual(ef_buf.status_code, 200, ef_buf.text)
        self.assertEqual(ef_buf.json()["model_version"], "volatility-bootstrap-buffer-v1")

        # Seed business invoices + customers + expenses + feedback for learned recon + drift
        cust = self.client.post(
            f"/api/v1/business/organizations/{org_id}/customers",
            json={"name": "Delayed Client Co", "email": "ap@delayed.test", "payment_terms_days": 30},
            headers=headers,
        ).json()
        await self.db.biz_invoices.insert_many([
            {
                "org_id": org_id, "customer_id": cust["_id"], "customer_name": "Delayed Client Co",
                "invoice_number": "INV-2026-001", "total_amount": 50000.0, "amount_paid": 0.0, "amount_due": 50000.0,
                "status": "OVERDUE", "issue_date": now - timedelta(days=50), "due_date": now - timedelta(days=20),
            },
            {
                "org_id": org_id, "customer_id": cust["_id"], "customer_name": "Delayed Client Co",
                "invoice_number": "INV-2026-002", "total_amount": 30000.0, "amount_paid": 30000.0, "amount_due": 0.0,
                "status": "PAID", "issue_date": now - timedelta(days=80), "due_date": now - timedelta(days=50),
                "updated_at": now - timedelta(days=30),
            },
        ])
        for i in range(6):
            await self.db.biz_expenses.insert_one({
                "org_id": org_id, "amount": 1000.0 + i * 50, "vendor_name": "Airtel Fiber",
                "description": "Office internet", "date": now - timedelta(days=60 + i * 10), "status": "APPROVED",
            })
        await self.db.biz_expenses.insert_many([
            {"org_id": org_id, "amount": 4999.0, "vendor_name": "AWS*CLOUD", "description": "Hosting", "date": now - timedelta(days=1), "status": "APPROVED"},
            {"org_id": org_id, "amount": 4999.0, "vendor_name": "AWS Web Services", "description": "Hosting", "date": now, "status": "APPROVED"},
            {"org_id": org_id, "amount": 5200.0, "vendor_name": "Jio", "description": "Lease", "date": now - timedelta(days=2), "status": "APPROVED"},
        ])
        for k in range(6):
            await self.db.reconciliation_feedback.insert_one({
                "org_id": org_id,
                "transaction_description": "Delayed Client Co INV-2026" if k % 2 == 0 else "Unrelated transfer",
                "transaction_amount": 50000.0 if k % 2 == 0 else 999.0,
                "candidate_type": "INVOICE",
                "candidate_id": f"c{k}",
                "candidate_label": "INV-2026-001 Delayed Client Co",
                "accepted": (k % 2 == 0),
                "created_at": now,
            })

        seg_res = self.client.get(f"/api/v1/business/organizations/{org_id}/ml/customer-segments", headers=headers)
        self.assertEqual(seg_res.status_code, 200, seg_res.text)
        self.assertEqual(seg_res.json()["customer_count"], 1)

        dup_res = self.client.post(f"/api/v1/business/organizations/{org_id}/ml/duplicates/scan", headers=headers)
        self.assertEqual(dup_res.status_code, 200, dup_res.text)
        self.assertGreaterEqual(dup_res.json()["total_flagged_pairs"], 1)

        rec_res = self.client.post(
            f"/api/v1/business/organizations/{org_id}/ml/reconciliation/suggest",
            json={"date": now.isoformat(), "amount": 50000.0, "description": "NEFT Delayed Client Co INV-2026-001", "direction": "CREDIT"},
            headers=headers,
        )
        self.assertEqual(rec_res.status_code, 200, rec_res.text)
        self.assertTrue(rec_res.json()["learned_ranker_active"])
        self.assertEqual(rec_res.json()["model_version"], "tfidf-logreg-recon-v2")

        mon_res = self.client.get(f"/api/v1/business/organizations/{org_id}/ml/monitoring", headers=headers)
        self.assertEqual(mon_res.status_code, 200, mon_res.text)
        mon_json = mon_res.json()
        self.assertIn("expense_amount_psi", mon_json["drift_monitor"])
        self.assertIn("expense_ks_pvalue", mon_json["drift_monitor"])
        self.assertIn("jarvis_semantic_router", mon_json["ml_subsystems"])

        # JARVIS commands for the 4 new ML tools + eval endpoint
        jr_eval = self.client.get("/api/v1/jarvis/ml-router/eval", headers=headers)
        self.assertEqual(jr_eval.status_code, 200)
        self.assertEqual(jr_eval.json()["accuracy"], 1.0)

        ctx = {"page_key": "individual_dashboard", "current_path": "/individual/dashboard", "active_org_id": org_id, "filters": {}}
        for prompt, tool in [
            ("Forecast my budget overruns for this month", "budget.ml_forecast"),
            ("Analyze my portfolio risk and correlation clusters", "investment.ml_risk"),
            ("Segment our business customers by payment behavior", "business.customer_segments"),
            ("Scan company expenses for duplicate bills", "business.duplicate_scan"),
        ]:
            cmd = self.client.post("/api/v1/jarvis/commands", json={"text": prompt, "frontend_context": ctx}, headers=headers).json()
            self.assertEqual(cmd["status"], "COMPLETED", f"Failed on {prompt}: {cmd}")
            self.assertEqual(cmd["step_results"][0]["tool"], tool)
