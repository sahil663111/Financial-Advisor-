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
