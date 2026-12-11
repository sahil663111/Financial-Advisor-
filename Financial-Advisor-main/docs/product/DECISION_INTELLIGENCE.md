# Decision Intelligence, ML Architecture & Financial Twin

## 1. Hybrid Deterministic + ML Design Principle
Exact financial calculations (double-entry balancing, ledger running balances, GST splits, PF/ESIC/TDS statutory payroll, tax slabs, and compounding) remain **100% deterministic**. Machine learning and stochastic optimization are used strictly for prediction, anomaly detection, matching, and planning under uncertainty.

## 2. Implemented ML & Simulation Models
| Capability | Algorithm / Method | Module |
|---|---|---|
| Expense Anomaly Detection | Isolation Forest + Robust MAD (with Z-score fallback for <8 samples) | `app/ml/expense_anomaly/detector.py` |
| Expense Categorization | TF-IDF + LogisticRegression + Word-Boundary Rules + User-Correction Feedback | `app/ml/expense_classifier/classifier.py` |
| Business Cashflow Forecasting | Rolling-origin backtesting across Last Value, Recent Median, Theil-Sen, Seasonal Blend, and Gradient Boosting | `app/business/ml/forecasting_service.py` |
| Invoice Payment-Delay Risk | GradientBoostingRegressor + GradientBoostingClassifier with synthetic preview safeguard & real-org training (`>= 20` paid invoices) | `app/ml/invoice_delay/model.py`, `app/business/ml/invoice_delay_service.py` |
| Recurring & Subscription Detection | Normalized merchant cadence clustering + price-hike detection (`>= 5%`) | `app/ml/recurring/detector.py` |
| Bank/Ledger Reconciliation | Amount/date proximity + TF-IDF cosine similarity + approval feedback weights | `app/business/ml/reconciliation_service.py` |
| Personal Goal Simulation & Reverse Planning | 2,000-path Paired Block Bootstrap Monte Carlo + Constrained Discretionary Budget Optimizer | `app/ml/goal_model/simulator.py` |
| Business Stress Testing | Combined revenue/expense/delay/payroll shock simulator with early-warning lead time | `app/business/ml/stress_service.py` |

## 3. Personal–Business Financial Twin (`app/twin/`)
- **Permissioned Linking:** Connects an owner's individual profile and authorized organization via `db.twin_links` (revokable anytime) while keeping accounting books strictly separate.
- **Joint Simulation:** Evaluates safe monthly owner withdrawal limits, hiring affordability, and personal goal impact under correlated business/personal shocks.
- **Financial Evidence Graph:** Traces every metric back to source record counts, receivables, payroll, vendor bills, tax reserves, and ML model metadata.
- **Controlled Action Proposals:** Generates actionable recommendations (`PENDING_APPROVAL`) that require explicit human approval or rejection via `POST /api/v1/twin/proposals/{id}/decide`.

## 4. Unified Agentic Orchestration, LLM Layer & Monitoring
- **Unified Multi-Provider LLM (`app/utils/llm.py`):** Individual AI Advisor, Business AI CFO, Daily Executive Summary Scheduler, and LangGraph synthesizer all route through shared `stream_chat_with_tools` / `generate_text` / `generate_vision_text` abstractions (Gemini, OpenAI-compatible/LM Studio, and OpenRouter via SDK or `httpx` fallback).
- **LangGraph Financial OS Graph (`app/individual/ai_lab/langgraph_advisor.py`):** Supports `CASHFLOW`, `AGE_PLAN`, `SIMULATION`, `BUSINESS` (`business_cfo_agent` connecting cashflow forecast, invoice delay ML, credit risk, and business stress testing), `TWIN` (`financial_twin_agent` invoking joint owner–business simulations), and `ALL` audit routes.
- **Feedback-Driven NLP + ML Pipeline (`app/individual/ai_lab/nlp_engine.py`):** Combines entity extraction (`₹`/`k`/`L`, merchant, payment method, date) with `ExpenseClassifier` (`tfidf-logreg-v2`) trained on per-user correction feedback (`db.expense_classifier_feedback`).
- **Evaluation & ML Monitoring Endpoints:**
  - `GET /api/v1/individual/ai-lab/eval`: Evaluates live NLP entity parsing and classification accuracy across labeled Indian financial utterances.
  - `GET /api/v1/business/organizations/{org_id}/ml/monitoring`: Tracks invoice-delay training coverage/MAE, cashflow forecast model selection/MAE, reconciliation approval rates, and expense-classification feedback volume.
- **MCP Security & Collections Indexing:** `call_mcp_tool` strictly enforces `current_user["email"]` ownership (`403` on cross-user email mismatches), and `app/database.py` creates indexes for `ind_budgets`, `savings_pots`, `ind_subscriptions`, `net_worth_items`, and `simulation_scenarios`.
