"""
JARVIS Hybrid Planner: Fast-Path Deterministic Intent/Entity Planner
+ Multi-Turn Reference Resolution + Optional Structured LLM Planner.

All tool names and arguments emitted by the planner are validated strictly
against `TOOL_REGISTRY` Pydantic schemas (`extra="forbid"`).
"""
from datetime import datetime
import json
import re
from typing import Any, Optional

from app.config import settings
from app.individual.ai_lab.langgraph_advisor import _extract_twin_query_params
from app.individual.ai_lab.nlp_engine import parse_financial_text, _extract_amount
from app.jarvis.schemas import ExecutionPlan, FrontendContextEnvelope, PlannedStep
from app.jarvis.tools.registry import ROUTE_MAP, get_tool, resolve_date_preset
from app.models.expense import ExpenseCategory
from app.utils.llm import generate_text, strip_json_fences


_WAKE_PREFIX_RE = re.compile(r"^(?:hey\s+jarvis|ok\s+jarvis|jarvis)[,\s:!-]*", re.I)

_WORD_NUMBERS = {
    "one": 1.0, "two": 2.0, "three": 3.0, "four": 4.0, "five": 5.0,
    "six": 6.0, "seven": 7.0, "eight": 8.0, "nine": 9.0, "ten": 10.0,
    "eleven": 11.0, "twelve": 12.0,
}

_PAGE_KEYWORDS: list[tuple[tuple[str, ...], str]] = [
    (("expense analytics", "spending analytics"), "expense_analytics"),
    (("expense dashboard", "expenses", "expense page", "spending"), "expenses"),
    (("individual dashboard", "personal dashboard", "my dashboard", "dashboard"), "individual_dashboard"),
    (("budgets", "budget page", "savings pot", "pots"), "budgets"),
    (("subscriptions", "recurring bills", "bills"), "subscriptions"),
    (("net worth", "debt"), "net_worth"),
    (("portfolio", "investments", "stocks", "mutual funds"), "portfolio"),
    (("goals", "goal page"), "goals"),
    (("retirement",), "retirement"),
    (("personalized plan", "age plan", "glide path"), "personalized_plan"),
    (("simulations", "fire lab", "stress lab", "monte carlo"), "simulations"),
    (("calculators", "sip calculator", "emi calculator"), "calculators"),
    (("credit", "cibil"), "credit"),
    (("tax planner", "tax page"), "tax"),
    (("financial health", "health score"), "financial_health"),
    (("financial twin", "twin page"), "twin"),
    (("ai lab", "3d lab", "mcp"), "ai_lab"),
    (("ai advisor",), "ai_advisor"),
    (("security", "sessions"), "security"),
    (("business dashboard", "company dashboard"), "business_dashboard"),
    (("business invoices", "invoices", "receivables"), "business_invoices"),
    (("business expenses",), "business_expenses"),
    (("business reports", "financial reports", "p&l", "balance sheet"), "business_reports"),
    (("ml intelligence", "business intelligence", "anomalies", "forecasting"), "business_intelligence"),
    (("business cashflow", "cash flow"), "business_cashflow"),
    (("payroll",), "business_payroll"),
    (("ai cfo",), "business_ai_cfo"),
    (("accounting", "ledger", "journal"), "business_accounting"),
]

_CAT_ALIASES = {
    "food": "FOOD", "dining": "FOOD", "dinner": "FOOD", "lunch": "FOOD", "groceries": "FOOD",
    "travel": "TRAVEL", "cab": "TRAVEL", "uber": "TRAVEL", "ola": "TRAVEL", "flight": "TRAVEL",
    "shopping": "SHOPPING", "clothes": "SHOPPING", "amazon": "SHOPPING",
    "bills": "BILLS", "utilities": "BILLS", "electricity": "BILLS", "internet": "BILLS",
    "rent": "RENT", "emi": "EMI", "loan": "EMI",
    "medical": "MEDICAL", "health": "MEDICAL", "doctor": "MEDICAL", "medicine": "MEDICAL",
    "education": "EDUCATION", "course": "EDUCATION", "tuition": "EDUCATION",
    "entertainment": "ENTERTAINMENT", "movie": "ENTERTAINMENT",
    "investment": "INVESTMENT", "sip": "INVESTMENT",
}


def strip_wake_prefix(text: str) -> str:
    cleaned = _WAKE_PREFIX_RE.sub("", (text or "").strip()).strip()
    return cleaned or (text or "").strip()


def _detect_category(q_lower: str) -> Optional[str]:
    for alias, cat in _CAT_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", q_lower):
            return cat
    for cat in ExpenseCategory:
        if re.search(rf"\b{cat.value.lower()}\b", q_lower):
            return cat.value
    return None


def _detect_date_preset(q_lower: str) -> Optional[str]:
    if "last month" in q_lower or "previous month" in q_lower:
        return "last_month"
    if "this month" in q_lower or "current month" in q_lower:
        return "this_month"
    if "last 7 days" in q_lower or "this week" in q_lower or "past week" in q_lower:
        return "last_7_days"
    if "today" in q_lower:
        return "today"
    if "this year" in q_lower or "financial year" in q_lower or "fy" in q_lower:
        return "fy_to_date"
    return None


def _extract_number_or_word(text: str) -> Optional[float]:
    amt, _ = _extract_amount(text)
    if amt is not None:
        return float(amt)
    lower = text.lower()
    for word, val in _WORD_NUMBERS.items():
        if re.search(rf"\b{word}\b", lower):
            return val
    return None


def build_deterministic_plan(
    *,
    raw_text: str,
    context: FrontendContextEnvelope,
    thread_context: dict[str, Any],
    feedback_rows: list[dict] | None = None,
) -> Optional[ExecutionPlan]:
    text = strip_wake_prefix(raw_text)
    q = text.lower().strip()
    turn_state = thread_context.get("turn_state") or {}

    # 1. Conversational sleep / stop / close
    if re.fullmatch(r"(?:go to sleep|sleep|standby|close|minimize|dismiss|stop listening|shut down)", q):
        return ExecutionPlan(
            intent="control_standby",
            steps=[PlannedStep(step_id="s1", tool="ui.close_overlay", arguments={}, rationale="Return JARVIS to standby.")],
        )

    # 2. Privacy & Theme UI controls
    if "privacy" in q and any(w in q for w in ("on", "enable", "hide", "blur", "mask", "off", "disable", "show")):
        enable = not any(w in q for w in ("off", "disable", "unhide", "unmask"))
        return ExecutionPlan(
            intent="ui_privacy",
            steps=[PlannedStep(step_id="s1", tool="ui.set_privacy", arguments={"enabled": enable}, rationale="Toggle privacy blur.")],
        )

    if any(w in q for w in ("dark mode", "light mode", "theme")):
        mode = "dark" if "dark" in q else ("light" if "light" in q else None)
        args: dict[str, Any] = {}
        if mode:
            args["mode"] = mode
        for acc in ("indigo", "emerald", "amber", "rose", "cyan", "violet", "blue", "slate"):
            if acc in q:
                args["accent"] = acc
                break
        if args:
            return ExecutionPlan(
                intent="ui_theme",
                steps=[PlannedStep(step_id="s1", tool="ui.set_theme", arguments=args, rationale="Adjust UI theme.")],
            )

    # 3. Conversational correction to previous pending proposal ("Actually, make it ₹550")
    if re.search(r"^(?:actually|wait|sorry|no|change|make|update)\b", q) and turn_state.get("pending_proposal"):
        prop = turn_state["pending_proposal"]
        new_amt, _ = _extract_amount(text)
        new_cat = _detect_category(q)
        if new_amt is not None or new_cat is not None:
            updated_args = dict(prop.get("arguments") or {})
            if prop.get("tool_name") == "expense.commit_create":
                if new_amt is not None:
                    updated_args["amount"] = float(new_amt)
                if new_cat:
                    updated_args["category"] = new_cat
            elif prop.get("tool_name") == "budget.commit_upsert":
                if new_amt is not None:
                    updated_args["monthly_limit"] = float(new_amt)
                if new_cat:
                    updated_args["category"] = new_cat
            elif prop.get("tool_name") == "goal.commit_create" and new_amt is not None:
                updated_args["target_amount"] = float(new_amt)
            return ExecutionPlan(
                intent="correct_pending_proposal",
                steps=[
                    PlannedStep(
                        step_id="s1",
                        tool=prop["tool_name"],
                        arguments=updated_args,
                        rationale="Revise pending proposal and invalidate prior digest.",
                    )
                ],
            )

    # 4. Desktop companion commands (explicit allowlist only)
    if any(k in q for k in ("on my pc", "on desktop", "calculator", "notepad")):
        if "calculator" in q:
            return ExecutionPlan(
                intent="desktop_open_app",
                steps=[PlannedStep(step_id="s1", tool="desktop.open_app", arguments={"app_id": "calculator"}, rationale="Open Calculator via paired companion.")],
            )
        if "notepad" in q:
            return ExecutionPlan(
                intent="desktop_open_app",
                steps=[PlannedStep(step_id="s1", tool="desktop.open_app", arguments={"app_id": "notepad"}, rationale="Open Notepad via paired companion.")],
            )

    # 5. Proactive alert rule creation ("Tell me if my cash runway drops below two months")
    if any(k in q for k in ("tell me if", "alert me", "notify me", "warn me", "create alert")):
        thresh = _extract_number_or_word(text)
        if "runway" in q:
            if thresh is None:
                return ExecutionPlan(
                    intent="create_alert",
                    clarification_needed=True,
                    clarification_question="Below how many months of cash runway should I alert you?",
                )
            return ExecutionPlan(
                intent="create_alert",
                steps=[
                    PlannedStep(
                        step_id="s1",
                        tool="alert.commit_create",
                        arguments={
                            "name": f"Cash runway below {thresh:g} month(s)",
                            "condition_type": "LOW_CASH_RUNWAY",
                            "threshold": thresh,
                            "org_id": context.active_org_id,
                            "evaluation_interval_minutes": 60,
                        },
                        rationale="Create persistent low-runway monitor.",
                    )
                ],
            )
        if "budget" in q:
            pct = thresh if thresh is not None else 85.0
            return ExecutionPlan(
                intent="create_alert",
                steps=[
                    PlannedStep(
                        step_id="s1",
                        tool="alert.commit_create",
                        arguments={
                            "name": f"Budget utilization >= {pct:g}%",
                            "condition_type": "BUDGET_UTILIZATION",
                            "threshold": pct,
                            "evaluation_interval_minutes": 60,
                        },
                        rationale="Create persistent budget threshold alert.",
                    )
                ],
            )
        if "invoice" in q or "receivable" in q:
            amt = thresh if thresh is not None else 25000.0
            return ExecutionPlan(
                intent="create_alert",
                steps=[
                    PlannedStep(
                        step_id="s1",
                        tool="alert.commit_create",
                        arguments={
                            "name": f"High-risk receivables >= ₹{amt:,.0f}",
                            "condition_type": "INVOICE_DELAY_RISK",
                            "threshold": amt,
                            "org_id": context.active_org_id,
                            "evaluation_interval_minutes": 120,
                        },
                        rationale="Create invoice delay risk alert.",
                    )
                ],
            )

    # 6. Financial Twin Simulation ("Can I withdraw ₹40k for 6 months if sales fall 15%?")
    _is_explicit_nav = bool(re.search(r"\b(?:open|go\s+to|navigate(?:\s+to)?|take\s+me\s+to|switch\s+to)\b", q))
    if not _is_explicit_nav and (
        any(k in q for k in ("withdraw", "owner draw", "twin", "hire", "sales fall", "revenue drop"))
        or re.search(r"\bdraw\b", q)
    ):
        org_hint = context.active_org_id or turn_state.get("last_org_id") or "pending"
        twin_req = _extract_twin_query_params(text, org_hint)
        return ExecutionPlan(
            intent="simulate_financial_twin",
            steps=[
                PlannedStep(
                    step_id="s1",
                    tool="twin.simulate",
                    arguments={
                        "org_id": context.active_org_id or turn_state.get("last_org_id"),
                        "proposed_owner_withdrawal_monthly": twin_req.proposed_owner_withdrawal_monthly,
                        "proposed_new_hire_monthly": twin_req.proposed_new_hire_monthly,
                        "revenue_shock_pct": twin_req.revenue_shock_pct,
                        "invoice_delay_extra_days": twin_req.invoice_delay_extra_days,
                        "horizon_months": twin_req.horizon_months,
                    },
                    rationale="Run permissioned Personal-Business Financial Twin simulation.",
                )
            ],
        )

    # 7. Business invoices / ML / CFO / Reports
    if any(k in q for k in ("high-risk invoice", "high risk invoice", "overdue invoice", "invoice delay", "invoices risk")):
        return ExecutionPlan(
            intent="business_invoice_delays",
            steps=[
                PlannedStep(
                    step_id="s1",
                    tool="business.invoice_delays",
                    arguments={"org_id": context.active_org_id or turn_state.get("last_org_id")},
                    rationale="Run invoice payment-delay risk assessment.",
                )
            ],
        )

    if any(k in q for k in ("monthly business review", "business review", "executive summary", "financial review")):
        return ExecutionPlan(
            intent="monthly_business_review",
            steps=[
                PlannedStep(
                    step_id="s1",
                    tool="report.monthly_review",
                    arguments={"org_id": context.active_org_id or turn_state.get("last_org_id")},
                    rationale="Gather P&L, cashflow, AR delay risk, and stress test metrics.",
                ),
                PlannedStep(
                    step_id="s2",
                    tool="agent.delegate_specialist",
                    arguments={
                        "query": text,
                        "focus_mode": "BUSINESS",
                        "org_id": context.active_org_id or turn_state.get("last_org_id"),
                    },
                    depends_on=["s1"],
                    rationale="Synthesize multi-agent CFO review.",
                ),
            ],
        )

    if any(k in q for k in ("download", "export")) and any(k in q for k in ("report", "p&l", "profit", "balance sheet", "trial balance", "cashflow", "cash flow")):
        rtype = "profit-loss"
        if "balance sheet" in q:
            rtype = "balance-sheet"
        elif "trial balance" in q:
            rtype = "trial-balance"
        elif "cash" in q:
            rtype = "cashflow"
        fmt = "csv" if "csv" in q else ("excel" if ("excel" in q or "xlsx" in q) else "pdf")
        return ExecutionPlan(
            intent="download_report",
            steps=[
                PlannedStep(
                    step_id="s1",
                    tool="report.export",
                    arguments={"report_type": rtype, "format": fmt, "org_id": context.active_org_id or turn_state.get("last_org_id")},
                    rationale="Export authorized business statement.",
                )
            ],
        )

    if any(k in q for k in ("ml drift", "ml monitoring", "model monitoring", "model health")):
        return ExecutionPlan(
            intent="business_ml_monitoring",
            steps=[
                PlannedStep(
                    step_id="s1",
                    tool="business.ml_monitoring",
                    arguments={"org_id": context.active_org_id or turn_state.get("last_org_id")},
                    rationale="Inspect ML model health and drift status.",
                )
            ],
        )

    # 8. Contextual spike question ("What is this spike?")
    if "spike" in q:
        cat_hint = context.selected_values.get("category") or context.filters.get("category")
        return ExecutionPlan(
            intent="explain_spike",
            steps=[
                PlannedStep(
                    step_id="s1",
                    tool="expense.summary",
                    arguments={"category": cat_hint, "period_label": "this_month"},
                    rationale="Inspect top recent spending records behind the highlighted period.",
                )
            ],
        )

    # 9. Monthly spending comparison ("Compare it with last month", "Compare monthly spending")
    if "compare" in q and (
        "spend" in q or "expense" in q or "month" in q or turn_state.get("last_domain") == "expenses"
    ):
        cat = _detect_category(q) or turn_state.get("last_category")
        return ExecutionPlan(
            intent="compare_monthly_spending",
            steps=[
                PlannedStep(
                    step_id="s1",
                    tool="expense.compare_monthly",
                    arguments={"period_a": "this_month", "period_b": "last_month", "category": cat},
                    rationale="Compare spending across last month vs this month and render chart.",
                )
            ],
        )

    # 10. Budget creation ("Create a food budget of ₹5,000")
    if "budget" in q and any(v in q for v in ("create", "set", "add", "update", "make")):
        amt, _ = _extract_amount(text)
        cat = _detect_category(q)
        if amt is None or amt <= 0:
            return ExecutionPlan(
                intent="create_budget",
                clarification_needed=True,
                clarification_question="What monthly ₹ limit should I propose for that budget?",
            )
        if not cat:
            return ExecutionPlan(
                intent="create_budget",
                clarification_needed=True,
                clarification_question=f"Which expense category (e.g. FOOD, TRAVEL, SHOPPING) should this ₹{amt:,.0f} budget apply to?",
            )
        return ExecutionPlan(
            intent="create_budget",
            steps=[
                PlannedStep(
                    step_id="s1",
                    tool="budget.commit_upsert",
                    arguments={"category": cat, "monthly_limit": float(amt), "alert_threshold_pct": 80.0},
                    rationale="Propose category monthly budget for confirmation.",
                )
            ],
        )

    # 11. Savings pot / Goal creation
    if any(k in q for k in ("savings pot", "create pot", "new pot")) and any(v in q for v in ("create", "add", "make")):
        amt, _ = _extract_amount(text)
        if amt is None or amt <= 0:
            return ExecutionPlan(
                intent="create_pot",
                clarification_needed=True,
                clarification_question="What target ₹ amount should the savings pot have?",
            )
        return ExecutionPlan(
            intent="create_pot",
            steps=[
                PlannedStep(
                    step_id="s1",
                    tool="pot.commit_create",
                    arguments={"name": text[:40].strip(), "target_amount": float(amt), "current_amount": 0.0},
                    rationale="Propose savings pot creation.",
                )
            ],
        )

    if any(k in q for k in ("create goal", "add goal", "new goal", "save for")):
        amt, _ = _extract_amount(text)
        if amt is None or amt <= 0:
            return ExecutionPlan(
                intent="create_goal",
                clarification_needed=True,
                clarification_question="What target ₹ amount should I set for this financial goal?",
            )
        return ExecutionPlan(
            intent="create_goal",
            steps=[
                PlannedStep(
                    step_id="s1",
                    tool="goal.commit_create",
                    arguments={"name": text[:60].strip(), "target_amount": float(amt), "target_months": 24, "monthly_contribution": round(float(amt) / 24, 0)},
                    rationale="Propose financial goal creation.",
                )
            ],
        )

    # 12. Expense creation ("Add ₹450 for dinner at Swiggy yesterday using UPI")
    if any(v in q for v in ("add ", "log ", "record ", "spent ", "paid ")) and not any(k in q for k in ("open ", "show ", "navigate", "go to", "filter")):
        parsed = parse_financial_text(text, feedback_rows=feedback_rows)
        if parsed.get("intent") == "LOG_EXPENSE":
            if parsed.get("amount") is None or parsed["amount"] <= 0:
                return ExecutionPlan(
                    intent="record_expense",
                    clarification_needed=True,
                    clarification_question="How much was the ₹ expense you want to record?",
                )
            return ExecutionPlan(
                intent="record_expense",
                steps=[
                    PlannedStep(
                        step_id="s1",
                        tool="expense.commit_create",
                        arguments={
                            "amount": float(parsed["amount"]),
                            "category": parsed["category"],
                            "description": parsed["description"][:200],
                            "date": parsed["date"][:10],
                            "payment_method": parsed.get("payment_method", "UPI"),
                            "merchant": parsed.get("merchant") if parsed.get("merchant") != "General" else None,
                        },
                        rationale="Stage validated expense proposal for explicit user approval.",
                    )
                ],
            )

    # 13. Spending query ("How much did I spend?")
    if any(k in q for k in ("how much did i spend", "total spend", "my spending", "my expenses summary")):
        preset = _detect_date_preset(q) or "this_month"
        cat = _detect_category(q)
        return ExecutionPlan(
            intent="query_expenses",
            steps=[
                PlannedStep(
                    step_id="s1",
                    tool="expense.summary",
                    arguments={"period_label": preset, "category": cat},
                    rationale="Retrieve real spending totals for period.",
                )
            ],
        )

    # 14. Multi-step Navigation + Date/Category Filter ("Open expenses and show only food from last month")
    target_page = None
    for kws, pkey in _PAGE_KEYWORDS:
        if any(kw in q for kw in kws):
            target_page = pkey
            break

    has_nav_or_filter_verb = any(
        k in q for k in ("open ", "go to ", "navigate", "take me to", "switch to", "show only", "filter")
    )
    if (target_page and has_nav_or_filter_verb) or any(k in q for k in ("open ", "go to ", "navigate ", "show only", "filter")):
        cat = _detect_category(q)
        preset = _detect_date_preset(q)
        steps: list[PlannedStep] = []

        if target_page:
            q_params: dict[str, str] = {}
            if cat:
                q_params["category"] = cat
            if preset:
                s, e, _ = resolve_date_preset(preset, None, None)
                q_params["start_date"] = s.strftime("%Y-%m-%d")
                q_params["end_date"] = e.strftime("%Y-%m-%d")
            steps.append(
                PlannedStep(
                    step_id="s1",
                    tool="ui.navigate",
                    arguments={"page_key": target_page, "query_params": q_params},
                    rationale=f"Navigate to {ROUTE_MAP[target_page]}.",
                )
            )

        if preset:
            steps.append(
                PlannedStep(
                    step_id=f"s{len(steps) + 1}",
                    tool="ui.set_date_range",
                    arguments={"preset": preset},
                    depends_on=[steps[-1].step_id] if steps else [],
                    rationale=f"Apply {preset} date range.",
                )
            )
        if cat or "filter" in q or "show only" in q:
            filter_args: dict[str, Any] = {"page_key": target_page or context.page_key}
            if cat:
                filter_args["category"] = cat
            if preset:
                s, e, _ = resolve_date_preset(preset, None, None)
                filter_args["start_date"] = s.strftime("%Y-%m-%d")
                filter_args["end_date"] = e.strftime("%Y-%m-%d")
            steps.append(
                PlannedStep(
                    step_id=f"s{len(steps) + 1}",
                    tool="ui.set_filter",
                    arguments=filter_args,
                    depends_on=[steps[-1].step_id] if steps else [],
                    rationale="Apply validated page filters.",
                )
            )

        if (target_page == "expenses" or context.page_key == "expenses") and (cat or preset):
            steps.append(
                PlannedStep(
                    step_id=f"s{len(steps) + 1}",
                    tool="expense.summary",
                    arguments={"category": cat, "period_label": preset or "this_month"},
                    depends_on=[steps[-1].step_id] if steps else [],
                    rationale="Fetch matching filtered expense metrics.",
                )
            )

        if steps:
            return ExecutionPlan(intent="navigate_and_control", steps=steps[:6])

    # 15. Subscriptions, Goals, Budgets, FIRE reads
    if "subscription" in q or "recurring" in q:
        return ExecutionPlan(
            intent="list_subscriptions",
            steps=[PlannedStep(step_id="s1", tool="subscription.list", arguments={}, rationale="Check subscriptions.")],
        )
    if "budget" in q:
        return ExecutionPlan(
            intent="list_budgets",
            steps=[PlannedStep(step_id="s1", tool="budget.list", arguments={}, rationale="Check budgets.")],
        )
    if "reverse plan" in q or "affordable" in q:
        return ExecutionPlan(
            intent="reverse_goal_plan",
            steps=[PlannedStep(step_id="s1", tool="goal.reverse_plan", arguments={}, rationale="Optimize goal plan.")],
        )
    if "fire" in q or "monte carlo" in q:
        return ExecutionPlan(
            intent="fire_simulation",
            steps=[PlannedStep(step_id="s1", tool="simulation.fire", arguments={}, rationale="Run Monte Carlo FIRE.")],
        )
    if "goal" in q:
        return ExecutionPlan(
            intent="list_goals",
            steps=[PlannedStep(step_id="s1", tool="goal.list", arguments={}, rationale="Check active goals.")],
        )
    if "alert" in q:
        return ExecutionPlan(
            intent="list_alerts",
            steps=[PlannedStep(step_id="s1", tool="alert.list", arguments={}, rationale="List active alerts.")],
        )

    return None


async def build_execution_plan(
    *,
    raw_text: str,
    context: FrontendContextEnvelope,
    thread_context: dict[str, Any],
    eligible_tool_names: list[str],
    feedback_rows: list[dict] | None = None,
) -> ExecutionPlan:
    """
    Build a validated ExecutionPlan.
    Uses fast deterministic routing for well-defined OS commands; uses optional LLM planner
    only when configured and deterministic patterns do not match cleanly, validating any
    LLM-suggested tool names/schemas strictly.
    """
    det = build_deterministic_plan(
        raw_text=raw_text,
        context=context,
        thread_context=thread_context,
        feedback_rows=feedback_rows,
    )
    if det is not None:
        return det

    # Optional LLM structured plan when API key is configured
    if settings.LLM_API_KEY or settings.OPENROUTER_API_KEY:
        prompt = (
            "You are JARVIS Planner. Return STRICT JSON matching:\n"
            '{"intent":"string","clarification_needed":false,"clarification_question":null,"steps":[{"step_id":"s1","tool":"tool.name","arguments":{},"depends_on":[]}]}\n'
            f"Allowed tools ONLY: {eligible_tool_names}\n"
            f"Context page={context.page_key}, active_org_id={context.active_org_id}, filters={context.filters}\n"
            f"User command: {raw_text}"
        )
        try:
            raw_json = await generate_text(prompt, system_prompt="Output valid JSON only.")
            parsed = json.loads(strip_json_fences(raw_json))
            steps: list[PlannedStep] = []
            for st in (parsed.get("steps") or [])[:4]:
                tname = st.get("tool", "")
                reg = get_tool(tname)
                if reg is None or tname not in eligible_tool_names:
                    continue
                validated_args = reg.schema_cls(**(st.get("arguments") or {})).model_dump()
                steps.append(
                    PlannedStep(
                        step_id=str(st.get("step_id") or f"s{len(steps)+1}"),
                        tool=tname,
                        arguments=validated_args,
                        depends_on=list(st.get("depends_on") or []),
                        rationale="Planned by LLM supervisor",
                    )
                )
            if steps:
                return ExecutionPlan(
                    intent=str(parsed.get("intent") or "llm_planned"),
                    steps=steps,
                    planner_source="llm_structured",
                )
        except Exception:
            pass

    # Bounded fallback to specialist LangGraph coordinator
    return ExecutionPlan(
        intent="specialist_review",
        steps=[
            PlannedStep(
                step_id="s1",
                tool="agent.delegate_specialist",
                arguments={
                    "query": strip_wake_prefix(raw_text),
                    "focus_mode": "AUTO",
                    "org_id": context.active_org_id,
                },
                rationale="Delegate general financial advisory query to LangGraph specialist coordinator.",
            )
        ],
        planner_source="specialist_fallback",
    )
