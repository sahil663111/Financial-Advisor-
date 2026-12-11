"""
Typed Allowlisted Tool Registry for JARVIS Financial OS.

Every action—whether triggered by text, voice, clap wake, approval resume, or proactive alert—
executes strictly through validated Pydantic schemas and delegates to existing domain services.
No raw shell execution, arbitrary Python evaluation, or unvalidated database queries exist here.
"""
from datetime import datetime, timedelta
from typing import Any, Awaitable, Callable, Literal, Optional
import uuid
from pydantic import BaseModel, ConfigDict, Field

from app.jarvis.schemas import (
    CapabilityStatus,
    ExecutionPolicy,
    RiskClass,
    ToolSpec,
)
from app.models.expense import ExpenseCategory, PaymentMethod


# ── Strict Tool Input Schemas (extra="forbid") ────────────────────────────────

class UINavigateArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    page_key: str = Field(..., min_length=2, max_length=60)
    query_params: dict[str, str] = Field(default_factory=dict)


class UISetFilterArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    page_key: Optional[str] = Field(default=None, max_length=60)
    category: Optional[str] = Field(default=None, max_length=32)
    search: Optional[str] = Field(default=None, max_length=80)
    start_date: Optional[str] = Field(default=None, max_length=32)
    end_date: Optional[str] = Field(default=None, max_length=32)


class UISetDateRangeArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    preset: Optional[Literal["today", "last_7_days", "this_month", "last_month", "this_quarter", "fy_to_date"]] = None
    start_date: Optional[str] = Field(default=None, max_length=32)
    end_date: Optional[str] = Field(default=None, max_length=32)


class UIModalArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    modal_id: Literal["add_expense", "add_budget", "add_goal", "add_subscription", "clap_calibration", "proactive_alerts"]
    prefill: dict[str, Any] = Field(default_factory=dict)


class UIFillFormArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    form_id: Literal["expense", "budget", "goal", "subscription"]
    fields: dict[str, Any] = Field(default_factory=dict)


class UIShowChartArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(..., max_length=120)
    chart_type: Literal["bar", "line"] = "bar"
    unit: str = "INR"
    period_label: str = "Monthly"
    data: list[dict[str, Any]] = Field(default_factory=list, max_length=60)


class UIHighlightArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target_id: str = Field(..., min_length=1, max_length=80)
    page_key: Optional[str] = Field(default=None, max_length=60)


class PreferenceUpdateArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    verbosity: Optional[Literal["CONCISE", "BALANCED", "DETAILED"]] = None
    tone_style: Optional[Literal["WARM", "FORMAL", "DIRECT"]] = None
    preferred_name: Optional[str] = Field(default=None, max_length=60)
    quiet_mode: Optional[bool] = None
    tts_enabled: Optional[bool] = None


class UISetThemeArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Optional[Literal["light", "dark"]] = None
    accent: Optional[Literal["indigo", "emerald", "amber", "rose", "cyan", "violet", "blue", "slate"]] = None


class UIPrivacyArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool


class UIDownloadReportArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    report_type: Literal["profit-loss", "balance-sheet", "trial-balance", "cashflow"] = "profit-loss"
    format: Literal["csv", "pdf", "excel"] = "pdf"
    org_id: Optional[str] = None


class EmptyArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ExpenseSummaryArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: Optional[str] = Field(default=None, max_length=32)
    start_date: Optional[str] = Field(default=None, max_length=32)
    end_date: Optional[str] = Field(default=None, max_length=32)
    period_label: Optional[str] = Field(default="this_month", max_length=40)


class ExpenseCompareArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    period_a: str = Field(default="this_month", max_length=32)
    period_b: str = Field(default="last_month", max_length=32)
    category: Optional[str] = Field(default=None, max_length=32)


class ExpenseCreateArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount: float = Field(..., gt=0.0, le=100_000_000.0)
    category: ExpenseCategory = ExpenseCategory.OTHER
    description: str = Field(..., min_length=2, max_length=240)
    date: str = Field(default_factory=lambda: datetime.utcnow().strftime("%Y-%m-%d"))
    payment_method: PaymentMethod = PaymentMethod.UPI
    merchant: Optional[str] = Field(default=None, max_length=100)


class BudgetUpsertArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: ExpenseCategory
    monthly_limit: float = Field(..., gt=0.0, le=100_000_000.0)
    alert_threshold_pct: float = Field(default=80.0, ge=10.0, le=100.0)


class SavingsPotCreateArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(..., min_length=2, max_length=80)
    target_amount: float = Field(..., gt=0.0, le=100_000_000.0)
    current_amount: float = Field(default=0.0, ge=0.0, le=100_000_000.0)


class SubscriptionMarkPaidArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    subscription_id: str = Field(..., min_length=4, max_length=64)


class GoalCreateArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(..., min_length=2, max_length=100)
    goal_type: str = Field(default="OTHER", max_length=32)
    target_amount: float = Field(..., gt=0.0, le=500_000_000.0)
    current_amount: float = Field(default=0.0, ge=0.0, le=500_000_000.0)
    target_months: int = Field(default=24, ge=1, le=600)
    monthly_contribution: float = Field(default=5000.0, ge=0.0, le=50_000_000.0)


class ReverseGoalArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    goal_id: Optional[str] = None
    target_success_prob_pct: float = Field(default=80.0, ge=50.0, le=95.0)


class OrgReadArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    org_id: Optional[str] = None


class TwinSimulateArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    org_id: Optional[str] = None
    proposed_owner_withdrawal_monthly: float = Field(default=50000.0, ge=0.0, le=100_000_000.0)
    proposed_new_hire_monthly: float = Field(default=0.0, ge=0.0, le=50_000_000.0)
    revenue_shock_pct: float = Field(default=0.0, ge=-80.0, le=50.0)
    invoice_delay_extra_days: int = Field(default=0, ge=0, le=90)
    horizon_months: int = Field(default=6, ge=3, le=12)


class SpecialistDelegateArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(..., min_length=2, max_length=1000)
    focus_mode: Literal["AUTO", "CASHFLOW", "PORTFOLIO", "TAX_CREDIT", "BUSINESS", "TWIN", "FULL"] = "FULL"
    org_id: Optional[str] = None


class AlertCreateArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(..., min_length=2, max_length=120)
    condition_type: Literal[
        "LOW_CASH_RUNWAY",
        "BUDGET_UTILIZATION",
        "EXPENSE_ANOMALY",
        "INVOICE_DELAY_RISK",
        "SUBSCRIPTION_DUE",
        "GOAL_FEASIBILITY",
        "ML_DRIFT",
    ]
    threshold: float = Field(..., ge=0.0, le=100_000_000.0)
    org_id: Optional[str] = None
    evaluation_interval_minutes: int = Field(default=60, ge=15, le=1440)


class DesktopOpenAppArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    app_id: Literal["calculator", "notepad", "financial_os_browser"]


# ── Registered Internal Routes (no arbitrary external URLs allowed) ───────────

ROUTE_MAP: dict[str, str] = {
    "individual_dashboard": "/individual/dashboard",
    "expenses": "/individual/expenses",
    "expense_analytics": "/individual/expenses/analytics",
    "income": "/individual/income",
    "budgets": "/individual/budgets",
    "subscriptions": "/individual/subscriptions",
    "net_worth": "/individual/net-worth",
    "portfolio": "/individual/investments/portfolio",
    "goals": "/individual/goals",
    "retirement": "/individual/retirement",
    "personalized_plan": "/individual/personalized-plan",
    "simulations": "/individual/simulations",
    "calculators": "/individual/calculators",
    "credit": "/individual/credit",
    "tax": "/individual/tax",
    "financial_health": "/individual/financial-health",
    "twin": "/individual/twin",
    "ai_advisor": "/individual/ai-advisor",
    "avatar": "/individual/avatar",
    "ai_lab": "/individual/ai-lab",
    "security": "/individual/security",
    "business_dashboard": "/business/dashboard",
    "business_invoices": "/business/invoices",
    "business_expenses": "/business/expenses",
    "business_reports": "/business/reports",
    "business_intelligence": "/business/intelligence",
    "business_cashflow": "/business/cashflow",
    "business_payroll": "/business/payroll",
    "business_ai_cfo": "/business/ai-cfo",
    "business_accounting": "/business/accounting",
}


def resolve_date_preset(preset: Optional[str], start_str: Optional[str], end_str: Optional[str]) -> tuple[datetime, datetime, str]:
    now = datetime.utcnow()
    if start_str and end_str:
        try:
            s = datetime.fromisoformat(start_str[:10])
            e = datetime.fromisoformat(end_str[:10]).replace(hour=23, minute=59, second=59)
            return s, e, f"{s.strftime('%Y-%m-%d')} to {e.strftime('%Y-%m-%d')}"
        except Exception:
            pass

    p = (preset or "this_month").lower()
    if p == "today":
        s = now.replace(hour=0, minute=0, second=0, microsecond=0)
        return s, now, "Today"
    if p == "last_7_days":
        s = (now - timedelta(days=7)).replace(hour=0, minute=0, second=0, microsecond=0)
        return s, now, "Last 7 Days"
    if p == "last_month":
        first_this = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        last_prev = first_this - timedelta(seconds=1)
        first_prev = last_prev.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        return first_prev, last_prev, first_prev.strftime("%B %Y")
    if p == "fy_to_date":
        fy_year = now.year if now.month >= 4 else now.year - 1
        return datetime(fy_year, 4, 1), now, f"FY {fy_year}-{str(fy_year + 1)[-2:]}"
    # Default: this_month
    first_this = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return first_this, now, now.strftime("%B %Y")


def _new_action(tool: str, params: dict[str, Any], requires_ack: bool = True) -> dict[str, Any]:
    return {
        "action_id": f"act_{uuid.uuid4().hex[:10]}",
        "tool": tool,
        "params": params,
        "requires_ack": requires_ack,
    }


# ── Tool Handler Implementations (Reusing Existing Verified Services) ─────────

async def _handle_ui_navigate(args: UINavigateArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    path = ROUTE_MAP.get(args.page_key)
    if not path:
        raise ValueError(f"Unknown registered page_key '{args.page_key}'")
    action = _new_action("ui.navigate", {"page_key": args.page_key, "path": path, "query_params": args.query_params})
    return {
        "status": "SUCCEEDED",
        "navigated_to": path,
        "page_key": args.page_key,
        "query_params": args.query_params,
        "ui_actions": [action],
        "summary": f"Navigating to {path}",
    }


async def _handle_ui_set_filter(args: UISetFilterArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    params = {k: v for k, v in args.model_dump().items() if v is not None}
    action = _new_action("ui.set_filter", params)
    return {
        "status": "SUCCEEDED",
        "applied_filters": params,
        "ui_actions": [action],
        "summary": f"Dispatched filter update ({params})",
    }


async def _handle_ui_set_date_range(args: UISetDateRangeArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    s, e, label = resolve_date_preset(args.preset, args.start_date, args.end_date)
    payload = {
        "preset": args.preset,
        "start_date": s.strftime("%Y-%m-%d"),
        "end_date": e.strftime("%Y-%m-%d"),
        "label": label,
    }
    action = _new_action("ui.set_date_range", payload)
    return {
        "status": "SUCCEEDED",
        "date_range": payload,
        "ui_actions": [action],
        "summary": f"Set date filter to {label} ({payload['start_date']} to {payload['end_date']})",
    }


async def _handle_ui_open_modal(args: UIModalArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    action = _new_action("ui.open_modal", args.model_dump())
    return {"status": "SUCCEEDED", "modal_id": args.modal_id, "ui_actions": [action], "summary": f"Opened {args.modal_id}"}


async def _handle_ui_fill_form(args: UIFillFormArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    action = _new_action("ui.fill_form", args.model_dump())
    return {"status": "SUCCEEDED", "form_id": args.form_id, "fields": args.fields, "ui_actions": [action], "summary": f"Pre-filled {args.form_id} form (not submitted)"}


async def _handle_ui_show_chart(args: UIShowChartArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    chart_spec = args.model_dump()
    action = _new_action("ui.show_chart", chart_spec, requires_ack=False)
    return {"status": "SUCCEEDED", "chart": chart_spec, "ui_actions": [action], "summary": f"Rendered chart: {args.title}"}


async def _handle_ui_highlight(args: UIHighlightArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    params: dict[str, Any] = {"target_id": args.target_id}
    if args.page_key:
        params["page_key"] = args.page_key
    action = _new_action("ui.highlight", params, requires_ack=True)
    return {"status": "SUCCEEDED", "target_id": args.target_id, "ui_actions": [action], "summary": f"Highlighted {args.target_id}"}


async def _handle_ui_disarm_mic(args: EmptyArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    action = _new_action("ui.disarm_mic", {}, requires_ack=True)
    return {"status": "SUCCEEDED", "ui_actions": [action], "summary": "Microphone capture disabled. Standby wake is now off."}


async def _handle_system_capabilities_summary(args: EmptyArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    from app.jarvis.capabilities import build_capabilities_manifest
    manifest = await build_capabilities_manifest(user, db)
    acct = user.get("account_type", "INDIVIDUAL")
    llm_ok = manifest["llm_planner"]["status"] == "AVAILABLE"
    desk_ok = manifest["desktop_companion"]["status"] == "AVAILABLE"
    rt_ok = manifest["voice_providers"]["openai_realtime"]["status"] == "AVAILABLE"
    tools_count = len(manifest.get("tools", []))
    summary = (
        f"I currently have {tools_count} validated tools ready for your {acct} workspace: "
        "natural dialogue and financial advice, expense/budget/subscription/goal tracking (always asking confirmation before saving), "
        "safe screen navigation and filtering, Financial Twin & FIRE simulations, "
        f"business CFO reports & ML invoice delay risk{' (LLM planner active)' if llm_ok else ' (running in local deterministic mode)'}. "
        f"Desktop companion is {'paired and online' if desk_ok else 'currently offline'}; realtime OpenAI voice is {'configured' if rt_ok else 'unconfigured (using browser/text mode)'}."
    )
    return {"status": "SUCCEEDED", "manifest": manifest, "summary": summary}


async def _handle_preference_update(args: PreferenceUpdateArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    from app.jarvis.persistence import get_user_preferences, upsert_user_preferences
    updates = {k: v for k, v in args.model_dump().items() if v is not None}
    current = await get_user_preferences(user["_id"], db)
    current.update(updates)
    saved = await upsert_user_preferences(user["_id"], current, db)
    return {
        "status": "SUCCEEDED",
        "updated_fields": list(updates.keys()),
        "preferences": saved,
        "summary": f"Saved your preference ({', '.join(f'{k}={v}' for k, v in updates.items())}). You can change or reset this anytime in Voice & Diag.",
    }


async def _handle_ui_set_theme(args: UISetThemeArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    params = {k: v for k, v in args.model_dump().items() if v is not None}
    action = _new_action("ui.set_theme", params, requires_ack=False)
    return {"status": "SUCCEEDED", "theme": params, "ui_actions": [action], "summary": f"Updated theme ({params})"}


async def _handle_ui_set_privacy(args: UIPrivacyArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    action = _new_action("ui.set_privacy", {"enabled": args.enabled}, requires_ack=False)
    return {"status": "SUCCEEDED", "privacy_enabled": args.enabled, "ui_actions": [action], "summary": f"Privacy mode {'enabled' if args.enabled else 'disabled'}"}


async def _handle_ui_refresh(args: EmptyArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    action = _new_action("ui.refresh", {}, requires_ack=False)
    return {"status": "SUCCEEDED", "ui_actions": [action], "summary": "Refreshed current view data"}


async def _handle_ui_close_overlay(args: EmptyArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    action = _new_action("ui.close_overlay", {}, requires_ack=False)
    return {"status": "SUCCEEDED", "ui_actions": [action], "summary": "Closed JARVIS overlay"}


async def _handle_expense_summary(args: ExpenseSummaryArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    s, e, label = resolve_date_preset(args.period_label, args.start_date, args.end_date)
    query: dict[str, Any] = {"user_id": user["_id"], "date": {"$gte": s, "$lte": e}}
    if args.category:
        query["category"] = args.category.upper()

    by_cat: dict[str, float] = {}
    total = 0.0
    count = 0
    recent = []
    async for doc in db.expenses.find(query).sort("date", -1).limit(500):
        amt = float(doc.get("amount", 0.0) or 0.0)
        cat = str(doc.get("category", "OTHER")).upper()
        total += amt
        count += 1
        by_cat[cat] = round(by_cat.get(cat, 0.0) + amt, 2)
        if len(recent) < 5:
            recent.append({
                "id": str(doc["_id"]),
                "amount": amt,
                "category": cat,
                "description": doc.get("description", ""),
                "date": doc["date"].strftime("%Y-%m-%d") if isinstance(doc.get("date"), datetime) else str(doc.get("date", ""))[:10],
            })

    return {
        "status": "SUCCEEDED",
        "period_label": label,
        "start_date": s.strftime("%Y-%m-%d"),
        "end_date": e.strftime("%Y-%m-%d"),
        "total_spent_inr": round(total, 2),
        "transaction_count": count,
        "category_breakdown": by_cat,
        "recent_items": recent,
        "evidence": {"source": "db.expenses", "records_scanned": count, "deterministic": True},
        "summary": f"Total spent in {label}: ₹{total:,.0f} across {count} expense records.",
    }


async def _handle_expense_compare_monthly(args: ExpenseCompareArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    s_a, e_a, lbl_a = resolve_date_preset(args.period_a, None, None)
    s_b, e_b, lbl_b = resolve_date_preset(args.period_b, None, None)

    async def _agg(s: datetime, e: datetime) -> tuple[float, dict[str, float], int]:
        q: dict[str, Any] = {"user_id": user["_id"], "date": {"$gte": s, "$lte": e}}
        if args.category:
            q["category"] = args.category.upper()
        tot = 0.0
        cats: dict[str, float] = {}
        cnt = 0
        async for doc in db.expenses.find(q).limit(500):
            amt = float(doc.get("amount", 0.0) or 0.0)
            c = str(doc.get("category", "OTHER")).upper()
            tot += amt
            cnt += 1
            cats[c] = round(cats.get(c, 0.0) + amt, 2)
        return round(tot, 2), cats, cnt

    tot_a, cats_a, cnt_a = await _agg(s_a, e_a)
    tot_b, cats_b, cnt_b = await _agg(s_b, e_b)
    diff = round(tot_a - tot_b, 2)
    pct_change = round((diff / tot_b) * 100.0, 1) if tot_b > 0 else None

    all_cats = sorted(set(cats_a.keys()) | set(cats_b.keys()))
    chart_rows = [
        {"category": c, lbl_b: cats_b.get(c, 0.0), lbl_a: cats_a.get(c, 0.0)}
        for c in all_cats
    ]
    if not chart_rows:
        chart_rows = [{"category": "TOTAL", lbl_b: tot_b, lbl_a: tot_a}]

    chart_spec = {
        "title": f"Spending Comparison: {lbl_b} vs {lbl_a}",
        "chart_type": "bar",
        "unit": "INR",
        "period_label": f"{lbl_b} vs {lbl_a}",
        "series": [lbl_b, lbl_a],
        "data": chart_rows,
    }
    action = _new_action("ui.show_chart", chart_spec, requires_ack=False)

    return {
        "status": "SUCCEEDED",
        "period_a": {"label": lbl_a, "total_inr": tot_a, "count": cnt_a},
        "period_b": {"label": lbl_b, "total_inr": tot_b, "count": cnt_b},
        "difference_inr": diff,
        "pct_change": pct_change,
        "chart": chart_spec,
        "ui_actions": [action],
        "evidence": {"source": "db.expenses", "records_scanned": cnt_a + cnt_b, "deterministic": True},
        "summary": (
            f"{lbl_a}: ₹{tot_a:,.0f} vs {lbl_b}: ₹{tot_b:,.0f} "
            f"({diff:+,.0f} INR" + (f", {pct_change:+.1f}%" if pct_change is not None else "") + ")."
        ),
    }


async def _handle_expense_commit(args: ExpenseCreateArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    from app.individual.expenses.router import create_expense
    from app.individual.expenses.schemas import CreateExpenseRequest

    dt = datetime.fromisoformat(args.date[:10])
    req = CreateExpenseRequest(
        amount=args.amount,
        category=args.category,
        description=args.description,
        date=dt,
        payment_method=args.payment_method,
        merchant=args.merchant,
    )
    saved = await create_expense(request=req, current_user=user, db=db)
    return {
        "status": "SUCCEEDED",
        "expense": {
            "id": saved["_id"],
            "amount": saved["amount"],
            "category": saved["category"],
            "description": saved["description"],
            "is_anomaly": saved.get("is_anomaly", False),
            "anomaly_reason": saved.get("anomaly_reason"),
        },
        "ui_actions": [_new_action("ui.refresh", {"page_key": "expenses"}, requires_ack=False)],
        "summary": f"Recorded ₹{saved['amount']:,.0f} expense in {saved['category']} ({saved['description']}).",
    }


async def _handle_budget_list(args: EmptyArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    from app.individual.budgets.router import get_budgets_and_pots
    data = await get_budgets_and_pots(current_user=user, db=db)
    return {
        "status": "SUCCEEDED",
        **data,
        "summary": f"{len(data.get('budgets', []))} active budgets (₹{data.get('summary', {}).get('total_budgeted', 0):,.0f} total).",
    }


async def _handle_budget_commit(args: BudgetUpsertArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    from app.individual.budgets.router import CategoryBudgetRequest, upsert_category_budget
    req = CategoryBudgetRequest(
        category=args.category.value,
        monthly_limit=args.monthly_limit,
        alert_threshold_pct=args.alert_threshold_pct,
    )
    saved = await upsert_category_budget(req=req, current_user=user, db=db)
    return {
        "status": "SUCCEEDED",
        "budget": saved,
        "ui_actions": [_new_action("ui.refresh", {"page_key": "budgets"}, requires_ack=False)],
        "summary": f"Set {saved['category']} monthly budget to ₹{saved['monthly_limit']:,.0f}.",
    }


async def _handle_pot_commit(args: SavingsPotCreateArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    from app.individual.budgets.router import SavingsPotRequest, create_savings_pot
    req = SavingsPotRequest(
        name=args.name,
        target_amount=args.target_amount,
        current_amount=args.current_amount,
    )
    saved = await create_savings_pot(req=req, current_user=user, db=db)
    return {
        "status": "SUCCEEDED",
        "pot": saved,
        "ui_actions": [_new_action("ui.refresh", {"page_key": "budgets"}, requires_ack=False)],
        "summary": f"Created savings pot '{saved['name']}' targeting ₹{saved['target_amount']:,.0f}.",
    }


async def _handle_subscription_list(args: EmptyArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    from app.individual.subscriptions.router import list_subscriptions
    data = await list_subscriptions(current_user=user, db=db)
    s = data.get("summary", {})
    return {
        "status": "SUCCEEDED",
        **data,
        "summary": f"{s.get('active_count', 0)} active subscriptions costing ₹{s.get('monthly_burn', 0):,.0f}/month.",
    }


async def _handle_subscription_mark_paid_commit(args: SubscriptionMarkPaidArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    from app.individual.subscriptions.router import mark_subscription_paid
    res = await mark_subscription_paid(sub_id=args.subscription_id, current_user=user, db=db)
    return {
        "status": "SUCCEEDED",
        **res,
        "ui_actions": [_new_action("ui.refresh", {"page_key": "subscriptions"}, requires_ack=False)],
        "summary": res.get("message", "Subscription marked paid."),
    }


async def _handle_goal_list(args: EmptyArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    from app.individual.goals.router import list_goals
    goals = await list_goals(current_user=user, db=db)
    return {
        "status": "SUCCEEDED",
        "goals": goals,
        "count": len(goals),
        "summary": f"Loaded {len(goals)} active financial goal(s).",
    }


async def _handle_goal_reverse_plan(args: ReverseGoalArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    from app.individual.goals.router import ReversePlanRequest, reverse_plan_goal
    target_gid = args.goal_id
    if not target_gid:
        g = await db.financial_goals.find_one({"user_id": user["_id"], "is_active": True}, sort=[("target_date", 1)])
        if not g:
            return {"status": "SUCCEEDED", "available": False, "summary": "No active goal found to run reverse planning."}
        target_gid = str(g["_id"])
    res = await reverse_plan_goal(
        goal_id=target_gid,
        request=ReversePlanRequest(target_success_prob_pct=args.target_success_prob_pct),
        current_user=user,
        db=db,
    )
    return {"status": "SUCCEEDED", **res, "summary": f"Reverse goal plan feasible={res.get('feasible')}."}


async def _handle_goal_commit(args: GoalCreateArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    from app.individual.goals.router import GoalRequest, create_goal
    req = GoalRequest(
        name=args.name,
        goal_type=args.goal_type,
        target_amount=args.target_amount,
        current_amount=args.current_amount,
        target_date=datetime.utcnow() + timedelta(days=30 * args.target_months),
        monthly_contribution=args.monthly_contribution,
    )
    saved = await create_goal(request=req, current_user=user, db=db)
    return {
        "status": "SUCCEEDED",
        "goal": saved,
        "ui_actions": [_new_action("ui.refresh", {"page_key": "goals"}, requires_ack=False)],
        "summary": f"Created goal '{saved['name']}' for ₹{saved['target_amount']:,.0f}.",
    }


async def _handle_fire_simulation(args: EmptyArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    from app.individual.simulations.router import get_simulation_baseline
    res = await get_simulation_baseline(current_user=user, db=db)
    sim = res["simulation"]
    ds = res.get("data_status") or {}
    return {
        "status": "SUCCEEDED",
        "baseline_params": res["baseline_params"],
        "data_status": ds,
        "success_probability_pct": sim["success_probability_pct"],
        "verdict": sim["verdict"],
        "fire_milestones": sim["fire_milestones"],
        "summary": f"FIRE probability {sim['success_probability_pct']}% ({sim['verdict']}).",
    }


async def _handle_twin_simulate(args: TwinSimulateArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    from app.twin.schemas import TwinSimulateRequest
    from app.twin.service import simulate_financial_twin

    resolved_org = org_id or args.org_id
    if not resolved_org:
        raise ValueError("Authorized organization ID is required for Financial Twin.")

    req = TwinSimulateRequest(
        org_id=resolved_org,
        proposed_owner_withdrawal_monthly=args.proposed_owner_withdrawal_monthly,
        proposed_new_hire_monthly=args.proposed_new_hire_monthly,
        revenue_shock_pct=args.revenue_shock_pct,
        invoice_delay_extra_days=args.invoice_delay_extra_days,
        horizon_months=args.horizon_months,
        create_proposals=False,
    )
    sim = await simulate_financial_twin(user["_id"], req, db)
    return {
        "status": "SUCCEEDED",
        "scenario_params": req.model_dump(),
        **sim,
        "summary": sim.get("verdict_summary", f"Twin verdict: {sim.get('verdict')}"),
    }


async def _handle_business_summary(args: OrgReadArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    from app.business.ai.tools import tool_get_financial_summary
    data = await tool_get_financial_summary(org_id)
    return {
        "status": "SUCCEEDED",
        "org_id": org_id,
        **data,
        "summary": f"Cash ₹{data.get('current_cash_balance_inr', 0):,.0f}, Net Profit ₹{data.get('net_profit_inr', 0):,.0f}, Runway {data.get('cash_runway_months')}m.",
    }


async def _handle_business_forecast(args: OrgReadArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    from app.business.ml.forecasting_service import generate_cashflow_forecast
    fc = await generate_cashflow_forecast(org_id, db, months_back=12, forecast_months=3)
    data = fc.model_dump() if hasattr(fc, "model_dump") else dict(fc)
    return {
        "status": "SUCCEEDED",
        "org_id": org_id,
        "forecast": data,
        "summary": f"Generated 3-month backtested cashflow forecast using {(data.get('model_metadata') or {}).get('revenue_model', 'ensemble')}.",
    }


async def _handle_business_invoice_delays(args: OrgReadArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    from app.business.ml.invoice_delay_service import predict_open_invoices
    data = await predict_open_invoices(org_id, db)
    return {
        "status": "SUCCEEDED",
        "org_id": org_id,
        **data,
        "summary": f"{data.get('open_invoice_count', 0)} open invoices (₹{data.get('high_risk_receivables', 0):,.0f} high-risk).",
    }


async def _handle_business_anomalies(args: OrgReadArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    from app.business.ml.anomaly_service import detect_expense_anomalies
    items = await detect_expense_anomalies(org_id, db, days_back=30)
    return {
        "status": "SUCCEEDED",
        "org_id": org_id,
        "anomaly_count": len(items),
        "anomalies": items[:15],
        "summary": f"Detected {len(items)} unresolved expense anomalies over the last 30 days.",
    }


async def _handle_business_ml_monitoring(args: OrgReadArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    from app.business.ml.monitoring import get_ml_monitoring_summary
    data = await get_ml_monitoring_summary(org_id, db)
    return {
        "status": "SUCCEEDED",
        **data,
        "summary": f"ML lifecycle: {data['model_lifecycle']['stage']}, drift: {data['drift_monitor']['status']}.",
    }


async def _handle_business_stress_test(args: OrgReadArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    from app.business.ml.schemas import StressTestRequest
    from app.business.ml.stress_service import run_business_stress_test
    data = await run_business_stress_test(org_id, StressTestRequest(), db)
    return {
        "status": "SUCCEEDED",
        "org_id": org_id,
        **data,
        "summary": f"Business stress test min cash ₹{data.get('min_stressed_cash', 0):,.0f}, shortage={data.get('shortage_detected', False)}.",
    }


async def _handle_report_monthly_review(args: OrgReadArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    from app.business.finance import cashflow_service, statements_service
    from app.business.ml.invoice_delay_service import predict_open_invoices
    from app.business.ml.stress_service import run_business_stress_test
    from app.business.ml.schemas import StressTestRequest

    pnl = await statements_service.get_profit_and_loss(org_id, db)
    cash = await cashflow_service.get_cash_metrics(org_id, db)
    ar = await predict_open_invoices(org_id, db)
    stress = await run_business_stress_test(org_id, StressTestRequest(), db)

    download_url = f"/api/v1/business/organizations/{org_id}/reports/profit-loss/export?format=pdf"
    return {
        "status": "SUCCEEDED",
        "org_id": org_id,
        "pnl_summary": {
            "revenue": pnl["revenue"]["total"],
            "expenses": pnl["expenses"]["total"],
            "net_profit": pnl["net_profit"],
            "profit_margin_pct": pnl["profit_margin_pct"],
        },
        "cash_metrics": cash,
        "receivables_risk": {
            "open_invoices": ar.get("open_invoice_count", 0),
            "high_risk_inr": ar.get("high_risk_receivables", 0),
        },
        "stress_shortage_detected": stress.get("shortage_detected", False),
        "download_url": download_url,
        "summary": f"Monthly business review ready: Revenue ₹{pnl['revenue']['total']:,.0f}, Net Profit ₹{pnl['net_profit']:,.0f}, Cash ₹{cash['cash_balance']:,.0f}.",
    }


async def _handle_report_export(args: UIDownloadReportArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    target_org = org_id or args.org_id
    if not target_org:
        raise ValueError("Authorized organization ID required for business report export.")
    url = f"/api/v1/business/organizations/{target_org}/reports/{args.report_type}/export?format={args.format}"
    action = _new_action(
        "ui.download_report",
        {"url": url, "report_type": args.report_type, "format": args.format, "filename": f"{args.report_type}.{ 'xlsx' if args.format == 'excel' else args.format }"},
    )
    return {
        "status": "SUCCEEDED",
        "download_url": url,
        "report_type": args.report_type,
        "format": args.format,
        "ui_actions": [action],
        "summary": f"Prepared {args.report_type} ({args.format.upper()}) download.",
    }


async def _handle_agent_delegate(args: SpecialistDelegateArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    from app.individual.ai_lab.langgraph_advisor import run_langgraph_advisor
    res = await run_langgraph_advisor(
        user_id=user["_id"],
        query=args.query,
        focus_mode=args.focus_mode,
        org_id=org_id or args.org_id,
    )
    return {
        "status": "SUCCEEDED",
        "route": res["route"],
        "specialist_reports": res["specialist_reports"],
        "final_advice": res["final_advice"],
        "specialist_trace": res["execution_trace"],
        "summary": f"Specialist multi-agent review ({res['route']}) completed.",
    }


async def _handle_alert_list(args: EmptyArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    rules = []
    async for doc in db.jarvis_alert_rules.find({"user_id": user["_id"]}).sort("created_at", -1).limit(30):
        doc["id"] = str(doc.pop("_id"))
        rules.append(doc)
    return {"status": "SUCCEEDED", "rules": rules, "count": len(rules), "summary": f"Found {len(rules)} monitoring alert rule(s)."}


async def _handle_alert_commit(args: AlertCreateArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    from app.jarvis.alerts import create_alert_rule
    from app.jarvis.schemas import AlertRuleRequest
    rule = await create_alert_rule(
        user["_id"],
        AlertRuleRequest(
            name=args.name,
            condition_type=args.condition_type,
            threshold=args.threshold,
            org_id=org_id or args.org_id,
            evaluation_interval_minutes=args.evaluation_interval_minutes,
        ),
        db,
    )
    return {
        "status": "SUCCEEDED",
        "rule": rule,
        "summary": f"Activated persistent alert rule '{rule['name']}' ({rule['condition_type']} @ {rule['threshold']}).",
    }


async def _handle_desktop_open_app(args: DesktopOpenAppArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
    now = datetime.utcnow()
    device = await db.jarvis_devices.find_one({"user_id": user["_id"], "status": "PAIRED"}, sort=[("last_seen_at", -1)])
    if not device:
        return {
            "status": "UNAVAILABLE",
            "capability_status": CapabilityStatus.OFFLINE.value,
            "summary": (
                f"No paired Windows desktop companion is connected to your account. "
                f"Start `desktop-agent` locally and pair it first to launch '{args.app_id}'."
            ),
        }
    last_seen = device.get("last_seen_at")
    is_live = isinstance(last_seen, datetime) and (now - last_seen).total_seconds() <= 90
    if not is_live:
        return {
            "status": "UNAVAILABLE",
            "capability_status": CapabilityStatus.OFFLINE.value,
            "device_id": str(device["_id"]),
            "summary": (
                f"Paired device '{device.get('device_name')}' is currently offline (no recent heartbeat). "
                f"Open your local desktop-agent tray companion before launching '{args.app_id}'."
            ),
        }
    job_doc = {
        "job_id": f"job_{uuid.uuid4().hex[:12]}",
        "user_id": user["_id"],
        "device_id": str(device["_id"]),
        "capability": "desktop.open_app",
        "arguments": {"app_id": args.app_id},
        "status": "QUEUED",
        "created_at": now,
        "expires_at": now + timedelta(seconds=60),
        "claimed_at": None,
        "completed_at": None,
        "result": None,
        "error": None,
    }
    await db.jarvis_desktop_jobs.insert_one(job_doc)
    return {
        "status": "QUEUED",
        "job_id": job_doc["job_id"],
        "device_id": str(device["_id"]),
        "app_id": args.app_id,
        "summary": f"Queued allowlisted '{args.app_id}' launch for active device '{device.get('device_name')}'. Waiting for desktop companion receipt.",
    }


# ── Tool Registry Table ───────────────────────────────────────────────────────

HandlerFn = Callable[[BaseModel, dict, Optional[str], Any], Awaitable[dict[str, Any]]]


class RegisteredTool:
    def __init__(self, spec: ToolSpec, schema_cls: type[BaseModel], handler: HandlerFn):
        self.spec = spec
        self.schema_cls = schema_cls
        self.handler = handler


def _build_registry() -> dict[str, RegisteredTool]:
    entries: list[RegisteredTool] = [
        # UI Control
        RegisteredTool(
            ToolSpec(
                name="ui.navigate",
                category="ui",
                description="Navigate cleanly to an allowlisted Financial OS page route.",
                examples=["Open my dashboard", "Open expenses"],
                risk_class=RiskClass.UI_ONLY,
                default_policy=ExecutionPolicy.AUTO,
                requires_frontend_ack=True,
                input_schema=UINavigateArgs.model_json_schema(),
            ),
            UINavigateArgs,
            _handle_ui_navigate,
        ),
        RegisteredTool(
            ToolSpec(
                name="ui.set_filter",
                category="ui",
                description="Apply validated category, search, or date filters to the active page.",
                examples=["Show only food expenses"],
                risk_class=RiskClass.UI_ONLY,
                default_policy=ExecutionPolicy.AUTO,
                requires_frontend_ack=True,
                input_schema=UISetFilterArgs.model_json_schema(),
            ),
            UISetFilterArgs,
            _handle_ui_set_filter,
        ),
        RegisteredTool(
            ToolSpec(
                name="ui.set_date_range",
                category="ui",
                description="Resolve relative or explicit dates and apply them to UI filters.",
                examples=["Show last month", "Filter this month"],
                risk_class=RiskClass.UI_ONLY,
                default_policy=ExecutionPolicy.AUTO,
                requires_frontend_ack=True,
                input_schema=UISetDateRangeArgs.model_json_schema(),
            ),
            UISetDateRangeArgs,
            _handle_ui_set_date_range,
        ),
        RegisteredTool(
            ToolSpec(
                name="ui.open_modal",
                category="ui",
                description="Open a registered form modal or settings drawer.",
                risk_class=RiskClass.UI_ONLY,
                default_policy=ExecutionPolicy.AUTO,
                requires_frontend_ack=True,
                input_schema=UIModalArgs.model_json_schema(),
            ),
            UIModalArgs,
            _handle_ui_open_modal,
        ),
        RegisteredTool(
            ToolSpec(
                name="ui.fill_form",
                category="ui",
                description="Pre-populate schema-validated form fields without submitting.",
                risk_class=RiskClass.UI_ONLY,
                default_policy=ExecutionPolicy.AUTO,
                requires_frontend_ack=True,
                input_schema=UIFillFormArgs.model_json_schema(),
            ),
            UIFillFormArgs,
            _handle_ui_fill_form,
        ),
        RegisteredTool(
            ToolSpec(
                name="ui.show_chart",
                category="ui",
                description="Render an interactive comparison chart inside the JARVIS panel.",
                risk_class=RiskClass.UI_ONLY,
                default_policy=ExecutionPolicy.AUTO,
                input_schema=UIShowChartArgs.model_json_schema(),
            ),
            UIShowChartArgs,
            _handle_ui_show_chart,
        ),
        RegisteredTool(
            ToolSpec(
                name="ui.highlight",
                category="ui",
                description="Highlight a semantic target section on screen.",
                risk_class=RiskClass.UI_ONLY,
                default_policy=ExecutionPolicy.AUTO,
                requires_frontend_ack=True,
                input_schema=UIHighlightArgs.model_json_schema(),
            ),
            UIHighlightArgs,
            _handle_ui_highlight,
        ),
        RegisteredTool(
            ToolSpec(
                name="ui.disarm_mic",
                category="ui",
                description="Fully disarm browser microphone capture and standby wake monitoring.",
                risk_class=RiskClass.UI_ONLY,
                default_policy=ExecutionPolicy.AUTO,
                requires_frontend_ack=True,
                input_schema=EmptyArgs.model_json_schema(),
            ),
            EmptyArgs,
            _handle_ui_disarm_mic,
        ),
        RegisteredTool(
            ToolSpec(
                name="system.capabilities_summary",
                category="system",
                description="Inspect actual runtime capabilities enabled for the authenticated user and device.",
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                input_schema=EmptyArgs.model_json_schema(),
            ),
            EmptyArgs,
            _handle_system_capabilities_summary,
        ),
        RegisteredTool(
            ToolSpec(
                name="preference.update",
                category="system",
                description="Update explicit assistant conversation style, verbosity, or preferred name.",
                risk_class=RiskClass.ROUTINE_MUTATION,
                default_policy=ExecutionPolicy.AUTO,
                input_schema=PreferenceUpdateArgs.model_json_schema(),
            ),
            PreferenceUpdateArgs,
            _handle_preference_update,
        ),
        RegisteredTool(
            ToolSpec(
                name="ui.set_theme",
                category="ui",
                description="Update theme mode (light/dark) or accent palette via ThemeContext.",
                risk_class=RiskClass.UI_ONLY,
                default_policy=ExecutionPolicy.AUTO,
                input_schema=UISetThemeArgs.model_json_schema(),
            ),
            UISetThemeArgs,
            _handle_ui_set_theme,
        ),
        RegisteredTool(
            ToolSpec(
                name="ui.set_privacy",
                category="ui",
                description="Toggle privacy blur masking across UI and voice summaries.",
                risk_class=RiskClass.UI_ONLY,
                default_policy=ExecutionPolicy.AUTO,
                input_schema=UIPrivacyArgs.model_json_schema(),
            ),
            UIPrivacyArgs,
            _handle_ui_set_privacy,
        ),
        RegisteredTool(
            ToolSpec(
                name="ui.refresh",
                category="ui",
                description="Refresh active view queries.",
                risk_class=RiskClass.UI_ONLY,
                default_policy=ExecutionPolicy.AUTO,
                input_schema=EmptyArgs.model_json_schema(),
            ),
            EmptyArgs,
            _handle_ui_refresh,
        ),
        RegisteredTool(
            ToolSpec(
                name="ui.close_overlay",
                category="ui",
                description="Close or minimize the JARVIS command console.",
                risk_class=RiskClass.UI_ONLY,
                default_policy=ExecutionPolicy.AUTO,
                input_schema=EmptyArgs.model_json_schema(),
            ),
            EmptyArgs,
            _handle_ui_close_overlay,
        ),

        # Personal Finance Reads & Analysis
        RegisteredTool(
            ToolSpec(
                name="expense.summary",
                category="personal_finance",
                description="Retrieve personal expense totals and category breakdown for a period.",
                examples=["How much did I spend this month?"],
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                input_schema=ExpenseSummaryArgs.model_json_schema(),
            ),
            ExpenseSummaryArgs,
            _handle_expense_summary,
        ),
        RegisteredTool(
            ToolSpec(
                name="expense.compare_monthly",
                category="personal_finance",
                description="Compare monthly spending across two periods and emit a comparison chart.",
                examples=["Compare spending with last month"],
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                input_schema=ExpenseCompareArgs.model_json_schema(),
            ),
            ExpenseCompareArgs,
            _handle_expense_compare_monthly,
        ),
        RegisteredTool(
            ToolSpec(
                name="budget.list",
                category="budgets",
                description="List monthly category budgets and savings pots with utilization.",
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                input_schema=EmptyArgs.model_json_schema(),
            ),
            EmptyArgs,
            _handle_budget_list,
        ),
        RegisteredTool(
            ToolSpec(
                name="subscription.list",
                category="subscriptions",
                description="List active recurring subscriptions, monthly burn, and upcoming due bills.",
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                input_schema=EmptyArgs.model_json_schema(),
            ),
            EmptyArgs,
            _handle_subscription_list,
        ),
        RegisteredTool(
            ToolSpec(
                name="goal.list",
                category="goals",
                description="List active financial goals with inflation-adjusted projections.",
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                input_schema=EmptyArgs.model_json_schema(),
            ),
            EmptyArgs,
            _handle_goal_list,
        ),
        RegisteredTool(
            ToolSpec(
                name="goal.reverse_plan",
                category="goals",
                description="Run constrained reverse goal planning optimizer on an active goal.",
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                input_schema=ReverseGoalArgs.model_json_schema(),
            ),
            ReverseGoalArgs,
            _handle_goal_reverse_plan,
        ),
        RegisteredTool(
            ToolSpec(
                name="simulation.fire",
                category="simulations",
                description="Run Monte Carlo FIRE baseline simulation with explicit data completeness status.",
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                input_schema=EmptyArgs.model_json_schema(),
            ),
            EmptyArgs,
            _handle_fire_simulation,
        ),

        # Personal Finance Mutations (Human Approval Required)
        RegisteredTool(
            ToolSpec(
                name="expense.commit_create",
                category="personal_finance",
                description="Record an individual expense via the validated expense router (with anomaly detection).",
                examples=["Add ₹450 for dinner at Swiggy yesterday using UPI"],
                risk_class=RiskClass.ROUTINE_MUTATION,
                default_policy=ExecutionPolicy.APPROVAL_REQUIRED,
                idempotent=True,
                input_schema=ExpenseCreateArgs.model_json_schema(),
            ),
            ExpenseCreateArgs,
            _handle_expense_commit,
        ),
        RegisteredTool(
            ToolSpec(
                name="budget.commit_upsert",
                category="budgets",
                description="Create or update a monthly category budget limit.",
                examples=["Create a food budget of ₹5,000"],
                risk_class=RiskClass.ROUTINE_MUTATION,
                default_policy=ExecutionPolicy.APPROVAL_REQUIRED,
                idempotent=True,
                input_schema=BudgetUpsertArgs.model_json_schema(),
            ),
            BudgetUpsertArgs,
            _handle_budget_commit,
        ),
        RegisteredTool(
            ToolSpec(
                name="pot.commit_create",
                category="budgets",
                description="Create a new goal-oriented savings pot.",
                risk_class=RiskClass.ROUTINE_MUTATION,
                default_policy=ExecutionPolicy.APPROVAL_REQUIRED,
                idempotent=True,
                input_schema=SavingsPotCreateArgs.model_json_schema(),
            ),
            SavingsPotCreateArgs,
            _handle_pot_commit,
        ),
        RegisteredTool(
            ToolSpec(
                name="subscription.commit_mark_paid",
                category="subscriptions",
                description="Mark an active subscription paid and log its expense safely once.",
                risk_class=RiskClass.SENSITIVE_MUTATION,
                default_policy=ExecutionPolicy.APPROVAL_REQUIRED,
                idempotent=True,
                input_schema=SubscriptionMarkPaidArgs.model_json_schema(),
            ),
            SubscriptionMarkPaidArgs,
            _handle_subscription_mark_paid_commit,
        ),
        RegisteredTool(
            ToolSpec(
                name="goal.commit_create",
                category="goals",
                description="Create a tracked financial goal with target amount and horizon.",
                risk_class=RiskClass.ROUTINE_MUTATION,
                default_policy=ExecutionPolicy.APPROVAL_REQUIRED,
                idempotent=True,
                input_schema=GoalCreateArgs.model_json_schema(),
            ),
            GoalCreateArgs,
            _handle_goal_commit,
        ),

        # Business CFO, ML & Financial Twin (RBAC Authorized)
        RegisteredTool(
            ToolSpec(
                name="business.summary",
                category="business_cfo",
                description="Retrieve authorized business cash balance, revenue, expenses, and runway.",
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                requires_org=True,
                required_org_permission="read",
                input_schema=OrgReadArgs.model_json_schema(),
            ),
            OrgReadArgs,
            _handle_business_summary,
        ),
        RegisteredTool(
            ToolSpec(
                name="business.forecast",
                category="business_ml",
                description="Run 3-month rolling-backtested cashflow and revenue forecast.",
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                requires_org=True,
                required_org_permission="view_statements",
                input_schema=OrgReadArgs.model_json_schema(),
            ),
            OrgReadArgs,
            _handle_business_forecast,
        ),
        RegisteredTool(
            ToolSpec(
                name="business.invoice_delays",
                category="business_ml",
                description="Predict overdue probabilities and expected collection dates for open invoices.",
                examples=["Show my company's high-risk invoices"],
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                requires_org=True,
                required_org_permission="read",
                input_schema=OrgReadArgs.model_json_schema(),
            ),
            OrgReadArgs,
            _handle_business_invoice_delays,
        ),
        RegisteredTool(
            ToolSpec(
                name="business.anomalies",
                category="business_ml",
                description="Run Isolation Forest + MAD anomaly detection on recent business expenses.",
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                requires_org=True,
                required_org_permission="read",
                input_schema=OrgReadArgs.model_json_schema(),
            ),
            OrgReadArgs,
            _handle_business_anomalies,
        ),
        RegisteredTool(
            ToolSpec(
                name="business.ml_monitoring",
                category="business_ml",
                description="Inspect ML model versions, drift metrics, and lifecycle health.",
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                requires_org=True,
                required_org_permission="access_ai_cfo",
                input_schema=OrgReadArgs.model_json_schema(),
            ),
            OrgReadArgs,
            _handle_business_ml_monitoring,
        ),
        RegisteredTool(
            ToolSpec(
                name="business.stress_test",
                category="business_ml",
                description="Run combined business cash-shortage stress simulation.",
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                requires_org=True,
                required_org_permission="access_ai_cfo",
                input_schema=OrgReadArgs.model_json_schema(),
            ),
            OrgReadArgs,
            _handle_business_stress_test,
        ),
        RegisteredTool(
            ToolSpec(
                name="twin.simulate",
                category="financial_twin",
                description="Run Personal-Business Financial Twin simulation using extracted scenario parameters.",
                examples=["Can I withdraw ₹40k for 6 months if sales fall 15%?"],
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                requires_org=True,
                required_org_permission="access_ai_cfo",
                input_schema=TwinSimulateArgs.model_json_schema(),
            ),
            TwinSimulateArgs,
            _handle_twin_simulate,
        ),
        RegisteredTool(
            ToolSpec(
                name="report.monthly_review",
                category="reporting",
                description="Prepare an aggregated monthly business financial review across P&L, cashflow, AR risk, and stress test.",
                examples=["Prepare my monthly business review"],
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                requires_org=True,
                required_org_permission="view_statements",
                input_schema=OrgReadArgs.model_json_schema(),
            ),
            OrgReadArgs,
            _handle_report_monthly_review,
        ),
        RegisteredTool(
            ToolSpec(
                name="report.export",
                category="reporting",
                description="Trigger authorized CSV, PDF, or Excel download for an organization report.",
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                requires_org=True,
                required_org_permission="export",
                requires_frontend_ack=True,
                input_schema=UIDownloadReportArgs.model_json_schema(),
            ),
            UIDownloadReportArgs,
            _handle_report_export,
        ),
        RegisteredTool(
            ToolSpec(
                name="agent.delegate_specialist",
                category="orchestration",
                description="Delegate complex advisory questions to existing LangGraph specialist nodes.",
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                input_schema=SpecialistDelegateArgs.model_json_schema(),
            ),
            SpecialistDelegateArgs,
            _handle_agent_delegate,
        ),

        # Proactive Alert Rules
        RegisteredTool(
            ToolSpec(
                name="alert.list",
                category="alerts",
                description="List user-configured proactive monitoring alert rules.",
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                input_schema=EmptyArgs.model_json_schema(),
            ),
            EmptyArgs,
            _handle_alert_list,
        ),
        RegisteredTool(
            ToolSpec(
                name="alert.commit_create",
                category="alerts",
                description="Create a durable proactive financial alert rule (requires explicit confirmation).",
                examples=["Tell me if my cash runway drops below two months"],
                risk_class=RiskClass.ROUTINE_MUTATION,
                default_policy=ExecutionPolicy.APPROVAL_REQUIRED,
                idempotent=True,
                input_schema=AlertCreateArgs.model_json_schema(),
            ),
            AlertCreateArgs,
            _handle_alert_commit,
        ),

        # Optional Windows Desktop Companion (allowlisted only)
        RegisteredTool(
            ToolSpec(
                name="desktop.open_app",
                category="desktop_companion",
                description="Open an allowlisted local application via a paired Windows desktop companion.",
                examples=["Open Calculator on my PC"],
                risk_class=RiskClass.ROUTINE_MUTATION,
                default_policy=ExecutionPolicy.AUTO,
                requires_device=True,
                input_schema=DesktopOpenAppArgs.model_json_schema(),
            ),
            DesktopOpenAppArgs,
            _handle_desktop_open_app,
        ),
    ]
    from app.jarvis.tools.extended_tools import build_extended_tools
    entries.extend(build_extended_tools(RegisteredTool, _new_action, EmptyArgs))
    return {e.spec.name: e for e in entries}


TOOL_REGISTRY: dict[str, RegisteredTool] = _build_registry()


def get_tool(name: str) -> Optional[RegisteredTool]:
    return TOOL_REGISTRY.get(name)


def list_tool_specs() -> list[dict[str, Any]]:
    return [entry.spec.model_dump() for entry in TOOL_REGISTRY.values()]
