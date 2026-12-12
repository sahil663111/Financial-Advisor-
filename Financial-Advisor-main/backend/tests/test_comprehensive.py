"""
Comprehensive end-to-end verification suite covering:
  - Auth session tracking, refresh token rotation, reuse detection, revocation, throttling
  - Production database connection failure safeguard
  - Multi-tenant & AI conversation isolation
  - Atomic journal posting, rollback, concurrent double-void prevention
  - Cash flow statement excluding unpaid invoices
  - GST CGST/SGST rounding, Payroll totals & balanced journals, Credit risk & Health score
  - ML models: Isolation Forest + MAD, TF-IDF + feedback classifier, rolling backtest forecasting,
    invoice payment-delay ML (synthetic safeguard + real org training), recurring detector, reconciliation
  - Individual reverse goal planner & Personal-Business Financial Twin + controlled proposals
"""
import asyncio
from datetime import datetime, timedelta
import os
from unittest.mock import patch
import unittest

from bson import ObjectId
from fastapi.testclient import TestClient
from mongomock_motor import AsyncMongoMockClient

os.environ.setdefault("MONGODB_URI", "mongodb://localhost:27017")
os.environ.setdefault("JWT_SECRET", "test-secret-key-for-comprehensive-suite")
os.environ.setdefault("ENVIRONMENT", "development")

from app.main import app
import app.database as database_mod
from app.database import get_db
from app.auth.service import _FAILED_LOGINS
from app.business.accounting.coa_service import generate_default_coa
from app.business.accounting.journal_service import create_journal_entry, void_journal_entry, _balance_delta
from app.business.accounting.journal_schemas import CreateJournalEntryRequest, JournalLineRequest
from app.business.finance.cashflow_service import get_cash_flow
from app.business.sales.invoice_service import _calculate_items, create_invoice
from app.business.sales.schemas import CreateInvoiceRequest, InvoiceItemRequest
from app.business.sales.payment_service import record_invoice_payment
from app.business.sales.schemas import RecordPaymentRequest
from app.business.payroll.employee_service import compute_salary_summary
from app.business.payroll.payroll_service import run_payroll, approve_payroll, mark_payroll_paid
from app.business.payroll.schemas import RunPayrollRequest
from app.business.ml.credit_risk_service import calculate_credit_risk
from app.business.ml.health_score_service import calculate_health_score
from app.business.ml.forecasting_service import compute_forecast_with_backtest
from app.business.ml.invoice_delay_service import predict_open_invoices, train_org_invoice_delay_model
from app.business.ml.reconciliation_service import suggest_reconciliation_matches, record_reconciliation_feedback
from app.business.ml.schemas import ReconciliationTransactionInput, ReconciliationFeedbackRequest
from app.ml.expense_anomaly.detector import AnomalyDetector
from app.ml.expense_classifier.classifier import ExpenseClassifier
from app.ml.recurring.detector import detect_recurring_expenses
from app.ml.goal_model.simulator import compute_reverse_goal_plan
import pandas as pd


class TestComprehensiveSuite(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.mock_client = AsyncMongoMockClient()
        self.db = self.mock_client["test_financial_advisor"]
        database_mod.db = self.db
        database_mod.client = self.mock_client
        _FAILED_LOGINS.clear()
        self._prev_overrides = dict(app.dependency_overrides)
        app.dependency_overrides.clear()
        app.dependency_overrides[get_db] = lambda: self.db
        self.client = TestClient(app)

    async def asyncTearDown(self):
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self._prev_overrides)

    def _register_and_login(self, email: str, password: str = "StrongPass@123", name: str = "Test User"):
        res = self.client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": password, "full_name": name, "account_type": "BUSINESS"},
        )
        self.assertEqual(res.status_code, 200, res.text)
        return res.json()

    async def test_auth_sessions_rotation_reuse_revocation_and_throttling(self):
        reg = self._register_and_login("sec@example.com")
        access1 = reg["access_token"]
        refresh1 = reg["refresh_token"]
        sid = reg["session_id"]

        # List sessions
        sess_res = self.client.get("/api/v1/auth/sessions", headers={"X-Access-Token": access1})
        self.assertEqual(sess_res.status_code, 200)
        sessions = sess_res.json()
        self.assertEqual(len(sessions), 1)
        self.assertTrue(sessions[0]["is_current"])

        # Refresh rotates token
        ref_res = self.client.post("/api/v1/auth/refresh", json={"refresh_token": refresh1})
        self.assertEqual(ref_res.status_code, 200)
        ref_data = ref_res.json()
        self.assertNotEqual(ref_data["refresh_token"], refresh1)
        access2 = ref_data["access_token"]

        # Reusing old refresh1 triggers reuse detection and revokes the session
        reuse_res = self.client.post("/api/v1/auth/refresh", json={"refresh_token": refresh1})
        self.assertEqual(reuse_res.status_code, 401)

        # Access token for revoked session is now rejected
        me_after_reuse = self.client.get("/api/v1/auth/me", headers={"X-Access-Token": access2})
        self.assertEqual(me_after_reuse.status_code, 401)

        # Login again and test manual session revocation
        login_res = self.client.post("/api/v1/auth/login", json={"email": "sec@example.com", "password": "StrongPass@123"})
        self.assertEqual(login_res.status_code, 200)
        login_data = login_res.json()
        del_res = self.client.delete(
            f"/api/v1/auth/sessions/{login_data['session_id']}",
            headers={"X-Access-Token": login_data["access_token"]},
        )
        self.assertEqual(del_res.status_code, 200)
        self.assertEqual(
            self.client.get("/api/v1/auth/me", headers={"X-Access-Token": login_data["access_token"]}).status_code,
            401,
        )

        # Test login throttling after 5 failed attempts
        for _ in range(5):
            r = self.client.post("/api/v1/auth/login", json={"email": "sec@example.com", "password": "WrongPassword!"})
            self.assertEqual(r.status_code, 400)
        throttled = self.client.post("/api/v1/auth/login", json={"email": "sec@example.com", "password": "WrongPassword!"})
        self.assertEqual(throttled.status_code, 429)

    async def test_production_db_failure_does_not_fallback_to_mock(self):
        class FailingClient:
            def __init__(self, *args, **kwargs):
                pass
            class admin:
                @staticmethod
                async def command(_):
                    raise ConnectionError("Atlas unreachable")
            def __getitem__(self, _):
                return None

        with patch.object(database_mod.settings, "ENVIRONMENT", "production"), \
             patch.object(database_mod.motor.motor_asyncio, "AsyncIOMotorClient", FailingClient):
            with self.assertRaises(RuntimeError):
                await database_mod.connect_to_mongodb()

    def _create_org(self, token: str, name: str) -> str:
        res = self.client.post(
            "/api/v1/business/organizations",
            json={"name": name, "business_type": "STARTUP"},
            headers={"X-Access-Token": token},
        )
        self.assertEqual(res.status_code, 201, res.text)
        return res.json()["_id"]

    async def test_tenant_and_ai_conversation_isolation(self):
        user_a = self._register_and_login("a@org.com", name="Owner A")
        user_b = self._register_and_login("b@org.com", name="Owner B")
        token_a = user_a["access_token"]
        token_b = user_b["access_token"]

        org_a = self._create_org(token_a, "Org Alpha")
        org_b = self._create_org(token_b, "Org Beta")

        # Create AI conversation in Org B
        conv_b = self.client.post(
            f"/api/v1/business/organizations/{org_b}/ai/conversations",
            headers={"X-Access-Token": token_b},
        )
        self.assertEqual(conv_b.status_code, 200)
        conv_b_id = conv_b.json()["id"]

        # User A cannot read Org B expenses or Org B AI conversation messages (even via Org A path!)
        self.assertEqual(
            self.client.get(f"/api/v1/business/organizations/{org_b}/expenses", headers={"X-Access-Token": token_a}).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(
                f"/api/v1/business/organizations/{org_a}/ai/conversations/{conv_b_id}/messages",
                headers={"X-Access-Token": token_a},
            ).status_code,
            404,
        )

    async def test_accounting_atomicity_rollback_void_concurrency_and_cashflow(self):
        user = self._register_and_login("acct@org.com", name="Accountant")
        token = user["access_token"]
        user_id = user["user"]["id"]
        org_id = self._create_org(token, "Ledger Corp")

        # Ensure COA exists
        coa_count = await self.db.accounts.count_documents({"org_id": org_id})
        if coa_count == 0:
            await generate_default_coa(org_id, self.db)

        bank_acc = await self.db.accounts.find_one({"org_id": org_id, "account_sub_type": "BANK"})
        rev_acc = await self.db.accounts.find_one({"org_id": org_id, "account_type": "REVENUE"})
        ar_acc = await self.db.accounts.find_one({"org_id": org_id, "account_sub_type": "ACCOUNTS_RECEIVABLE"})
        gst_acc = await self.db.accounts.find_one({"org_id": org_id, "account_sub_type": "TAX_PAYABLE"})
        self.assertIsNotNone(bank_acc)
        self.assertIsNotNone(rev_acc)

        # Balance delta check
        self.assertEqual(_balance_delta("ASSET", debit=100, credit=0), 100.0)
        self.assertEqual(_balance_delta("REVENUE", debit=0, credit=500), 500.0)

        # Create balanced journal entry and verify concurrent voiding only voids once
        je = await create_journal_entry(
            org_id=org_id,
            user_id=user_id,
            data=CreateJournalEntryRequest(
                date=datetime.utcnow(),
                description="Capital test",
                lines=[
                    JournalLineRequest(account_code=bank_acc["code"], debit=10000.0, credit=0.0),
                    JournalLineRequest(account_code=rev_acc["code"], debit=0.0, credit=10000.0),
                ],
            ),
            db=self.db,
        )
        results = await asyncio.gather(
            void_journal_entry(org_id, je["_id"], user_id, "Dup test", self.db),
            void_journal_entry(org_id, je["_id"], user_id, "Dup test", self.db),
            return_exceptions=True,
        )
        successes = [r for r in results if not isinstance(r, Exception)]
        failures = [r for r in results if isinstance(r, Exception)]
        self.assertEqual(len(successes), 1)
        self.assertEqual(len(failures), 1)

        bank_after_void = await self.db.accounts.find_one({"org_id": org_id, "code": bank_acc["code"]})
        self.assertAlmostEqual(bank_after_void["current_balance"], bank_acc.get("current_balance", 0.0), places=2)

        # Rollback on injected failure mid-update
        accounts_cls = type(self.db.accounts)
        orig_update_one = accounts_cls.update_one
        call_count = {"n": 0}

        async def flaky_update_one(coll_self, *args, **kwargs):
            call_count["n"] += 1
            if call_count["n"] == 2:
                raise RuntimeError("Simulated mid-transaction failure")
            return await orig_update_one(coll_self, *args, **kwargs)

        with patch.object(accounts_cls, "update_one", new=flaky_update_one):
            with self.assertRaises(RuntimeError):
                await create_journal_entry(
                    org_id=org_id,
                    user_id=user_id,
                    data=CreateJournalEntryRequest(
                        date=datetime.utcnow(),
                        description="Should rollback",
                        lines=[
                            JournalLineRequest(account_code=bank_acc["code"], debit=5000.0, credit=0.0),
                            JournalLineRequest(account_code=rev_acc["code"], debit=0.0, credit=5000.0),
                        ],
                    ),
                    db=self.db,
                )
        bank_after_rb = await self.db.accounts.find_one({"org_id": org_id, "code": bank_acc["code"]})
        self.assertAlmostEqual(bank_after_rb["current_balance"], bank_acc.get("current_balance", 0.0), places=2)

        # GST rounding exactness check
        calc = _calculate_items([{"description": "Svc", "quantity": 1, "unit_price": 5.61, "discount_pct": 0.0, "gst_rate_pct": 18.0, "gst_type": "CGST_SGST"}])
        item = calc["items"][0]
        self.assertAlmostEqual(item["cgst"] + item["sgst"], item["gst_amount"], places=2)

        # Cashflow must NOT count unpaid invoice as operating cash inflow
        cust = await self.db.biz_customers.insert_one({"org_id": org_id, "name": "Acme", "is_active": True})
        inv = await create_invoice(
            org_id=org_id,
            user_id=user_id,
            data=CreateInvoiceRequest(
                customer_id=str(cust.inserted_id),
                issue_date=datetime.utcnow(),
                due_date=datetime.utcnow() + timedelta(days=30),
                items=[InvoiceItemRequest(description="Retainer", quantity=1, unit_price=10000.0, gst_rate_pct=18.0)],
                receivable_account_code=ar_acc["code"],
                revenue_account_code=rev_acc["code"],
                gst_payable_account_code=gst_acc["code"],
            ),
            db=self.db,
        )
        cf_unpaid = await get_cash_flow(org_id, self.db, datetime.utcnow() - timedelta(days=1), datetime.utcnow() + timedelta(days=1))
        self.assertEqual(cf_unpaid["operating"]["inflow"], 0.0)

        # Recording payment DOES register operating cash inflow
        await record_invoice_payment(
            org_id=org_id,
            invoice_id=inv["_id"],
            user_id=user_id,
            data=RecordPaymentRequest(
                amount=11800.0,
                payment_date=datetime.utcnow(),
                payment_method="BANK_TRANSFER",
                bank_account_code=bank_acc["code"],
            ),
            db=self.db,
        )
        cf_paid = await get_cash_flow(org_id, self.db, datetime.utcnow() - timedelta(days=1), datetime.utcnow() + timedelta(days=1))
        self.assertAlmostEqual(cf_paid["operating"]["inflow"], 11800.0, places=2)

        # Credit Risk & Health Score handle runway=None safely
        credit_res = await calculate_credit_risk(org_id, self.db)
        self.assertGreaterEqual(credit_res.score, 0)
        health_res = await calculate_health_score(org_id, self.db)
        self.assertGreaterEqual(health_res.score, 0)

    async def test_payroll_totals_and_balanced_journals(self):
        user = self._register_and_login("pay@org.com", name="HR")
        org_id = self._create_org(user["access_token"], "PayCorp")
        if await self.db.accounts.count_documents({"org_id": org_id}) == 0:
            await generate_default_coa(org_id, self.db)

        await self.db.employees.insert_one({
            "org_id": org_id, "employee_code": "EMP-0001", "full_name": "Riya Sharma",
            "status": "ACTIVE", "basic_salary": 25000.0, "hra": 10000.0,
            "special_allowance": 5000.0, "other_allowances": 0.0,
            "pf_applicable": True, "tds_monthly": 1000.0, "professional_tax": 200.0, "other_deductions": 0.0,
        })
        run_req = RunPayrollRequest(period_year=2026, period_month=11, payment_date=datetime.utcnow())
        run = await run_payroll(org_id, user["user"]["id"], run_req, self.db)
        self.assertEqual(run["totals"]["gross"], 40000.0)

        approved = await approve_payroll(org_id, run["_id"], user["user"]["id"], "Approved", self.db)
        self.assertEqual(approved["status"], "APPROVED")
        self.assertIsNotNone(approved["journal_entry_id"])

        paid = await mark_payroll_paid(org_id, run["_id"], user["user"]["id"], "UTR-99", datetime.utcnow(), self.db)
        self.assertEqual(paid["status"], "PAID")

    async def test_ml_models_anomaly_classifier_forecast_invoice_delay_recurring_and_recon(self):
        # 1. Isolation Forest + MAD Anomaly Detector
        det = AnomalyDetector()
        history = [1200, 1450, 1300, 1600, 1100, 1500, 1350, 1400, 1250, 1550]
        normal_res = det.detect(1450, "FOOD", 1370, 150, len(history), historical_amounts=history)
        spike_res = det.detect(28000, "FOOD", 1370, 150, len(history), historical_amounts=history)
        self.assertFalse(normal_res["is_anomaly"])
        self.assertTrue(spike_res["is_anomaly"])
        self.assertEqual(spike_res["algorithm"], "isolation_forest+mad")

        # 2. Self-Learning Expense Classifier (word boundary + feedback adaptation)
        clf = ExpenseClassifier()
        self.assertEqual(clf.classify("Swiggy biryani dinner")["category"], "FOOD")
        # Ensure 'automation' doesn't match 'auto' substring!
        self.assertNotEqual(clf.classify("automation tooling fee")["matched_keyword"], "auto")
        clf.fit_with_feedback([{"text": "Acme Cloud Hosting", "category": "BILLS"}])
        fb_pred = clf.classify("Acme Cloud Hosting")
        self.assertEqual(fb_pred["category"], "BILLS")
        self.assertEqual(fb_pred["source"], "user_feedback_exact")

        # 3. Rolling-origin Backtest Forecasting
        series = pd.Series([100000, 108000, 115000, 112000, 120000, 128000, 132000, 140000, 145000, 152000])
        bt = compute_forecast_with_backtest(series, periods=3)
        self.assertEqual(len(bt["preds"]), 3)
        self.assertGreater(len(bt["model_comparisons"]), 2)
        self.assertIsNotNone(bt["backtest_mae"])

        # 4. Invoice Delay ML + Synthetic Safeguard + Org Training Threshold
        user = self._register_and_login("ml@org.com", name="ML Owner")
        org_id = self._create_org(user["access_token"], "ML Corp")
        await self.db.biz_invoices.insert_one({
            "org_id": org_id, "invoice_number": "INV-2026-0001", "customer_id": "c1",
            "customer_name": "Acme Tech", "issue_date": datetime.utcnow() - timedelta(days=20),
            "due_date": datetime.utcnow() + timedelta(days=10), "total_amount": 50000.0,
            "amount_due": 50000.0, "subtotal": 42372.88, "total_gst": 7627.12, "status": "SENT",
            "items": [{"description": "Dev"}],
        })
        delay_res = await predict_open_invoices(org_id, self.db)
        self.assertEqual(delay_res["open_invoice_count"], 1)
        self.assertEqual(delay_res["model_info"]["training_source"], "synthetic")
        self.assertFalse(delay_res["model_info"]["production_activated"])

        with self.assertRaises(Exception):
            await train_org_invoice_delay_model(org_id, self.db)

        # Insert 20 paid invoices and verify real org model trains & activates
        for idx in range(20):
            iss = datetime.utcnow() - timedelta(days=90 - idx * 3)
            due = iss + timedelta(days=30)
            paid = due + timedelta(days=(idx % 7) - 1)
            await self.db.biz_invoices.insert_one({
                "org_id": org_id, "invoice_number": f"INV-HIST-{idx:03d}", "customer_id": "c1",
                "customer_name": "Acme Tech", "issue_date": iss, "due_date": due,
                "total_amount": 25000.0 + idx * 500, "amount_due": 0.0, "subtotal": 21186.44,
                "total_gst": 3813.56, "status": "PAID", "items": [{"description": "Dev"}],
                "payments": [{"amount": 25000.0 + idx * 500, "payment_date": paid}],
            })
        real_metrics = await train_org_invoice_delay_model(org_id, self.db)
        self.assertEqual(real_metrics["training_source"], "organization_real_history")
        self.assertTrue(real_metrics["production_activated"])

        # 5. Recurring Expenses & Price Hike Detection
        now = datetime.utcnow()
        rec_items = [
            {"description": "Netflix Subscription", "amount": 649.0, "category": "BILLS", "date": now - timedelta(days=62)},
            {"description": "Netflix Subscription", "amount": 649.0, "category": "BILLS", "date": now - timedelta(days=31)},
            {"description": "Netflix Subscription", "amount": 799.0, "category": "BILLS", "date": now - timedelta(days=1)},
        ]
        rec = detect_recurring_expenses(rec_items, reference_date=now)
        self.assertEqual(rec["count"], 1)
        self.assertTrue(rec["recurring_items"][0]["price_hike_detected"])

        # 6. Self-learning Reconciliation Assistant
        tx = ReconciliationTransactionInput(
            date=datetime.utcnow(), amount=50000.0, description="NEFT Acme Tech INV-2026-0001", direction="CREDIT"
        )
        sug = await suggest_reconciliation_matches(org_id, tx, self.db)
        self.assertGreaterEqual(len(sug["suggestions"]), 1)
        top = sug["suggestions"][0]
        self.assertEqual(top["candidate_type"], "INVOICE")
        await record_reconciliation_feedback(
            org_id, user["user"]["id"],
            ReconciliationFeedbackRequest(
                transaction_description=tx.description, transaction_amount=tx.amount,
                candidate_type=top["candidate_type"], candidate_id=top["candidate_id"],
                candidate_label=top["candidate_label"], accepted=True,
            ),
            self.db,
        )
        sug2 = await suggest_reconciliation_matches(org_id, tx, self.db)
        self.assertGreaterEqual(sug2["suggestions"][0]["confidence"], top["confidence"])

    async def test_reverse_goal_planner_and_financial_twin(self):
        # 1. Reverse Goal Planner (feasible + infeasible cases)
        goal = {
            "_id": "g1", "name": "House Downpayment", "target_amount": 800000.0,
            "current_amount": 100000.0, "target_date": datetime.utcnow() + timedelta(days=365),
            "inflation_rate": 6.0, "expected_return": 10.0, "monthly_contribution": 15000.0,
        }
        cat_avg = {"RENT": 20000.0, "FOOD": 15000.0, "SHOPPING": 12000.0, "ENTERTAINMENT": 10000.0}
        plan_infeasible = compute_reverse_goal_plan(
            goal=goal,
            monthly_income_series=[75000.0, 74000.0, 76000.0],
            monthly_expense_series=[57000.0, 58000.0, 56000.0],
            category_monthly_avg=cat_avg,
            locked_categories=["RENT"],
        )
        self.assertFalse(plan_infeasible["feasible_within_budget"])
        self.assertIsNotNone(plan_infeasible["infeasibility_reason"])
        self.assertGreater(plan_infeasible["recommended_timeline_extension_months"], 0)
        # Ensure locked RENT is never cut
        cut_cats = {c["category"] for c in plan_infeasible["category_adjustments"]}
        self.assertNotIn("RENT", cut_cats)

        # Feasible small goal
        small_goal = {
            "_id": "g2", "name": "Emergency Buffer", "target_amount": 150000.0,
            "current_amount": 80000.0, "target_date": datetime.utcnow() + timedelta(days=365),
            "inflation_rate": 5.0, "expected_return": 8.0, "monthly_contribution": 3000.0,
        }
        plan_feasible = compute_reverse_goal_plan(
            goal=small_goal,
            monthly_income_series=[80000.0, 82000.0, 79000.0],
            monthly_expense_series=[50000.0, 51000.0, 49000.0],
            category_monthly_avg=cat_avg,
            locked_categories=["RENT"],
        )
        self.assertTrue(plan_feasible["feasible_within_budget"])
        self.assertGreaterEqual(plan_feasible["adjusted_scenario"]["success_probability"], 80.0)

        # 2. Personal-Business Financial Twin End-to-End via API
        owner = self._register_and_login("twin@owner.com", name="Twin Owner")
        token = owner["access_token"]
        headers = {"X-Access-Token": token}
        org_id = self._create_org(token, "Twin Studio")

        # Without consent link, simulation is rejected
        no_link_res = self.client.post(
            "/api/v1/twin/simulate",
            json={"org_id": org_id, "proposed_owner_withdrawal_monthly": 40000.0},
            headers=headers,
        )
        self.assertEqual(no_link_res.status_code, 400)

        # Authorize link
        link_res = self.client.post(
            "/api/v1/twin/links",
            json={"org_id": org_id},
            headers=headers,
        )
        self.assertEqual(link_res.status_code, 200)

        # Add personal goal + seed business bank cash
        self.client.post(
            "/api/v1/individual/goals/",
            json={
                "name": "Home Fund", "goal_type": "HOUSE", "target_amount": 500000.0,
                "current_amount": 100000.0, "target_date": (datetime.utcnow() + timedelta(days=540)).isoformat(),
                "monthly_contribution": 15000.0,
            },
            headers=headers,
        )
        await self.db.accounts.update_one(
            {"org_id": org_id, "account_sub_type": "BANK"},
            {"$set": {"current_balance": 600000.0}},
        )

        sim_res = self.client.post(
            "/api/v1/twin/simulate",
            json={
                "org_id": org_id,
                "proposed_owner_withdrawal_monthly": 50000.0,
                "proposed_new_hire_monthly": 30000.0,
                "horizon_months": 6,
                "create_proposals": True,
            },
            headers=headers,
        )
        self.assertEqual(sim_res.status_code, 200, sim_res.text)
        sim_data = sim_res.json()
        self.assertIn(sim_data["verdict"], ("SAFE", "CONDITIONAL", "UNSAFE"))
        self.assertIn("evidence_graph", sim_data)
        self.assertEqual(len(sim_data["timeline"]), 6)
        self.assertIsNotNone(sim_data["goal_impact"])

        # Parameter sensitivity: hire + negative shock must alter buffer, safe draw, cash & verdict/timeline
        stressed_res = self.client.post(
            "/api/v1/twin/simulate",
            json={
                "org_id": org_id,
                "proposed_owner_withdrawal_monthly": 180000.0,
                "proposed_new_hire_monthly": 95000.0,
                "revenue_shock_pct": -35.0,
                "invoice_delay_extra_days": 20,
                "personal_expense_shock_monthly": 40000.0,
                "horizon_months": 6,
                "create_proposals": False,
            },
            headers=headers,
        )
        self.assertEqual(stressed_res.status_code, 200, stressed_res.text)
        stressed = stressed_res.json()
        self.assertGreater(stressed["safety_buffer_required"], sim_data["safety_buffer_required"])
        self.assertLess(stressed["business_min_projected_cash"], sim_data["business_min_projected_cash"])
        self.assertLessEqual(stressed["safe_withdrawal_max"], sim_data["safe_withdrawal_max"])
        self.assertNotEqual(stressed["timeline"], sim_data["timeline"])

        # Proposal approval workflow
        if sim_data["proposals"]:
            prop_id = sim_data["proposals"][0]["id"]
            dec_res = self.client.post(
                f"/api/v1/twin/proposals/{prop_id}/decide",
                json={"decision": "APPROVE", "note": "Looks good"},
                headers=headers,
            )
            self.assertEqual(dec_res.status_code, 200)
            self.assertEqual(dec_res.json()["status"], "APPROVED")

    async def test_merged_individual_features_and_ai_lab(self):
        user = self._register_and_login("kedarmerge@example.com", name="Merged User")
        headers = {"X-Access-Token": user["access_token"]}

        # 1. Budgets & Savings Pots
        b_res = self.client.post(
            "/api/v1/individual/budgets/category",
            json={"category": "FOOD", "monthly_limit": 12000.0},
            headers=headers,
        )
        self.assertEqual(b_res.status_code, 200, b_res.text)
        pot_res = self.client.post(
            "/api/v1/individual/budgets/pots",
            json={"name": "Emergency Vault", "target_amount": 100000.0, "current_amount": 15000.0},
            headers=headers,
        )
        self.assertEqual(pot_res.status_code, 200, pot_res.text)
        self.assertEqual(self.client.get("/api/v1/individual/budgets/", headers=headers).status_code, 200)

        # 2. Net Worth & Subscriptions
        nw_item = self.client.post(
            "/api/v1/individual/net-worth/items",
            json={"name": "HDFC Savings", "item_type": "ASSET", "category": "CASH", "amount": 250000.0},
            headers=headers,
        )
        self.assertEqual(nw_item.status_code, 200, nw_item.text)
        self.assertEqual(self.client.get("/api/v1/individual/net-worth/", headers=headers).status_code, 200)

        sub_res = self.client.post(
            "/api/v1/individual/subscriptions/",
            json={
                "name": "Netflix",
                "category": "ENTERTAINMENT",
                "amount": 649.0,
                "billing_cycle": "MONTHLY",
                "next_due_date": (datetime.utcnow() + timedelta(days=5)).isoformat(),
            },
            headers=headers,
        )
        self.assertEqual(sub_res.status_code, 200, sub_res.text)
        self.assertEqual(self.client.get("/api/v1/individual/subscriptions/", headers=headers).status_code, 200)

        # 3. Personalized Age-Based Plan & Simulations
        plan_res = self.client.get("/api/v1/individual/plan/personalized?age=28", headers=headers)
        self.assertEqual(plan_res.status_code, 200, plan_res.text)
        self.assertIn("risk_appetite_score", plan_res.json())

        sim_res = self.client.post(
            "/api/v1/individual/simulations/run",
            json={"monthly_sip": 20000.0, "years": 10, "expected_return_pct": 12.0, "runs": 200},
            headers=headers,
        )
        self.assertEqual(sim_res.status_code, 200, sim_res.text)

        # 4. AI Lab: NLP Parse, LangGraph Multi-Agent, MCP Manifest & Tool Call
        nlp_res = self.client.post(
            "/api/v1/individual/ai-lab/nlp/parse",
            json={"text": "Spent 450 rs on Swiggy dinner via UPI yesterday"},
            headers=headers,
        )
        self.assertEqual(nlp_res.status_code, 200, nlp_res.text)
        self.assertEqual(nlp_res.json()["amount"], 450.0)
        self.assertEqual(nlp_res.json()["category"], "FOOD")

        lg_res = self.client.post(
            "/api/v1/individual/ai-lab/langgraph/run",
            json={"query": "Review my cashflow and portfolio risk", "focus_mode": "FULL"},
            headers=headers,
        )
        self.assertEqual(lg_res.status_code, 200, lg_res.text)
        self.assertGreaterEqual(len(lg_res.json()["execution_trace"]), 4)

        mcp_man = self.client.get("/api/v1/individual/ai-lab/mcp/manifest", headers=headers)
        self.assertEqual(mcp_man.status_code, 200, mcp_man.text)
        self.assertGreaterEqual(len(mcp_man.json()["tools"]), 5)

        mcp_call = self.client.post(
            "/api/v1/individual/ai-lab/mcp/call",
            json={"name": "parse_financial_nlp_command", "arguments": {"text": "Paid 2499 for Airtel WiFi bill"}},
            headers=headers,
        )
        self.assertEqual(mcp_call.status_code, 200, mcp_call.text)

        # 5. MCP Cross-User Authorization Regression Check (Critical)
        victim = self._register_and_login("victim_mcp@example.com", name="Victim")
        cross_mcp = self.client.post(
            "/api/v1/individual/ai-lab/mcp/call",
            json={
                "name": "get_individual_financial_summary",
                "arguments": {"user_email": "victim_mcp@example.com"},
            },
            headers=headers,
        )
        self.assertEqual(cross_mcp.status_code, 403)
        own_mcp = self.client.post(
            "/api/v1/individual/ai-lab/mcp/call",
            json={"name": "get_individual_financial_summary", "arguments": {}},
            headers=headers,
        )
        self.assertEqual(own_mcp.status_code, 200, own_mcp.text)

        # 6. NLP + Feedback-Driven Classifier Integration + Eval Endpoint
        fb_res = self.client.post(
            "/api/v1/individual/expenses/classify/feedback",
            json={"text": "CloudNine Studio", "corrected_category": "BILLS"},
            headers=headers,
        )
        self.assertEqual(fb_res.status_code, 200, fb_res.text)
        nlp_fb = self.client.post(
            "/api/v1/individual/ai-lab/nlp/parse",
            json={"text": "Spent 1800 on CloudNine Studio via UPI"},
            headers=headers,
        )
        self.assertEqual(nlp_fb.status_code, 200, nlp_fb.text)
        self.assertEqual(nlp_fb.json()["category"], "BILLS")

        eval_res = self.client.get("/api/v1/individual/ai-lab/eval", headers=headers)
        self.assertEqual(eval_res.status_code, 200, eval_res.text)
        self.assertEqual(eval_res.json()["amount_accuracy"], 1.0)
        self.assertGreaterEqual(eval_res.json()["category_accuracy"], 0.85)

        # 7. Simulation Profile Hydration from db.profiles / db.retirement_plans
        await self.db.retirement_plans.insert_one({
            "user_id": user["user"]["id"],
            "current_age": 37,
            "retirement_age": 58,
            "current_monthly_income": 150000.0,
            "current_monthly_expenses": 60000.0,
        })
        base_sim = self.client.get("/api/v1/individual/simulations/baseline", headers=headers)
        self.assertEqual(base_sim.status_code, 200, base_sim.text)
        self.assertEqual(base_sim.json()["baseline_params"]["current_age"], 37)
        self.assertEqual(base_sim.json()["baseline_params"]["retirement_age"], 58)

        # 8. LangGraph Business CFO + Financial Twin Integration + ML Monitoring
        org_id = self._create_org(user["access_token"], "Merged Graph Studio")
        self.client.post("/api/v1/twin/links", json={"org_id": org_id}, headers=headers)
        lg_full = self.client.post(
            "/api/v1/individual/ai-lab/langgraph/run",
            json={"query": "Can I withdraw 50000 from my business?", "focus_mode": "FULL", "org_id": org_id},
            headers=headers,
        )
        self.assertEqual(lg_full.status_code, 200, lg_full.text)
        lg_data = lg_full.json()
        self.assertTrue(lg_data["specialist_reports"]["business_cfo"]["available"])
        self.assertTrue(lg_data["specialist_reports"]["financial_twin"]["available"])
        self.assertIn("verdict", lg_data["specialist_reports"]["financial_twin"])

        mon_res = self.client.get(
            f"/api/v1/business/organizations/{org_id}/ml/monitoring",
            headers=headers,
        )
        self.assertEqual(mon_res.status_code, 200, mon_res.text)
        self.assertIn("invoice_delay_model", mon_res.json())

        # 9. Business Budget Planner aggregates approved biz_expenses (not personal expenses)
        from datetime import datetime as _dt
        await self.db.biz_expenses.insert_many([
            {
                "org_id": org_id,
                "date": _dt.utcnow(),
                "category": "MARKETING",
                "amount": 25000.0,
                "approval_status": "APPROVED",
                "description": "Google Ads",
            },
            {
                "org_id": org_id,
                "date": _dt.utcnow(),
                "category": "MARKETING",
                "amount": 9000.0,
                "approval_status": "PENDING_APPROVAL",
                "description": "Unapproved Booth",
            },
        ])
        bb_create = self.client.post(
            f"/api/v1/business/organizations/{org_id}/budgets",
            json={"category": "MARKETING", "amount": 50000.0, "period": "MONTHLY"},
            headers=headers,
        )
        self.assertEqual(bb_create.status_code, 200, bb_create.text)
        self.assertAlmostEqual(bb_create.json()["current_spend"], 25000.0)
        bb_list = self.client.get(
            f"/api/v1/business/organizations/{org_id}/budgets",
            headers=headers,
        )
        self.assertEqual(bb_list.status_code, 200, bb_list.text)
        self.assertAlmostEqual(bb_list.json()[0]["current_spend"], 25000.0)
        self.assertAlmostEqual(bb_list.json()[0]["utilization_pct"], 50.0)
