"""
Extended Typed Tool Registry entries for JARVIS Financial OS.

Adds 19 domain-specific tools across personal finance (income, net worth/debt strategy,
investments, tax regime estimation, credit & financial health, recurring ML detection,
age-based recommendations, SIP/EMI calculator, emergency fund stress check) and business
operations (invoices/receivables aging, invoice creation with accounting posting,
GST summary, health + credit risk, trial balance, ML bank reconciliation, payroll summary).
"""
from datetime import datetime, timedelta
import math
from typing import Any, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field

from app.jarvis.schemas import ExecutionPolicy, RiskClass, ToolSpec


# ── Strict Tool Input Schemas (extra="forbid") ────────────────────────────────

class IncomeCreateArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str = Field(default="SALARY", min_length=2, max_length=40)
    amount: float = Field(..., gt=0.0, le=50_000_000.0)
    frequency: Literal["MONTHLY", "WEEKLY", "QUARTERLY", "YEARLY", "ONE_TIME"] = "MONTHLY"
    description: str = Field(..., min_length=2, max_length=200)
    date: str = Field(default_factory=lambda: datetime.utcnow().strftime("%Y-%m-%d"))


class NetWorthArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    extra_monthly: float = Field(default=0.0, ge=0.0, le=10_000_000.0)


class InvestmentCreateArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    asset_type: Literal["STOCKS", "MUTUAL_FUNDS", "ETF", "FD", "GOLD", "BONDS", "CRYPTO", "OTHER"] = "MUTUAL_FUNDS"
    name: str = Field(..., min_length=2, max_length=120)
    symbol: Optional[str] = Field(default=None, max_length=24)
    quantity: float = Field(..., gt=0.0, le=1_000_000_000.0)
    purchase_price: float = Field(..., gt=0.0, le=100_000_000.0)
    current_price: Optional[float] = Field(default=None, gt=0.0, le=100_000_000.0)
    purchase_date: str = Field(default_factory=lambda: datetime.utcnow().strftime("%Y-%m-%d"))
    notes: Optional[str] = Field(default=None, max_length=300)


class TaxEstimateArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    financial_year: str = Field(default="2024-25", max_length=16)
    gross_income: Optional[float] = Field(default=None, ge=0.0, le=500_000_000.0)
    deductions_80c: Optional[float] = Field(default=None, ge=0.0, le=500_000.0)
    deductions_80d: Optional[float] = Field(default=None, ge=0.0, le=500_000.0)
    other_deductions: Optional[float] = Field(default=None, ge=0.0, le=5_000_000.0)
    home_loan_interest: Optional[float] = Field(default=None, ge=0.0, le=5_000_000.0)
    hra_exemption: Optional[float] = Field(default=None, ge=0.0, le=5_000_000.0)


class SubscriptionCreateArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(..., min_length=2, max_length=120)
    amount: float = Field(..., gt=0.0, le=5_000_000.0)
    category: str = Field(default="BILLS", min_length=2, max_length=32)
    billing_cycle: Literal["MONTHLY", "QUARTERLY", "YEARLY"] = "MONTHLY"
    next_due_date: Optional[str] = Field(default=None, max_length=32)
    payment_method: str = Field(default="UPI", min_length=2, max_length=32)
    auto_pay: bool = True
    notes: Optional[str] = Field(default=None, max_length=240)


class PersonalizedPlanArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    age: Optional[int] = Field(default=None, ge=18, le=90)
    retirement_age: Optional[int] = Field(default=None, ge=40, le=80)
    risk_preference: Optional[Literal["CONSERVATIVE", "MODERATE", "AGGRESSIVE"]] = None


class CalculatorArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["SIP", "GOAL_SIP", "EMI"] = "SIP"
    amount: float = Field(..., gt=0.0, le=500_000_000.0)
    annual_rate_pct: float = Field(default=12.0, gt=0.0, le=50.0)
    years: float = Field(default=10.0, gt=0.0, le=50.0)
    extra_monthly_prepayment: float = Field(default=0.0, ge=0.0, le=10_000_000.0)


class EmergencyFundArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target_months: int = Field(default=6, ge=3, le=24)
    monthly_essential_expense: Optional[float] = Field(default=None, gt=0.0, le=50_000_000.0)


class BusinessInvoicesListArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    org_id: Optional[str] = None
    status: Optional[Literal["DRAFT", "SENT", "PARTIALLY_PAID", "PAID", "OVERDUE", "CANCELLED"]] = None
    search: Optional[str] = Field(default=None, max_length=80)
    limit: int = Field(default=20, ge=1, le=50)


class BusinessInvoiceCreateArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    org_id: Optional[str] = None
    customer_id: Optional[str] = Field(default=None, max_length=64)
    customer_name: Optional[str] = Field(default=None, max_length=120)
    item_description: str = Field(..., min_length=2, max_length=200)
    quantity: float = Field(default=1.0, gt=0.0, le=100_000.0)
    unit_price: float = Field(..., gt=0.0, le=100_000_000.0)
    gst_rate_pct: float = Field(default=18.0, ge=0.0, le=28.0)
    due_days: int = Field(default=30, ge=0, le=365)
    notes: Optional[str] = Field(default=None, max_length=300)


class BusinessGSTArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    org_id: Optional[str] = None
    months: int = Field(default=1, ge=1, le=12)


class BusinessOrgOnlyArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    org_id: Optional[str] = None


class BusinessReconcileArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    org_id: Optional[str] = None
    amount: float = Field(..., gt=0.0, le=500_000_000.0)
    description: str = Field(..., min_length=2, max_length=240)
    direction: Literal["CREDIT", "DEBIT"] = "CREDIT"
    date: str = Field(default_factory=lambda: datetime.utcnow().strftime("%Y-%m-%d"))
    limit: int = Field(default=5, ge=1, le=15)


class BusinessPayrollArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    org_id: Optional[str] = None
    limit: int = Field(default=6, ge=1, le=24)


# ── Pure Deterministic Helpers ────────────────────────────────────────────────

def compute_sip_and_loan(args: CalculatorArgs) -> tuple[dict[str, Any], list[dict[str, Any]], str]:
    """Compute SIP maturity, Goal-to-SIP target, or Loan EMI + prepayment impact."""
    months = max(1, int(round(args.years * 12)))
    monthly_rate = (args.annual_rate_pct / 100.0) / 12.0

    if args.mode == "SIP":
        monthly_sip = args.amount
        fv = monthly_sip * (((1 + monthly_rate) ** months - 1) / monthly_rate) * (1 + monthly_rate)
        invested = monthly_sip * months
        gain = fv - invested
        yearly_rows = []
        total_years = max(1, math.ceil(args.years))
        for yr in range(1, total_years + 1):
            m_yr = min(months, yr * 12)
            yr_inv = monthly_sip * m_yr
            yr_fv = monthly_sip * (((1 + monthly_rate) ** m_yr - 1) / monthly_rate) * (1 + monthly_rate)
            yearly_rows.append({"label": f"Yr {yr}", "Invested": round(yr_inv, 0), "Corpus": round(yr_fv, 0)})
        result = {
            "mode": "SIP",
            "monthly_sip": round(monthly_sip, 2),
            "years": args.years,
            "annual_rate_pct": args.annual_rate_pct,
            "total_invested": round(invested, 2),
            "estimated_returns": round(gain, 2),
            "maturity_value": round(fv, 2),
        }
        summary = (
            f"SIP of ₹{monthly_sip:,.0f}/month for {args.years:g} yr(s) at {args.annual_rate_pct:g}% "
            f"grows ₹{invested:,.0f} invested into ₹{fv:,.0f} (gain ₹{gain:,.0f})."
        )
        return result, yearly_rows[:12], summary

    if args.mode == "GOAL_SIP":
        target = args.amount
        factor = (((1 + monthly_rate) ** months - 1) / monthly_rate) * (1 + monthly_rate)
        req_sip = target / factor if factor > 0 else target / months
        invested = req_sip * months
        result = {
            "mode": "GOAL_SIP",
            "target_corpus": round(target, 2),
            "years": args.years,
            "annual_rate_pct": args.annual_rate_pct,
            "required_monthly_sip": round(req_sip, 2),
            "total_invested": round(invested, 2),
            "estimated_returns": round(max(0.0, target - invested), 2),
        }
        chart_rows = [
            {"label": "Total Invested", "Amount": round(invested, 0)},
            {"label": "Market Returns", "Amount": round(max(0.0, target - invested), 0)},
            {"label": "Target Corpus", "Amount": round(target, 0)},
        ]
        summary = (
            f"To reach ₹{target:,.0f} in {args.years:g} yr(s) at {args.annual_rate_pct:g}%, "
            f"start a monthly SIP of ₹{req_sip:,.0f}."
        )
        return result, chart_rows, summary

    # EMI / Loan Amortization with optional extra monthly prepayment
    principal = args.amount
    pow_factor = (1 + monthly_rate) ** months
    emi = principal * monthly_rate * pow_factor / (pow_factor - 1)
    baseline_total_payable = emi * months
    baseline_interest = baseline_total_payable - principal

    bal = principal
    actual_months = 0
    actual_interest = 0.0
    extra = args.extra_monthly_prepayment
    while bal > 0.01 and actual_months < months * 2:
        actual_months += 1
        interest_m = bal * monthly_rate
        payment = min(bal + interest_m, emi + extra)
        actual_interest += interest_m
        bal = max(0.0, bal + interest_m - payment)

    interest_saved = max(0.0, baseline_interest - actual_interest)
    months_saved = max(0, months - actual_months)
    result = {
        "mode": "EMI",
        "principal": round(principal, 2),
        "annual_rate_pct": args.annual_rate_pct,
        "tenure_months": months,
        "monthly_emi": round(emi, 2),
        "baseline_total_interest": round(baseline_interest, 2),
        "baseline_total_payable": round(baseline_total_payable, 2),
        "extra_monthly_prepayment": round(extra, 2),
        "effective_months": actual_months,
        "effective_total_interest": round(actual_interest, 2),
        "interest_saved": round(interest_saved, 2),
        "months_saved": months_saved,
    }
    chart_rows = [
        {"label": "Principal", "Amount": round(principal, 0)},
        {"label": "Standard Interest", "Amount": round(baseline_interest, 0)},
    ]
    if extra > 0:
        chart_rows.append({"label": "With Prepayment Interest", "Amount": round(actual_interest, 0)})
    summary = f"Loan EMI on ₹{principal:,.0f} at {args.annual_rate_pct:g}% for {args.years:g} yr(s) is ₹{emi:,.0f}/month (interest ₹{baseline_interest:,.0f})."
    if extra > 0:
        summary += f" Adding ₹{extra:,.0f}/month prepayment saves ₹{interest_saved:,.0f} and {months_saved} month(s)."
    return result, chart_rows, summary


def build_extended_tools(RegisteredTool, make_action, EmptyArgs) -> list[Any]:
    """Construct and return the 19 extended RegisteredTool entries."""

    # ── Personal Finance Handlers ─────────────────────────────────────────────
    async def _handle_income_summary(args, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
        from app.individual.income.router import get_income_summary, list_income
        summary_data = await get_income_summary(current_user=user, db=db)
        entries = await list_income(current_user=user, db=db)
        this_m = float(summary_data.get("this_month_total", 0.0) or 0.0)
        last_m = float(summary_data.get("last_month_total", 0.0) or 0.0)
        return {
            "status": "SUCCEEDED",
            **summary_data,
            "entry_count": len(entries),
            "entries": entries[:10],
            "evidence": {"source": "db.income", "records_scanned": len(entries), "deterministic": True},
            "summary": f"Income this month: ₹{this_m:,.0f} (last month ₹{last_m:,.0f}) across {len(entries)} recorded stream(s).",
        }

    async def _handle_income_commit(args: IncomeCreateArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
        from app.individual.income.router import create_income
        from app.individual.expenses.schemas import CreateIncomeRequest
        req = CreateIncomeRequest(
            source=args.source.upper(),
            amount=args.amount,
            frequency=args.frequency,
            description=args.description,
            date=datetime.fromisoformat(args.date[:10]),
        )
        saved = await create_income(request=req, current_user=user, db=db)
        return {
            "status": "SUCCEEDED",
            "income": saved,
            "ui_actions": [make_action("ui.refresh", {"page_key": "income"}, requires_ack=False)],
            "summary": f"Recorded ₹{saved['amount']:,.0f} {saved['source']} income ({saved['description']}).",
        }

    async def _handle_net_worth_summary(args: NetWorthArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
        from app.individual.net_worth.router import get_net_worth_overview
        data = await get_net_worth_overview(extra_monthly=args.extra_monthly, current_user=user, db=db)
        s = data["summary"]
        dp = data["debt_payoff"]
        extra_note = ""
        if dp["baseline_months"] > 0 and args.extra_monthly > 0:
            extra_note = (
                f" Adding ₹{args.extra_monthly:,.0f}/month under Avalanche saves "
                f"₹{dp['avalanche']['interest_saved']:,.0f} ({dp['avalanche']['months_saved']} mo)."
            )
        return {
            "status": "SUCCEEDED",
            "net_worth_summary": s,
            "assets": data["assets"],
            "liabilities": data["liabilities"],
            "asset_breakdown": data["asset_breakdown"],
            "debt_payoff": dp,
            "evidence": {"source": "db.net_worth_items + db.investments", "deterministic": True},
            "summary": (
                f"Net worth: ₹{s['net_worth']:,.0f} "
                f"(Assets ₹{s['total_assets']:,.0f} — Liabilities ₹{s['total_liabilities']:,.0f}).{extra_note}"
            ),
        }

    async def _handle_portfolio_summary(args, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
        from app.individual.investments.router import get_portfolio
        data = await get_portfolio(current_user=user, db=db)
        s = data["summary"]
        alloc = data.get("allocation", [])
        chart_rows = [{"label": a["asset_type"], "Value": round(a["value"], 0)} for a in alloc[:8]]
        actions = []
        if chart_rows:
            actions.append(make_action("ui.show_chart", {
                "title": "Portfolio Asset Allocation",
                "chart_type": "bar",
                "unit": "INR",
                "period_label": "Current",
                "data": chart_rows,
            }, requires_ack=False))
        return {
            "status": "SUCCEEDED",
            "portfolio_summary": s,
            "holdings": data.get("holdings", []),
            "allocation": alloc,
            "ui_actions": actions,
            "evidence": {"source": "db.investments", "records_scanned": len(data.get("holdings", [])), "deterministic": True},
            "summary": (
                f"Portfolio value: ₹{s['total_value']:,.0f} vs ₹{s['total_invested']:,.0f} invested "
                f"(P&L {s['total_pnl']:+,.0f} INR, {s['return_pct']:+.2f}%)."
            ),
        }

    async def _handle_investment_commit(args: InvestmentCreateArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
        from app.individual.investments.router import HoldingRequest, add_holding
        curr_price = args.current_price or args.purchase_price
        req = HoldingRequest(
            asset_type=args.asset_type,
            name=args.name,
            symbol=args.symbol,
            quantity=args.quantity,
            purchase_price=args.purchase_price,
            purchase_date=datetime.fromisoformat(args.purchase_date[:10]),
            current_price=curr_price,
            notes=args.notes,
        )
        saved = await add_holding(request=req, current_user=user, db=db)
        total_val = round(args.quantity * curr_price, 2)
        return {
            "status": "SUCCEEDED",
            "holding": saved,
            "ui_actions": [make_action("ui.refresh", {"page_key": "portfolio"}, requires_ack=False)],
            "summary": f"Added {args.quantity:g} unit(s) of {args.name} ({args.asset_type}) valued at ₹{total_val:,.0f}.",
        }

    async def _handle_tax_estimate(args: TaxEstimateArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
        from app.individual.tax.router import TaxProfileRequest, calculate_tax
        profile = await db.tax_profiles.find_one({"user_id": user["_id"]}) or {}
        gross = args.gross_income
        source_note = "explicit input"
        if gross is None:
            if float(profile.get("gross_income") or 0.0) > 0:
                gross = float(profile["gross_income"])
                source_note = "saved tax profile"
            else:
                incomes = [d async for d in db.income.find({"user_id": user["_id"]})]
                monthly_est = sum(float(d.get("amount") or 0.0) for d in incomes)
                gross = round(monthly_est * 12, 2) if monthly_est > 0 else 0.0
                source_note = "annualized income records" if gross > 0 else "no income data"
        if gross <= 0:
            return {
                "status": "SUCCEEDED",
                "available": False,
                "summary": "No gross income found in your tax profile or income records. Specify an annual salary (e.g. 'Estimate tax on 15 lakh income') or save your tax profile.",
            }
        req = TaxProfileRequest(
            financial_year=args.financial_year,
            gross_income=gross,
            deductions_80c=args.deductions_80c if args.deductions_80c is not None else float(profile.get("deductions_80c") or 0.0),
            deductions_80d=args.deductions_80d if args.deductions_80d is not None else float(profile.get("deductions_80d") or 0.0),
            other_deductions=args.other_deductions if args.other_deductions is not None else float(profile.get("other_deductions") or 0.0),
            home_loan_interest=args.home_loan_interest if args.home_loan_interest is not None else float(profile.get("home_loan_interest") or 0.0),
            hra_exemption=args.hra_exemption if args.hra_exemption is not None else float(profile.get("hra_exemption") or 0.0),
        )
        res = await calculate_tax(request=req, current_user=user)
        old_t = float(res["old_regime"]["total_tax"])
        new_t = float(res["new_regime"]["total_tax"])
        chart_spec = {
            "title": f"Tax Comparison FY {args.financial_year}",
            "chart_type": "bar",
            "unit": "INR",
            "period_label": args.financial_year,
            "data": [
                {"label": "Old Regime", "Tax": round(old_t, 0)},
                {"label": "New Regime", "Tax": round(new_t, 0)},
            ],
        }
        return {
            "status": "SUCCEEDED",
            **res,
            "gross_income_used": gross,
            "income_source": source_note,
            "ui_actions": [make_action("ui.show_chart", chart_spec, requires_ack=False)],
            "chart": chart_spec,
            "evidence": {"source": source_note, "deterministic": True},
            "summary": (
                f"FY {args.financial_year} on ₹{gross:,.0f}: Old Regime tax ₹{old_t:,.0f} vs New Regime ₹{new_t:,.0f}. "
                f"Recommended: {res['recommended_regime']} Regime (saves ₹{res['tax_savings_by_switching']:,.0f})."
            ),
        }

    async def _handle_credit_health_check(args, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
        from app.individual.credit.router import get_credit_profile
        from app.individual.financial_health.router import compute_financial_health
        credit_prof = await get_credit_profile(current_user=user, db=db)
        health = await compute_financial_health(user["_id"], db)
        c_score = credit_prof.get("estimated_credit_score") if credit_prof.get("exists") else None
        credit_part = (
            f"Estimated credit score: {c_score} ({credit_prof.get('risk_category')})."
            if c_score is not None
            else "No saved credit profile yet."
        )
        return {
            "status": "SUCCEEDED",
            "credit_profile": credit_prof,
            "financial_health": health,
            "evidence": {"source": "db.credit_profiles + compute_financial_health", "deterministic": True},
            "summary": f"Financial Health Score: {health['score']}/100. {credit_part}",
        }

    async def _handle_subscription_detect_recurring(args, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
        from app.ml.recurring.detector import detect_recurring_expenses
        expenses = [d async for d in db.expenses.find({"user_id": user["_id"]}).sort("date", 1).limit(500)]
        detected = detect_recurring_expenses(expenses)
        patterns = detected.get("patterns") or detected.get("recurring") or []
        return {
            "status": "SUCCEEDED",
            "patterns": patterns,
            "recurring_summary": detected.get("summary"),
            "evidence": {"source": "ml.recurring.detector + db.expenses", "records_scanned": len(expenses)},
            "summary": f"Scanned {len(expenses)} expenses and detected {len(patterns)} recurring payment pattern(s).",
        }

    async def _handle_subscription_commit_create(args: SubscriptionCreateArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
        from app.individual.subscriptions.router import SubscriptionRequest, create_subscription
        due_dt = (
            datetime.fromisoformat(args.next_due_date[:10])
            if args.next_due_date
            else datetime.utcnow() + timedelta(days=30)
        )
        req = SubscriptionRequest(
            name=args.name,
            amount=args.amount,
            category=args.category.upper(),
            billing_cycle=args.billing_cycle,
            next_due_date=due_dt,
            payment_method=args.payment_method.upper(),
            auto_pay=args.auto_pay,
            notes=args.notes,
        )
        saved = await create_subscription(req=req, current_user=user, db=db)
        return {
            "status": "SUCCEEDED",
            "subscription": saved,
            "ui_actions": [make_action("ui.refresh", {"page_key": "subscriptions"}, requires_ack=False)],
            "summary": f"Created {args.billing_cycle.lower()} subscription '{args.name}' for ₹{args.amount:,.0f}.",
        }

    async def _handle_personalized_plan(args: PersonalizedPlanArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
        from app.individual.recommendations.planner import generate_personalized_plan
        plan = await generate_personalized_plan(
            user_id=user["_id"],
            db=db,
            age_override=args.age,
            retirement_age_override=args.retirement_age,
            risk_preference_override=args.risk_preference,
        )
        alloc = plan.get("allocation") or plan.get("recommended_allocation") or {}
        eq = alloc.get("equity_pct") or alloc.get("equity")
        eq_str = f" Target equity allocation: {eq}%." if eq is not None else ""
        return {
            "status": "SUCCEEDED",
            "plan": plan,
            "evidence": {"source": "generate_personalized_plan", "deterministic": True},
            "summary": f"Generated age-based personalized financial plan ({plan.get('risk_preference', 'MODERATE')} profile).{eq_str}",
        }

    async def _handle_calculator(args: CalculatorArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
        result, chart_rows, summary = compute_sip_and_loan(args)
        chart_spec = {
            "title": f"{args.mode} Calculator ({args.years:g} yr @ {args.annual_rate_pct:g}%)",
            "chart_type": "bar",
            "unit": "INR",
            "period_label": f"{args.years:g}y",
            "data": chart_rows,
        }
        return {
            "status": "SUCCEEDED",
            **result,
            "chart": chart_spec,
            "ui_actions": [make_action("ui.show_chart", chart_spec, requires_ack=False)],
            "evidence": {"source": "deterministic_compounding_amortization", "deterministic": True},
            "summary": summary,
        }

    async def _handle_emergency_fund_check(args: EmergencyFundArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
        from app.individual.net_worth.router import get_net_worth_overview
        from app.ml.emergency_buffer import size_dynamic_emergency_buffer

        nw = await get_net_worth_overview(extra_monthly=0.0, current_user=user, db=db)
        liquid = float(nw["summary"].get("liquid_assets", 0.0) or 0.0)
        monthly_emi = float(nw["summary"].get("total_monthly_emi", 0.0) or 0.0)
        incomes = [d async for d in db.income.find({"user_id": user["_id"]}).limit(200)]
        expenses = [d async for d in db.expenses.find({"user_id": user["_id"]}).limit(500)]

        buf = size_dynamic_emergency_buffer(
            liquid_assets=liquid,
            incomes=incomes,
            expenses=expenses,
            monthly_emi=monthly_emi,
            explicit_essential_expense=args.monthly_essential_expense,
            requested_months=args.target_months,
        )
        if not buf.get("available"):
            return {
                "status": "SUCCEEDED",
                **buf,
                "summary": f"Current liquid assets are ₹{liquid:,.0f}, but no monthly expense baseline exists. Provide monthly expenses (e.g. 'Check 6-month emergency fund for ₹40,000 monthly expenses').",
            }
        gap = buf["shortfall_inr"]
        surplus = buf["surplus_inr"]
        return {
            "status": "SUCCEEDED",
            **buf,
            "evidence": {"source": f"liquid_assets + {buf['expense_source']}", "model": buf["model_version"]},
            "summary": (
                f"Emergency fund covers {buf['coverage_months']} month(s) (₹{liquid:,.0f} liquid vs ₹{buf['target_corpus']:,.0f} for {buf['target_months']}m; "
                f"volatility-adjusted recommendation: {buf['recommended_months']}m, 6m shock survival {buf['shock_survival_prob_6m'] * 100:.0f}%). "
                + (f"Shortfall: ₹{gap:,.0f}." if gap > 0 else f"Surplus: ₹{surplus:,.0f}.")
            ),
        }

    async def _handle_budget_ml_forecast(args, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
        from app.individual.budgets.router import get_budgets_and_pots
        data = await get_budgets_and_pots(current_user=user, db=db)
        fc = data.get("ml_overrun_forecast") or {}
        high = fc.get("high_risk_categories") or []
        return {
            "status": "SUCCEEDED",
            **fc,
            "evidence": {"source": "BudgetOverrunForecaster + db.expenses + db.ind_budgets"},
            "summary": (
                f"Budget ML Forecast ({fc.get('model_version')}): {len(high)} category budget(s) at high overrun risk"
                + (f" ({', '.join(high)})." if high else " — all budgets on track.")
            ),
        }

    async def _handle_portfolio_ml_risk(args, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
        from app.individual.investments.router import get_portfolio_ml_risk
        risk = await get_portfolio_ml_risk(current_user=user, db=db)
        if not risk.get("has_holdings"):
            return {"status": "SUCCEEDED", **risk, "summary": "No holdings found to run portfolio ML risk clustering."}
        return {
            "status": "SUCCEEDED",
            **risk,
            "evidence": {"source": "portfolio_risk.analyzer + db.investments"},
            "summary": (
                f"Portfolio Risk ({risk['model_version']}): Volatility {risk['annualized_volatility_pct']}% | "
                f"95% 1m VaR ₹{risk['monthly_var_95_inr']:,.0f} | Diversification {risk['diversification_score']}/100 across {len(risk['clusters'])} cluster(s)."
            ),
        }

    async def _handle_business_customer_segments(args: BusinessOrgOnlyArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
        from app.business.ml.customer_segmentation import segment_customers
        seg = await segment_customers(org_id=org_id, db=db)
        conc = seg.get("concentration") or {}
        return {
            "status": "SUCCEEDED",
            **seg,
            "evidence": {"source": "kmeans-rfm-delay-v1 + db.biz_invoices", "org_id": org_id},
            "summary": (
                f"Segmented {seg.get('customer_count', 0)} customer(s); top customer share {conc.get('top_customer_share_pct', 0)}% "
                f"(concentration risk: {conc.get('concentration_risk', 'NONE')})."
            ),
        }

    async def _handle_business_duplicate_scan(args: BusinessOrgOnlyArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
        from app.ml.duplicate_detector import detect_duplicate_records
        exps = [doc async for doc in db.biz_expenses.find({"org_id": org_id, "status": {"$ne": "REJECTED"}}).sort("date", -1).limit(300)]
        invs = [doc async for doc in db.biz_invoices.find({"org_id": org_id, "status": {"$ne": "CANCELLED"}}).sort("issue_date", -1).limit(300)]
        exp_scan = detect_duplicate_records(exps, amount_key="amount", date_key="date")
        inv_scan = detect_duplicate_records(invs, amount_key="total_amount", date_key="issue_date")
        total_flags = exp_scan["duplicate_count"] + inv_scan["duplicate_count"]
        return {
            "status": "SUCCEEDED",
            "expenses_duplicate_scan": exp_scan,
            "invoices_duplicate_scan": inv_scan,
            "total_flagged_pairs": total_flags,
            "evidence": {"source": "tfidf-dedup-v1", "org_id": org_id},
            "summary": f"Scanned {exp_scan['records_scanned']} expenses & {inv_scan['records_scanned']} invoices; flagged {total_flags} potential duplicate pair(s).",
        }

    # ── Business CFO, Sales, Accounting, Payroll & ML Handlers ────────────────
    async def _handle_business_invoices_list(args: BusinessInvoicesListArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
        from app.business.sales.invoice_service import list_invoices
        from app.business.sales.receivables_service import get_receivables_aging
        invs = await list_invoices(org_id=org_id, db=db, limit=args.limit, status=args.status, search=args.search)
        aging = await get_receivables_aging(org_id=org_id, db=db)
        return {
            "status": "SUCCEEDED",
            "invoices": invs.get("data", []),
            "total": invs.get("total", 0),
            "receivables_aging": aging,
            "evidence": {"source": "db.biz_invoices", "org_id": org_id, "deterministic": True},
            "summary": (
                f"{invs.get('total', 0)} invoice(s) found. Total open receivables: "
                f"₹{aging.get('total_outstanding', 0):,.0f} (high-risk overdue: ₹{aging.get('high_risk_amount', 0):,.0f})."
            ),
        }

    async def _handle_business_create_invoice_commit(args: BusinessInvoiceCreateArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
        from app.business.sales.invoice_service import create_invoice
        from app.business.sales.schemas import CreateInvoiceRequest, InvoiceItemRequest
        from app.utils.exceptions import bad_request

        customer_id = args.customer_id
        if not customer_id and args.customer_name:
            cust = await db.biz_customers.find_one({
                "org_id": org_id,
                "is_active": True,
                "name": {"$regex": f"^{args.customer_name.strip()}$", "$options": "i"},
            })
            if not cust:
                cust = await db.biz_customers.find_one({
                    "org_id": org_id,
                    "is_active": True,
                    "name": {"$regex": args.customer_name.strip(), "$options": "i"},
                })
            if cust:
                customer_id = str(cust["_id"])
        if not customer_id:
            raise bad_request("Valid active customer_id or matching customer_name in the organization is required to create an invoice.")

        now = datetime.utcnow()
        req = CreateInvoiceRequest(
            customer_id=customer_id,
            issue_date=now,
            due_date=now + timedelta(days=args.due_days),
            items=[InvoiceItemRequest(
                description=args.item_description,
                quantity=args.quantity,
                unit_price=args.unit_price,
                gst_rate_pct=args.gst_rate_pct,
            )],
            notes=args.notes,
        )
        saved = await create_invoice(org_id=org_id, user_id=user["_id"], data=req, db=db)
        return {
            "status": "SUCCEEDED",
            "invoice": {
                "id": saved["_id"],
                "invoice_number": saved["invoice_number"],
                "customer_name": saved["customer_name"],
                "total_amount": saved["total_amount"],
                "total_gst": saved["total_gst"],
                "journal_entry_id": saved.get("journal_entry_id"),
            },
            "ui_actions": [make_action("ui.refresh", {"page_key": "business_invoices"}, requires_ack=False)],
            "summary": (
                f"Issued invoice {saved['invoice_number']} to {saved['customer_name']} for "
                f"₹{saved['total_amount']:,.0f} (incl. ₹{saved['total_gst']:,.0f} GST) and posted to ledger."
            ),
        }

    async def _handle_business_gst_summary(args: BusinessGSTArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
        from app.business.finance.gst_service import get_compliance_calendar, get_gst_summary
        now = datetime.utcnow()
        start = (now - timedelta(days=30 * args.months)).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        summary = await get_gst_summary(org_id=org_id, db=db, period_start=start, period_end=now)
        calendar = await get_compliance_calendar(org_id=org_id, db=db)
        return {
            "status": "SUCCEEDED",
            **summary,
            "compliance_calendar": calendar[:6],
            "evidence": {"source": "db.biz_invoices + db.biz_bills + db.biz_expenses", "org_id": org_id, "deterministic": True},
            "summary": (
                f"GST Summary: Output GST ₹{summary['output_gst']['total']:,.0f}, "
                f"Input ITC ₹{summary['input_itc']['total']:,.0f}, Net payable ₹{summary['net_liability']:,.0f}."
            ),
        }

    async def _handle_business_health_and_credit(args: BusinessOrgOnlyArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
        from app.business.finance.health_service import compute_business_health_score
        from app.business.ml.credit_risk_service import calculate_credit_risk
        health = await compute_business_health_score(org_id=org_id, db=db)
        credit = await calculate_credit_risk(org_id=org_id, db=db)
        credit_dict = credit.model_dump() if hasattr(credit, "model_dump") else credit
        return {
            "status": "SUCCEEDED",
            "health": health,
            "credit_risk": credit_dict,
            "evidence": {"source": "business_health_service + credit_risk_service", "org_id": org_id},
            "summary": (
                f"Business Health Score: {health.get('overall_score', health.get('score', 0))}/100 ({health.get('grade', health.get('status', 'N/A'))}); "
                f"Credit Risk: {credit_dict.get('risk_band', credit_dict.get('risk_level', 'N/A'))} (score {credit_dict.get('score', 0)}/100)."
            ),
        }

    async def _handle_business_trial_balance(args: BusinessOrgOnlyArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
        from app.business.accounting.trial_balance_service import get_trial_balance
        tb = await get_trial_balance(org_id=org_id, db=db)
        non_zero = [ln for ln in tb.get("lines", []) if ln["debit_balance"] > 0 or ln["credit_balance"] > 0]
        return {
            "status": "SUCCEEDED",
            **tb,
            "active_accounts_count": len(non_zero),
            "evidence": {"source": "double_entry_coa", "org_id": org_id, "deterministic": True},
            "summary": (
                f"Trial Balance ({'BALANCED' if tb['is_balanced'] else 'OUT OF BALANCE'}): "
                f"Debits ₹{tb['total_debits']:,.2f} vs Credits ₹{tb['total_credits']:,.2f} across {len(non_zero)} active account(s)."
            ),
        }

    async def _handle_business_reconcile_suggest(args: BusinessReconcileArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
        from app.business.ml.reconciliation_service import suggest_reconciliation_matches
        from app.business.ml.schemas import ReconciliationTransactionInput
        tx = ReconciliationTransactionInput(
            date=datetime.fromisoformat(args.date[:10]),
            amount=args.amount,
            description=args.description,
            direction=args.direction,
        )
        res = await suggest_reconciliation_matches(org_id=org_id, tx=tx, db=db, limit=args.limit)
        matches = res.get("suggestions", [])
        top = matches[0] if matches else None
        top_str = (
            f" Top match: {top.get('candidate_label')} (confidence {top.get('confidence', 0):.2f})."
            if top else " No candidate matches found."
        )
        return {
            "status": "SUCCEEDED",
            **res,
            "evidence": {"source": "ml.reconciliation_service", "org_id": org_id},
            "summary": f"Found {len(matches)} reconciliation candidate(s) for {args.direction} ₹{args.amount:,.0f} ('{args.description}').{top_str}",
        }

    async def _handle_business_payroll_summary(args: BusinessPayrollArgs, user: dict, org_id: Optional[str], db) -> dict[str, Any]:
        from app.business.payroll.payroll_service import list_payroll_runs
        runs = await list_payroll_runs(org_id=org_id, db=db, limit=args.limit)
        emp_count = await db.biz_employees.count_documents({"org_id": org_id, "is_active": True})
        latest = (runs.get("data") or [None])[0]
        latest_str = (
            f" Latest run: {latest.get('period_month')}/{latest.get('period_year')} "
            f"net payout ₹{float(latest.get('total_net', 0) or 0):,.0f} ({latest.get('status')})."
            if latest else " No payroll runs recorded yet."
        )
        return {
            "status": "SUCCEEDED",
            "active_employees": emp_count,
            **runs,
            "evidence": {"source": "db.payroll_runs + db.biz_employees", "org_id": org_id, "deterministic": True},
            "summary": f"Active employees: {emp_count}; {runs.get('total', 0)} payroll run(s) recorded.{latest_str}",
        }

    # ── Registry Entries ──────────────────────────────────────────────────────
    return [
        RegisteredTool(
            ToolSpec(
                name="income.summary",
                category="personal_finance",
                description="Summarize personal income streams, monthly total, and month-over-month change.",
                examples=["How much income did I earn this month?", "Show my income summary"],
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                input_schema=EmptyArgs.model_json_schema(),
            ),
            EmptyArgs,
            _handle_income_summary,
        ),
        RegisteredTool(
            ToolSpec(
                name="income.commit_create",
                category="personal_finance",
                description="Record a validated personal income entry (requires explicit human confirmation).",
                examples=["Log salary income of 120000 for tech corp"],
                risk_class=RiskClass.ROUTINE_MUTATION,
                default_policy=ExecutionPolicy.APPROVAL_REQUIRED,
                idempotent=True,
                input_schema=IncomeCreateArgs.model_json_schema(),
            ),
            IncomeCreateArgs,
            _handle_income_commit,
        ),
        RegisteredTool(
            ToolSpec(
                name="net_worth.summary",
                category="personal_finance",
                description="Calculate net worth, assets vs liabilities, and Snowball vs Avalanche debt payoff comparison.",
                examples=["What is my net worth?", "Compare avalanche vs snowball debt payoff with 5000 extra"],
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                input_schema=NetWorthArgs.model_json_schema(),
            ),
            NetWorthArgs,
            _handle_net_worth_summary,
        ),
        RegisteredTool(
            ToolSpec(
                name="investment.portfolio_summary",
                category="personal_finance",
                description="Summarize investment holdings, returns, profit/loss, and asset allocation chart.",
                examples=["Show my investment portfolio", "How are my holdings performing?"],
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                input_schema=EmptyArgs.model_json_schema(),
            ),
            EmptyArgs,
            _handle_portfolio_summary,
        ),
        RegisteredTool(
            ToolSpec(
                name="investment.commit_create",
                category="personal_finance",
                description="Add a validated investment holding (requires explicit human confirmation).",
                examples=["Add investment 10 units of Nifty 50 ETF at 250"],
                risk_class=RiskClass.ROUTINE_MUTATION,
                default_policy=ExecutionPolicy.APPROVAL_REQUIRED,
                idempotent=True,
                input_schema=InvestmentCreateArgs.model_json_schema(),
            ),
            InvestmentCreateArgs,
            _handle_investment_commit,
        ),
        RegisteredTool(
            ToolSpec(
                name="tax.estimate",
                category="tax",
                description="Estimate Indian FY 2024-25 Old vs New Regime income tax and render comparison chart.",
                examples=["Estimate my income tax on 15 lakh income", "Compare old vs new tax regime"],
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                input_schema=TaxEstimateArgs.model_json_schema(),
            ),
            TaxEstimateArgs,
            _handle_tax_estimate,
        ),
        RegisteredTool(
            ToolSpec(
                name="credit.health_check",
                category="personal_finance",
                description="Check personal Financial Health Score (0-100) and saved credit risk profile.",
                examples=["Check my financial health score and credit status"],
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                input_schema=EmptyArgs.model_json_schema(),
            ),
            EmptyArgs,
            _handle_credit_health_check,
        ),
        RegisteredTool(
            ToolSpec(
                name="subscription.detect_recurring",
                category="subscriptions",
                description="Run ML cadence detection on historical expenses to spot recurring payments and subscriptions.",
                examples=["Detect recurring expenses from my spending history"],
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                input_schema=EmptyArgs.model_json_schema(),
            ),
            EmptyArgs,
            _handle_subscription_detect_recurring,
        ),
        RegisteredTool(
            ToolSpec(
                name="subscription.commit_create",
                category="subscriptions",
                description="Add a recurring bill or subscription tracker entry (requires explicit human confirmation).",
                examples=["Add a monthly Netflix subscription of 649"],
                risk_class=RiskClass.ROUTINE_MUTATION,
                default_policy=ExecutionPolicy.APPROVAL_REQUIRED,
                idempotent=True,
                input_schema=SubscriptionCreateArgs.model_json_schema(),
            ),
            SubscriptionCreateArgs,
            _handle_subscription_commit_create,
        ),
        RegisteredTool(
            ToolSpec(
                name="plan.personalized_advice",
                category="planning",
                description="Generate an age-based personalized asset allocation glide path and action plan.",
                examples=["Show my personalized age-based financial plan"],
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                input_schema=PersonalizedPlanArgs.model_json_schema(),
            ),
            PersonalizedPlanArgs,
            _handle_personalized_plan,
        ),
        RegisteredTool(
            ToolSpec(
                name="calculator.sip_and_loan",
                category="planning",
                description="Calculate SIP wealth growth, Goal-to-SIP required investment, or Loan EMI with extra prepayment savings.",
                examples=["Calculate SIP of 15000 per month for 10 years at 12%", "Calculate EMI on 25 lakh loan for 20 years at 8.5%"],
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                input_schema=CalculatorArgs.model_json_schema(),
            ),
            CalculatorArgs,
            _handle_calculator,
        ),
        RegisteredTool(
            ToolSpec(
                name="emergency_fund.check",
                category="planning",
                description="Verify emergency fund coverage in months using liquid assets vs essential monthly expenses.",
                examples=["Check my 6 month emergency fund readiness"],
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                input_schema=EmergencyFundArgs.model_json_schema(),
            ),
            EmergencyFundArgs,
            _handle_emergency_fund_check,
        ),
        RegisteredTool(
            ToolSpec(
                name="business.invoices_list",
                category="business_cfo",
                description="List organization invoices and receivables aging buckets.",
                examples=["Show business invoices and overdue receivables"],
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                requires_org=True,
                org_permission="read",
                input_schema=BusinessInvoicesListArgs.model_json_schema(),
            ),
            BusinessInvoicesListArgs,
            _handle_business_invoices_list,
        ),
        RegisteredTool(
            ToolSpec(
                name="business.commit_create_invoice",
                category="business_cfo",
                description="Issue a GST-calculated client invoice with double-entry ledger posting (requires approval).",
                examples=["Create an invoice for Acme Corp for 25000 consulting services"],
                risk_class=RiskClass.SENSITIVE_MUTATION,
                default_policy=ExecutionPolicy.APPROVAL_REQUIRED,
                requires_org=True,
                org_permission="create",
                idempotent=True,
                input_schema=BusinessInvoiceCreateArgs.model_json_schema(),
            ),
            BusinessInvoiceCreateArgs,
            _handle_business_create_invoice_commit,
        ),
        RegisteredTool(
            ToolSpec(
                name="business.gst_summary",
                category="business_cfo",
                description="Compute business Output GST, Input Tax Credit (ITC), net GST payable, and filing calendar.",
                examples=["Show our business GST liability summary"],
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                requires_org=True,
                org_permission="view_statements",
                input_schema=BusinessGSTArgs.model_json_schema(),
            ),
            BusinessGSTArgs,
            _handle_business_gst_summary,
        ),
        RegisteredTool(
            ToolSpec(
                name="business.health_and_credit",
                category="business_ml",
                description="Evaluate organization Business Health Score and credit risk indicators.",
                examples=["Check business health score and credit risk"],
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                requires_org=True,
                org_permission="access_ai_cfo",
                input_schema=BusinessOrgOnlyArgs.model_json_schema(),
            ),
            BusinessOrgOnlyArgs,
            _handle_business_health_and_credit,
        ),
        RegisteredTool(
            ToolSpec(
                name="business.trial_balance",
                category="business_cfo",
                description="Verify double-entry accounting Trial Balance (debits vs credits) for the organization.",
                examples=["Check our accounting trial balance"],
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                requires_org=True,
                org_permission="view_statements",
                input_schema=BusinessOrgOnlyArgs.model_json_schema(),
            ),
            BusinessOrgOnlyArgs,
            _handle_business_trial_balance,
        ),
        RegisteredTool(
            ToolSpec(
                name="business.reconcile_suggest",
                category="business_ml",
                description="Match a bank transaction against open invoices, bills, and journals using ML similarity.",
                examples=["Reconcile bank credit of 15000 from Acme Consulting"],
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                requires_org=True,
                org_permission="read",
                input_schema=BusinessReconcileArgs.model_json_schema(),
            ),
            BusinessReconcileArgs,
            _handle_business_reconcile_suggest,
        ),
        RegisteredTool(
            ToolSpec(
                name="business.payroll_summary",
                category="business_cfo",
                description="Summarize active employee headcount and recent payroll runs.",
                examples=["Show business payroll summary and headcount"],
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                requires_org=True,
                org_permission="view_statements",
                input_schema=BusinessPayrollArgs.model_json_schema(),
            ),
            BusinessPayrollArgs,
            _handle_business_payroll_summary,
        ),
        RegisteredTool(
            ToolSpec(
                name="budget.ml_forecast",
                category="budgets",
                description="Predict mid-month personal category budget overruns using Ridge pace regression.",
                examples=["Forecast my budget overruns for this month"],
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                input_schema=EmptyArgs.model_json_schema(),
            ),
            EmptyArgs,
            _handle_budget_ml_forecast,
        ),
        RegisteredTool(
            ToolSpec(
                name="investment.ml_risk",
                category="personal_finance",
                description="Analyze portfolio correlation clusters, 95% 1-month VaR, volatility, and diversification score.",
                examples=["Analyze my portfolio risk and correlation clusters"],
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                input_schema=EmptyArgs.model_json_schema(),
            ),
            EmptyArgs,
            _handle_portfolio_ml_risk,
        ),
        RegisteredTool(
            ToolSpec(
                name="business.customer_segments",
                category="business_ml",
                description="Cluster business customers by payment speed and receivables concentration risk (KMeans + HHI).",
                examples=["Segment our business customers by payment behavior"],
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                requires_org=True,
                org_permission="read",
                input_schema=BusinessOrgOnlyArgs.model_json_schema(),
            ),
            BusinessOrgOnlyArgs,
            _handle_business_customer_segments,
        ),
        RegisteredTool(
            ToolSpec(
                name="business.duplicate_scan",
                category="business_ml",
                description="Scan business expenses and invoices for duplicate bills or split-approval patterns (TF-IDF).",
                examples=["Scan company expenses and invoices for duplicates"],
                risk_class=RiskClass.READ,
                default_policy=ExecutionPolicy.AUTO,
                requires_org=True,
                org_permission="read",
                input_schema=BusinessOrgOnlyArgs.model_json_schema(),
            ),
            BusinessOrgOnlyArgs,
            _handle_business_duplicate_scan,
        ),
    ]
