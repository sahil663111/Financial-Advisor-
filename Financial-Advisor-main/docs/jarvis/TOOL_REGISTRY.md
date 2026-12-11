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
