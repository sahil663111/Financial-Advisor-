# End-to-End Security, Correctness & Architecture Audit

## Critical & High-Severity Findings Resolved

1. **Production Database Silent Mock Fallback (`app/database.py`)**
   - **Risk:** If MongoDB Atlas failed to connect in `production`, `connect_to_mongodb()` previously fell back silently to an ephemeral in-memory `AsyncMongoMockClient`.
   - **Fix:** Production environment (`ENVIRONMENT == "production"`) now raises `RuntimeError` on connection or index failure; in-memory mock fallback is strictly scoped to non-production environments.

2. **Session Tracking, Refresh Rotation, Reuse Detection & Throttling (`app/auth/`)**
   - **Risk:** `/auth/refresh` relied only on cookies without rotation, session revocation, or reuse detection; `/login` had no brute-force throttling.
   - **Fix:** Added `auth_sessions` persistence with `sid`-bound JWTs, refresh token SHA-256 hashing and rotation, automatic session revocation on refresh-token reuse, `GET /auth/sessions`, `DELETE /auth/sessions/{session_id}`, `POST /auth/logout-all`, and a 5-attempt/10-minute per-(email, IP) sliding-window login throttle returning HTTP 429.

3. **Business AI Conversation Cross-Tenant IDOR (`app/business/ai/router.py`)**
   - **Risk:** `get_messages` and `send_message` queried `biz_ai_messages` and updated `biz_ai_conversations` by `conversation_id` without checking `org_id == ctx.org_id`.
   - **Fix:** Enforced `ObjectId.is_valid` validation and `{_id, org_id}` ownership verification on both endpoints, plus `org_id` tagging on newly stored messages.

4. **Accrual Revenue Counted as Cash in Cash Flow Statement (`app/business/finance/cashflow_service.py`)**
   - **Risk:** `get_cash_flow()` summed `REVENUE` credits directly, counting unpaid invoices (`DR AR / CR Revenue`) as operating cash inflows.
   - **Fix:** Rewrote `get_cash_flow()` to compute direct cash flows strictly from posted journal entries touching `CASH`/`BANK` accounts, allocating movements by counterpart lines so unpaid invoices stay out of cash flow until payment is recorded.

5. **Accounting Journal Atomicity & Concurrent Double-Voiding (`app/business/accounting/journal_service.py`)**
   - **Risk:** Journal creation and voiding updated balances in a loop without transaction wrapping, compensating rollback, or atomic state claiming, risking partial updates or double-reversal on concurrent void requests.
   - **Fix:** Wrapped `create_journal_entry` and `void_journal_entry` in MongoDB multi-document transactions when supported, with automatic compensating rollback on standalone/mock stores, atomic `find_one_and_update` status claiming on voiding, and atomic `counters` sequence generation.

6. **Payroll Totals Key Mismatch & Silent Journal Failures (`app/business/payroll/payroll_service.py`)**
   - **Risk:** `run_payroll()` looked up `"gross"` instead of `"gross_salary"` in `compute_salary_summary()`, leaving `totals["gross"] == 0.0`, while `_post_payroll_journal()` omitted `professional_tax` and `other_deductions` and swallowed exceptions.
   - **Fix:** Populated `totals["gross"]` from `gross_salary`, included `professional_tax` and `other_deductions` in statutory credits so debits == credits exactly, and surfaced journal errors when COA exists.

7. **Invoice GST Split Rounding & Cancellation Safety (`app/business/sales/invoice_service.py`)**
   - **Risk:** `cgst` and `sgst` were both rounded independently (`round(gst_amt / 2, 2)`), creating ₹0.01 discrepancies on odd-paisa totals, and paid invoices could be cancelled.
   - **Fix:** Computed `sgst = round(gst_amt - cgst, 2)` and blocked cancellation of invoices with recorded payments.

8. **Credit Risk & Health Score Null Runway Crash & Metric Key Bug (`app/business/ml/`)**
   - **Risk:** `calculate_credit_risk()` threw `TypeError` when `runway_months` was `None` (zero net burn); `calculate_health_score()` queried `"net_profit_margin"` instead of `"net_margin"`.
   - **Fix:** Handled `runway is None` safely across both services and corrected the `"net_margin"` lookup.

9. **Frontend TypeScript & Build Blockers (`frontend/`)**
   - **Fix:** Resolved all 6 TypeScript errors across `employees`, `expenses`, `gst`, `health`, and `tax` pages, removed blocking Google Fonts network fetch from `layout.tsx`, and updated `src/lib/api.ts` to omit `Content-Type: application/json` on bodyless GET requests and support automatic token refresh on 401.

10. **MCP Cross-User Authorization, Unified LLM & Simulation Profile (`app/individual/ai_lab/`, `app/utils/llm.py`, `app/individual/simulations/router.py`)**
    - **Fix:** Enforced caller identity on `/api/v1/individual/ai-lab/mcp/call` (returns HTTP 403 if a non-matching `user_email` is passed), routed Individual AI Advisor, Business AI CFO, Business AI Scheduler, and LangGraph through `app/utils/llm.py`, integrated `nlp_engine.py` with feedback-trained `ExpenseClassifier`, added `business_cfo_agent` and `financial_twin_agent` to LangGraph, fixed `simulations/router.py` profile lookup (`db.profiles` + `db.retirement_plans`), added missing indexes in `database.py`, and declared all AI dependencies in `backend/requirements.txt`.

11. **Clean Native AI Dependency Verification, Zero-Default Simulations, RBAC Agent Guardrails & Drift Monitoring**
    - **Fix:** Resolved `requirements.txt` compatibility pins (`fastapi>=0.115.0,<1.0.0`, `pydantic[email]>=2.10.0,<3.0.0`, `httpx>=0.27.2`) and verified clean install (`pip check` 0 errors) of native `openai`, `langchain`, `langchain-openai`, `langgraph`, `mcp`, `spacy`, `pytest`, and `locust` in `D:\fa_clean_venv`.
    - **Fix:** Removed silent artificial simulation defaults (`120000`/`55000`/`1200000`/`10000`) from `simulations/router.py`, returning actual `0` values + explicit `data_status` (`missing_profile_fields` and `assumptions_applied`) with a UI completeness warning banner.
    - **Fix:** Hardened `langgraph_advisor.py` to enforce `ROLE_PERMISSIONS` (`access_ai_cfo`) and reject invalid/unauthorized explicit `org_id`s without falling back to another organization; extracted natural-language withdrawal/hire/horizon/revenue-shock parameters into `simulate_financial_twin`; added `MCP_AUTHORIZED_USER_EMAIL` identity scoping in `app/mcp_server.py`.
    - **Fix:** Made `load_synthetic_artifact()` resilient to `scikit-learn` pickle schema mismatches, added statistical data/concept drift & model lifecycle tracking in `app/business/ml/monitoring.py`, added the 660-case independent NLP benchmark (`eval_nlp_500.py` + `GET /ai-lab/eval?extended=true`), Locust load tests (`locustfile.py`), and `.github/workflows/ci.yml`.

## Remaining Production Considerations
- **Live External Providers & Real Datasets:** Live Gemini/OpenAI/OpenRouter generation (`LLM_API_KEY`) and Yahoo Finance market-data calls require runtime credentials and network access; invoice payment-delay and drift detectors remain demonstrated on synthetic data until an organization trains on `>= 20` real paid invoices.
- **Standalone Stdio MCP Multi-User Scope:** Standalone `python -m app.mcp_server` runs as a local process; set `MCP_AUTHORIZED_USER_EMAIL` when connecting local AI desktop clients so tool calls are bound to a single user account.
- **Full Browser E2E Deployment:** Production cloud deployment and live browser E2E testing against a hosted environment remain deployment-stage steps; backend API + ASGI load tests, unit/integration suites (`40/40 pytest`), ESLint (`5` modified/new pages), `tsc --noEmit`, and `next build` (`50/50` routes) passed locally.
- **Legacy Frontend Lint Debt:** Pre-existing pages outside the modified/new files still contain pre-existing `@typescript-eslint/no-explicit-any` findings; `ai-lab`, `security`, `twin`, `simulations`, and `layout.tsx` pass ESLint with 0 errors and 0 warnings.
