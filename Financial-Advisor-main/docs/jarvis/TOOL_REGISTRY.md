# JARVIS — Typed Tool Registry Specification

All JARVIS tools are registered in `backend/app/jarvis/tools/registry.py` with `extra="forbid"` Pydantic input validation.

| Tool Name | Category | Risk Class | Default Policy | Auth / RBAC Requirement | Domain Service Delegated |
|---|---|---|---|---|---|
| `ui.navigate` | `ui` | `UI_ONLY` | `AUTO` | Authenticated user | `ROUTE_MAP` allowlist -> frontend router |
| `ui.set_filter` | `ui` | `UI_ONLY` | `AUTO` | Authenticated user | Active `PageAdapter.applyFilter` |
| `ui.set_date_range` | `ui` | `UI_ONLY` | `AUTO` | Authenticated user | `resolve_date_preset` -> UI adapter |
| `ui.open_modal` | `ui` | `UI_ONLY` | `AUTO` | Authenticated user | Registered modal IDs only |
| `ui.fill_form` | `ui` | `UI_ONLY` | `AUTO` | Authenticated user | Pre-fill only (no auto-submit) |
| `ui.show_chart` | `ui` | `UI_ONLY` | `AUTO` | Authenticated user | Recharts Bar/Line payload |
| `ui.highlight` | `ui` | `UI_ONLY` | `AUTO` | Authenticated user | Accessible target highlight (`requires_frontend_ack`) |
| `ui.disarm_mic` | `ui` | `UI_ONLY` | `AUTO` | Authenticated user | Disarms standby mic tracks & listeners |
| `system.capabilities_summary` | `system` | `READ` | `AUTO` | Authenticated user | Live `build_capabilities_manifest` inspection |
| `preference.update` | `system` | `ROUTINE_MUTATION` | `AUTO` | Authenticated user | Updates communication tone/verbosity/name |
| `ui.set_theme` | `ui` | `UI_ONLY` | `AUTO` | Authenticated user | `ThemeContext` |
| `ui.set_privacy` | `ui` | `UI_ONLY` | `AUTO` | Authenticated user | `ThemeContext.togglePrivacyMode` |
| `ui.refresh` | `ui` | `UI_ONLY` | `AUTO` | Authenticated user | Active `PageAdapter.refresh` |
| `ui.close_overlay` | `ui` | `UI_ONLY` | `AUTO` | Authenticated user | Overlay minimize/standby |
| `expense.summary` | `personal_finance` | `READ` | `AUTO` | `user_id` from JWT | `db.expenses` scoped query |
| `expense.compare_monthly` | `personal_finance` | `READ` | `AUTO` | `user_id` from JWT | Deterministic period comparison + chart |
| `budget.list` | `budgets` | `READ` | `AUTO` | `user_id` from JWT | `budgets.router.get_budgets_and_pots` |
| `subscription.list` | `subscriptions` | `READ` | `AUTO` | `user_id` from JWT | `subscriptions.router.list_subscriptions` |
| `goal.list` | `goals` | `READ` | `AUTO` | `user_id` from JWT | `goals.router.list_goals` |
| `goal.reverse_plan` | `goals` | `READ` | `AUTO` | `user_id` from JWT | `goals.router.reverse_plan_goal` |
| `simulation.fire` | `simulations` | `READ` | `AUTO` | `user_id` from JWT | `simulations.router.get_simulation_baseline` |
| `expense.commit_create` | `personal_finance` | `ROUTINE_MUTATION` | `APPROVAL_REQUIRED` | JWT + Approval Gateway | `expenses.router.create_expense` |
| `budget.commit_upsert` | `budgets` | `ROUTINE_MUTATION` | `APPROVAL_REQUIRED` | JWT + Approval Gateway | `budgets.router.upsert_category_budget` |
| `pot.commit_create` | `budgets` | `ROUTINE_MUTATION` | `APPROVAL_REQUIRED` | JWT + Approval Gateway | `budgets.router.create_savings_pot` |
| `subscription.commit_mark_paid` | `subscriptions` | `SENSITIVE_MUTATION` | `APPROVAL_REQUIRED` | JWT + Approval Gateway | `subscriptions.router.mark_subscription_paid` |
| `goal.commit_create` | `goals` | `ROUTINE_MUTATION` | `APPROVAL_REQUIRED` | JWT + Approval Gateway | `goals.router.create_goal` |
| `business.summary` | `business_cfo` | `READ` | `AUTO` | Org membership + `read` | `business.ai.tools.tool_get_financial_summary` |
| `business.forecast` | `business_ml` | `READ` | `AUTO` | Org + `view_statements` | `forecasting_service.generate_cashflow_forecast` |
| `business.invoice_delays` | `business_ml` | `READ` | `AUTO` | Org + `read` | `invoice_delay_service.predict_open_invoices` |
| `business.anomalies` | `business_ml` | `READ` | `AUTO` | Org + `read` | `anomaly_service.detect_expense_anomalies` |
| `business.ml_monitoring` | `business_ml` | `READ` | `AUTO` | Org + `access_ai_cfo` | `monitoring.get_ml_monitoring_summary` |
| `business.stress_test` | `business_ml` | `READ` | `AUTO` | Org + `access_ai_cfo` | `stress_service.run_business_stress_test` |
| `twin.simulate` | `financial_twin` | `READ` | `AUTO` | Org + `access_ai_cfo` + `twin_links` | `twin.service.simulate_financial_twin` (`create_proposals=False`) |
| `report.monthly_review` | `reporting` | `READ` | `AUTO` | Org + `view_statements` | `statements_service`, `cashflow_service`, ML |
| `report.export` | `reporting` | `READ` | `AUTO` | Org + `export` | Business statement export endpoints |
| `agent.delegate_specialist` | `orchestration` | `READ` | `AUTO` | JWT + per-node RBAC | `langgraph_advisor.run_langgraph_advisor` |
| `alert.list` | `alerts` | `READ` | `AUTO` | `user_id` from JWT | `db.jarvis_alert_rules` |
| `alert.commit_create` | `alerts` | `ROUTINE_MUTATION` | `APPROVAL_REQUIRED` | JWT + Approval + Org read | `jarvis.alerts.create_alert_rule` |
| `desktop.open_app` | `desktop_companion` | `ROUTINE_MUTATION` | `AUTO` | Paired device + allowlist | `calculator` / `notepad` / `financial_os_browser` |
| `income.summary` | `personal_finance` | `READ` | `AUTO` | `user_id` from JWT | `individual.income.router.get_income_summary` |
| `income.commit_create` | `personal_finance` | `ROUTINE_MUTATION` | `APPROVAL_REQUIRED` | JWT + Approval Gateway | `individual.income.router.create_income` |
| `net_worth.summary` | `personal_finance` | `READ` | `AUTO` | `user_id` from JWT | `individual.net_worth.router.get_net_worth_overview` |
| `investment.portfolio_summary` | `personal_finance` | `READ` | `AUTO` | `user_id` from JWT | `individual.investments.router.get_portfolio` |
| `investment.commit_create` | `personal_finance` | `ROUTINE_MUTATION` | `APPROVAL_REQUIRED` | JWT + Approval Gateway | `individual.investments.router.add_holding` |
| `tax.estimate` | `tax` | `READ` | `AUTO` | `user_id` from JWT | `individual.tax.router.calculate_tax` |
| `credit.health_check` | `personal_finance` | `READ` | `AUTO` | `user_id` from JWT | `credit.router.get_credit_profile` + `financial_health` |
| `subscription.detect_recurring` | `subscriptions` | `READ` | `AUTO` | `user_id` from JWT | `ml.recurring.detector.detect_recurring_expenses` |
| `subscription.commit_create` | `subscriptions` | `ROUTINE_MUTATION` | `APPROVAL_REQUIRED` | JWT + Approval Gateway | `subscriptions.router.create_subscription` |
| `plan.personalized_advice` | `planning` | `READ` | `AUTO` | `user_id` from JWT | `recommendations.planner.generate_personalized_plan` |
| `calculator.sip_and_loan` | `planning` | `READ` | `AUTO` | Authenticated user | Deterministic SIP / Goal-SIP / EMI prepayment engine |
| `emergency_fund.check` | `planning` | `READ` | `AUTO` | `user_id` from JWT | Liquid net worth vs essential expenses coverage |
| `business.invoices_list` | `business_cfo` | `READ` | `AUTO` | Org + `read` | `sales.invoice_service.list_invoices` + `receivables_service` |
| `business.commit_create_invoice` | `business_cfo` | `SENSITIVE_MUTATION` | `APPROVAL_REQUIRED` | Org + `create` + Approval | `sales.invoice_service.create_invoice` (auto-journaled) |
| `business.gst_summary` | `business_cfo` | `READ` | `AUTO` | Org + `view_statements` | `finance.gst_service.get_gst_summary` + compliance |
| `business.health_and_credit` | `business_ml` | `READ` | `AUTO` | Org + `access_ai_cfo` | `finance.health_service` + `ml.credit_risk_service` |
| `business.trial_balance` | `business_cfo` | `READ` | `AUTO` | Org + `view_statements` | `accounting.trial_balance_service.get_trial_balance` |
| `business.reconcile_suggest` | `business_ml` | `READ` | `AUTO` | Org + `read` | `ml.reconciliation_service.suggest_reconciliation_matches` |
| `business.payroll_summary` | `business_cfo` | `READ` | `AUTO` | Org + `view_statements` | `payroll.payroll_service.list_payroll_runs` |
| `budget.ml_forecast` | `budgets` | `READ` | `AUTO` | `user_id` from JWT | `ml.budget_forecaster.BudgetOverrunForecaster` |
| `investment.ml_risk` | `personal_finance` | `READ` | `AUTO` | `user_id` from JWT | `ml.portfolio_risk.analyze_portfolio_risk` |
| `business.customer_segments` | `business_ml` | `READ` | `AUTO` | Org + `read` | `business.ml.customer_segmentation.segment_customers` |
| `business.duplicate_scan` | `business_ml` | `READ` | `AUTO` | Org + `read` | `ml.duplicate_detector.detect_duplicate_records` |
