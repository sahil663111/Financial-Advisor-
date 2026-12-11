"""
LangChain + LangGraph Multi-Agent Financial Advisory Graph.

Architecture:
  START
    -> router_node (NLP + Intent classification -> chooses specialist path)
    -> [cashflow_budget_agent | portfolio_age_agent | tax_credit_agent | business_cfo_agent | financial_twin_agent]
    -> synthesizer_node (Unified LLM / deterministic executive synthesis)
    -> END

Connects Individual Finance, Business CFO ML (forecasting, invoice payment-delay,
credit risk, stress testing), and Personal-Business Financial Twin intelligence
into a single orchestrated graph with node-by-node execution tracing.
"""
import re
import time
from typing import Any, Literal, Optional, TypedDict

from bson import ObjectId

try:
    from langchain_core.messages import HumanMessage, SystemMessage
    from langchain_openai import ChatOpenAI
    from langgraph.graph import END, START, StateGraph
    _HAS_LANGGRAPH = True
except Exception:
    _HAS_LANGGRAPH = False
    HumanMessage = SystemMessage = ChatOpenAI = None
    END = START = StateGraph = None

from app.config import settings
from app.database import get_db
from app.individual.ai.tools.financial_tools import (
    get_budgets_and_pots_summary,
    get_credit_profile,
    get_financial_health,
    get_financial_summary,
    get_goals,
    get_investments,
    get_personalized_age_plan,
    get_subscriptions_summary,
)
from app.individual.ai_lab.nlp_engine import parse_financial_text
from app.business.ai.tools import tool_get_financial_summary
from app.business.ml.forecasting_service import generate_cashflow_forecast
from app.business.ml.invoice_delay_service import predict_open_invoices
from app.business.ml.credit_risk_service import calculate_credit_risk
from app.business.ml.stress_service import run_business_stress_test
from app.business.ml.schemas import StressTestRequest
from app.business.organizations.schemas import ROLE_PERMISSIONS
from app.twin.service import simulate_financial_twin
from app.twin.schemas import TwinSimulateRequest
from app.utils.llm import generate_text, is_gemini_provider, strip_think_tags


class AdvisorState(TypedDict):
    user_id: str
    org_id: Optional[str]
    query: str
    focus_mode: str  # AUTO | CASHFLOW | PORTFOLIO | TAX_CREDIT | BUSINESS | TWIN | FULL
    nlp_analysis: dict[str, Any]
    route: str
    cashflow_report: dict[str, Any]
    portfolio_report: dict[str, Any]
    tax_credit_report: dict[str, Any]
    business_report: dict[str, Any]
    twin_report: dict[str, Any]
    final_advice: str
    llm_model_used: str
    execution_trace: list[dict[str, Any]]


def _record_step(state: AdvisorState, node: str, status: str, t0: float, summary: str) -> list[dict[str, Any]]:
    trace = list(state.get("execution_trace") or [])
    trace.append({
        "node": node,
        "status": status,
        "duration_ms": round((time.perf_counter() - t0) * 1000, 1),
        "summary": summary,
    })
    return trace


async def _resolve_user_org_context(
    user_id: str,
    requested_org_id: Optional[str],
    required_permission: str = "access_ai_cfo",
) -> tuple[Optional[str], Optional[str], Optional[str]]:
    """
    Resolve and RBAC-authorize a user's organization for agent workflows.
    Never falls back to another org when an explicit `requested_org_id` is invalid or unauthorized.
    Returns `(org_id, role, error_code)`.
    """
    db = get_db()
    if db is None:
        return None, None, "DB_UNAVAILABLE"

    if requested_org_id is not None and str(requested_org_id).strip() != "":
        req_id = str(requested_org_id).strip()
        if not ObjectId.is_valid(req_id):
            return None, None, "INVALID_ORG_ID"
        org = await db.organizations.find_one({"_id": ObjectId(req_id), "is_active": True})
        if not org:
            return None, None, "ORG_NOT_FOUND"
        member = await db.org_members.find_one({"org_id": req_id, "user_id": user_id})
        if not member:
            return None, None, "UNAUTHORIZED_ORG"
        role = member.get("role", "")
        if required_permission and required_permission not in ROLE_PERMISSIONS.get(role, set()):
            return None, role, "PERMISSION_DENIED"
        return req_id, role, None

    # No explicit org_id requested -> pick the first active org where user holds required permission
    cursor = db.org_members.find({"user_id": user_id})
    has_any_membership = False
    async for member in cursor:
        has_any_membership = True
        role = member.get("role", "")
        if required_permission and required_permission not in ROLE_PERMISSIONS.get(role, set()):
            continue
        oid = str(member["org_id"])
        if ObjectId.is_valid(oid):
            org = await db.organizations.find_one({"_id": ObjectId(oid), "is_active": True})
            if org:
                return oid, role, None

    if has_any_membership:
        return None, None, "PERMISSION_DENIED"
    return None, None, "NO_ORGANIZATION"


def _parse_inr_number(num_str: str, suffix: str | None) -> float:
    val = float(num_str.replace(",", ""))
    suf = (suffix or "").lower()
    if suf in ("k", "thousand"):
        val *= 1_000.0
    elif suf in ("l", "lac", "lakh", "lakhs"):
        val *= 100_000.0
    elif suf in ("cr", "crore", "crores"):
        val *= 10_000_000.0
    return val


def _extract_twin_query_params(query: str, org_id: str) -> TwinSimulateRequest:
    """
    Extract owner withdrawal, new hire cost, horizon months, revenue shock, and invoice delay
    parameters from a natural-language query so Financial Twin runs reflect the asked scenario.
    """
    q = query.strip()
    withdrawal = 50_000.0
    hire_cost = 0.0
    revenue_shock_pct = 0.0
    invoice_delay_extra_days = 0
    personal_shock = 0.0
    horizon_months = 6

    amt_group = r"(?:₹|rs\.?|inr)?\s*(\d+(?:,\d+)*(?:\.\d+)?)\s*(k|thousand|l|lac|lakh|lakhs|cr|crore|crores)?"

    m_draw = re.search(
        rf"(?:withdraw(?:al)?|draw|take out|salary|pay myself)\s+(?:of|around|about|up to)?\s*{amt_group}",
        q,
        re.I,
    )
    if m_draw:
        withdrawal = _parse_inr_number(m_draw.group(1), m_draw.group(2))

    m_hire = re.search(
        rf"(?:hire|hiring|recruit|employ|add)\s+(?:(\d+|one|two|three|four|five|six|seven|eight|nine|ten|a|an)\s+)?(?:\w+\s+){{0,3}}?(?:at|for|of|salary)?\s*{amt_group}(?:\s*(?:each|per person|per employee|apiece))?",
        q,
        re.I,
    )
    if m_hire:
        head_raw = (m_hire.group(1) or "").lower()
        _HEAD_WORDS = {
            "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4,
            "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
        }
        headcount = _HEAD_WORDS[head_raw] if head_raw in _HEAD_WORDS else (int(head_raw) if head_raw.isdigit() else 1)
        per_unit = _parse_inr_number(m_hire.group(2), m_hire.group(3))
        is_each = bool(re.search(r"\b(?:each|per person|per employee|apiece)\b", q, re.I)) or headcount > 1
        hire_cost = per_unit * headcount if is_each else per_unit
        if not m_draw:
            withdrawal = 0.0

    m_rev = (
        re.search(r"(-?\d+(?:\.\d+)?)\s*%\s*(?:revenue|sales|income)?\s*(?:drop|fall|falls|decline|declines|dip|shock|cut)", q, re.I)
        or re.search(r"(?:revenue|sales|income)\s+(?:drop|drops|fall|falls|decline|declines|dip|dips|cut|cuts)(?:\s+by|\s+of)?\s*(-?\d+(?:\.\d+)?)\s*%", q, re.I)
    )
    if m_rev:
        pct = abs(float(m_rev.group(1)))
        revenue_shock_pct = max(-80.0, min(50.0, -pct))

    m_delay = re.search(r"(\d+)\s*(?:days?|d)\s*(?:extra\s+)?(?:delay|late|overdue)", q, re.I)
    if m_delay:
        invoice_delay_extra_days = max(0, min(90, int(m_delay.group(1))))

    _WORD_NUMS = {
        "three": 3, "four": 4, "five": 5, "six": 6,
        "seven": 7, "eight": 8, "nine": 9, "ten": 10,
        "eleven": 11, "twelve": 12,
    }
    m_months = re.search(r"\b(\d+|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\s*months?\b", q, re.I)
    if m_months:
        raw_m = m_months.group(1).lower()
        val_m = _WORD_NUMS[raw_m] if raw_m in _WORD_NUMS else int(raw_m)
        horizon_months = max(3, min(12, val_m))

    return TwinSimulateRequest(
        org_id=org_id,
        proposed_owner_withdrawal_monthly=max(0.0, round(withdrawal, 2)),
        proposed_new_hire_monthly=max(0.0, round(hire_cost, 2)),
        revenue_shock_pct=revenue_shock_pct,
        invoice_delay_extra_days=invoice_delay_extra_days,
        personal_expense_shock_monthly=personal_shock,
        horizon_months=horizon_months,
        create_proposals=False,
    )


async def router_node(state: AdvisorState) -> dict[str, Any]:
    t0 = time.perf_counter()
    query = state["query"]
    focus = (state.get("focus_mode") or "AUTO").upper()
    nlp_info = parse_financial_text(query)

    q_lower = query.lower()
    if focus in ("CASHFLOW", "PORTFOLIO", "TAX_CREDIT", "BUSINESS", "TWIN", "FULL"):
        route = focus
    elif any(k in q_lower for k in ("withdraw", "owner draw", "twin", "hire", "payroll and goal", "both")):
        route = "TWIN"
    elif any(k in q_lower for k in ("invoice", "receivable", "business", "cfo", "stress", "runway", "burn")):
        route = "BUSINESS"
    elif any(k in q_lower for k in ("budget", "spend", "expense", "subscription", "bill", "pot", "saving")):
        route = "CASHFLOW"
    elif any(k in q_lower for k in ("age", "risk", "portfolio", "stock", "sip", "invest", "retire", "glide")):
        route = "PORTFOLIO"
    elif any(k in q_lower for k in ("tax", "credit", "cibil", "loan", "emi", "debt")):
        route = "TAX_CREDIT"
    else:
        route = "FULL"

    trace = _record_step(
        state,
        "router_node",
        "completed",
        t0,
        f"Routed query to '{route}' pipeline (tokens: {len(nlp_info['tokens'])})",
    )
    return {"nlp_analysis": nlp_info, "route": route, "execution_trace": trace}


async def cashflow_budget_agent(state: AdvisorState) -> dict[str, Any]:
    t0 = time.perf_counter()
    uid = state["user_id"]
    summary = await get_financial_summary(uid)
    budgets = await get_budgets_and_pots_summary(uid)
    subs = await get_subscriptions_summary(uid)

    report = {
        "monthly_income": summary.get("monthly_income_inr", 0),
        "monthly_expenses": summary.get("monthly_expenses_inr", 0),
        "monthly_savings": summary.get("monthly_savings_inr", 0),
        "savings_rate_pct": summary.get("savings_rate_pct", 0),
        "budgets_count": len(budgets.get("budgets", [])),
        "budgets": budgets.get("budgets", []),
        "pots_count": len(budgets.get("savings_pots", [])),
        "monthly_subscription_burn": subs.get("monthly_burn_inr", 0),
        "active_subscriptions": subs.get("active_count", 0),
    }
    trace = _record_step(
        state,
        "cashflow_budget_agent",
        "completed",
        t0,
        f"Savings ₹{report['monthly_savings']:,.0f} ({report['savings_rate_pct']}%), {report['budgets_count']} budgets",
    )
    return {"cashflow_report": report, "execution_trace": trace}


async def portfolio_age_agent(state: AdvisorState) -> dict[str, Any]:
    t0 = time.perf_counter()
    uid = state["user_id"]
    inv = await get_investments(uid)
    age_plan = await get_personalized_age_plan(uid)
    goals = await get_goals(uid)

    report = {
        "portfolio_value": inv.get("total_value_inr", 0),
        "total_pnl": inv.get("total_pnl_inr", 0),
        "return_pct": inv.get("return_pct", 0),
        "holdings_count": inv.get("holdings_count", 0),
        "age": age_plan.get("age"),
        "risk_score": age_plan.get("risk_appetite_score"),
        "risk_label": age_plan.get("risk_label"),
        "target_allocation": age_plan.get("target_allocation"),
        "actual_allocation": age_plan.get("actual_allocation"),
        "goals_count": goals.get("count", 0),
    }
    trace = _record_step(
        state,
        "portfolio_age_agent",
        "completed",
        t0,
        f"Portfolio ₹{report['portfolio_value']:,.0f}, Age {report['age']} Risk Score {report['risk_score']}/100",
    )
    return {"portfolio_report": report, "execution_trace": trace}


async def tax_credit_agent(state: AdvisorState) -> dict[str, Any]:
    t0 = time.perf_counter()
    uid = state["user_id"]
    credit = await get_credit_profile(uid)
    health = await get_financial_health(uid)

    report = {
        "credit_score": credit.get("estimated_credit_score"),
        "credit_risk": credit.get("risk_category"),
        "monthly_emi": credit.get("monthly_emi_inr", 0),
        "total_loans": credit.get("total_loans_inr", 0),
        "utilization_pct": credit.get("credit_utilization_pct", 0),
        "health_score": health.get("score"),
    }
    trace = _record_step(
        state,
        "tax_credit_agent",
        "completed",
        t0,
        f"Credit {report['credit_score']} ({report['credit_risk']}), EMI ₹{report['monthly_emi']:,.0f}",
    )
    return {"tax_credit_report": report, "execution_trace": trace}


async def business_cfo_agent(state: AdvisorState) -> dict[str, Any]:
    t0 = time.perf_counter()
    db = get_db()
    org_id, role, err = await _resolve_user_org_context(
        state["user_id"], state.get("org_id"), required_permission="access_ai_cfo"
    )
    if not org_id or db is None:
        status = "forbidden" if err in ("UNAUTHORIZED_ORG", "PERMISSION_DENIED") else "skipped"
        report = {
            "available": False,
            "error": err or "NO_ORGANIZATION",
            "note": f"Business CFO access denied or unavailable ({err or 'NO_ORGANIZATION'}).",
        }
        trace = _record_step(state, "business_cfo_agent", status, t0, f"Org access {status}: {err}")
        return {"business_report": report, "execution_trace": trace}

    summary = await tool_get_financial_summary(org_id)
    forecast = await generate_cashflow_forecast(org_id, db, months_back=12, forecast_months=3)
    delays = await predict_open_invoices(org_id, db)
    credit_risk = await calculate_credit_risk(org_id, db)
    stress = await run_business_stress_test(org_id, StressTestRequest(), db)

    report = {
        "available": True,
        "org_id": org_id,
        "role": role,
        "cash_balance_inr": summary.get("current_cash_balance_inr", 0),
        "net_profit_inr": summary.get("net_profit_inr", 0),
        "credit_risk_score": credit_risk.score,
        "credit_risk_category": credit_risk.risk_category,
        "forecast_model": (forecast.model_metadata or {}).get("revenue_model"),
        "open_receivables_inr": delays.get("total_open_receivables", 0),
        "high_risk_receivables_inr": delays.get("high_risk_receivables", 0),
        "ml_avg_delay_days": delays.get("weighted_avg_predicted_delay_days", 0),
        "stress_min_cash_inr": stress.get("min_stressed_cash", 0),
        "stress_shortage_detected": stress.get("shortage_detected", False),
    }
    trace = _record_step(
        state,
        "business_cfo_agent",
        "completed",
        t0,
        f"Org Cash ₹{report['cash_balance_inr']:,.0f}, AR Delay {report['ml_avg_delay_days']}d, Stress Min ₹{report['stress_min_cash_inr']:,.0f}",
    )
    return {"business_report": report, "execution_trace": trace}


async def financial_twin_agent(state: AdvisorState) -> dict[str, Any]:
    t0 = time.perf_counter()
    db = get_db()
    uid = state["user_id"]
    org_id, role, err = await _resolve_user_org_context(
        uid, state.get("org_id"), required_permission="access_ai_cfo"
    )
    if not org_id or db is None:
        status = "forbidden" if err in ("UNAUTHORIZED_ORG", "PERMISSION_DENIED") else "skipped"
        report = {
            "available": False,
            "error": err or "NO_ORGANIZATION",
            "note": f"Financial Twin organization access unavailable ({err or 'NO_ORGANIZATION'}).",
        }
        trace = _record_step(state, "financial_twin_agent", status, t0, f"Org access {status}: {err}")
        return {"twin_report": report, "execution_trace": trace}

    link = await db.twin_links.find_one({"user_id": uid, "org_id": org_id, "is_active": True})
    if not link:
        report = {"available": False, "org_id": org_id, "note": "Permissioned Financial Twin link not authorized yet."}
        trace = _record_step(state, "financial_twin_agent", "skipped", t0, "Twin link not authorized")
        return {"twin_report": report, "execution_trace": trace}

    twin_req = _extract_twin_query_params(state.get("query", ""), org_id)
    sim = await simulate_financial_twin(uid, twin_req, db)
    report = {
        "available": True,
        "org_id": org_id,
        "role": role,
        "scenario_params": {
            "proposed_owner_withdrawal_monthly": twin_req.proposed_owner_withdrawal_monthly,
            "proposed_new_hire_monthly": twin_req.proposed_new_hire_monthly,
            "revenue_shock_pct": twin_req.revenue_shock_pct,
            "invoice_delay_extra_days": twin_req.invoice_delay_extra_days,
            "horizon_months": twin_req.horizon_months,
        },
        "verdict": sim["verdict"],
        "verdict_summary": sim["verdict_summary"],
        "safe_withdrawal_recommended": sim["safe_withdrawal_recommended"],
        "safe_withdrawal_max": sim["safe_withdrawal_max"],
        "safety_buffer_required": sim["safety_buffer_required"],
        "assumptions": sim.get("assumptions", []),
        "data_completeness": sim.get("data_completeness", {}),
        "goal_impact": sim.get("goal_impact"),
    }
    trace = _record_step(
        state,
        "financial_twin_agent",
        "completed",
        t0,
        (
            f"Twin Verdict: {report['verdict']} "
            f"(Asked Draw: ₹{twin_req.proposed_owner_withdrawal_monthly:,.0f}/mo, "
            f"Hire: ₹{twin_req.proposed_new_hire_monthly:,.0f}/mo, "
            f"Safe Draw: ₹{report['safe_withdrawal_recommended']:,.0f}/mo)"
        ),
    )
    return {"twin_report": report, "execution_trace": trace}


async def synthesizer_node(state: AdvisorState) -> dict[str, Any]:
    t0 = time.perf_counter()
    context_payload = {
        "cashflow_budget": state.get("cashflow_report") or {},
        "portfolio_age_glide_path": state.get("portfolio_report") or {},
        "tax_credit_health": state.get("tax_credit_report") or {},
        "business_cfo_ml": state.get("business_report") or {},
        "personal_business_twin": state.get("twin_report") or {},
    }

    system_msg = (
        "You are an Indian Multi-Agent Financial Strategist orchestrated via LangGraph. "
        "Use ONLY the specialist agent reports provided below. Format numbers in Indian ₹ (lakhs/crores), "
        "give 3–4 crisp bullet takeaways and 2 concrete next actions."
    )
    human_msg = (
        f"User Question: {state['query']}\n"
        f"Activated Pipeline: {state['route']}\n\n"
        f"Specialist Agent Reports:\n{context_payload}"
    )

    advice_text = ""
    model_used = settings.LLM_MODEL

    try:
        if not is_gemini_provider() and _HAS_LANGGRAPH and ChatOpenAI is not None:
            llm_kwargs: dict[str, Any] = {
                "model": settings.LLM_MODEL,
                "base_url": settings.LLM_BASE_URL,
                "api_key": settings.LLM_API_KEY or "lm-studio",
                "timeout": 30.0,
                "max_tokens": 500,
            }
            if settings.LLM_REASONING_EFFORT:
                llm_kwargs["reasoning_effort"] = settings.LLM_REASONING_EFFORT
            llm = ChatOpenAI(**llm_kwargs)
            resp = await llm.ainvoke([
                SystemMessage(content=system_msg),
                HumanMessage(content=human_msg),
            ])
            advice_text = strip_think_tags(str(resp.content or ""))
        elif settings.LLM_API_KEY or settings.OPENROUTER_API_KEY:
            advice_text = await generate_text(human_msg, system_prompt=system_msg)
    except Exception as e:
        advice_text = ""
        model_used = f"deterministic-fallback ({type(e).__name__})"

    if not advice_text:
        cf = state.get("cashflow_report") or {}
        pf = state.get("portfolio_report") or {}
        tc = state.get("tax_credit_report") or {}
        bz = state.get("business_report") or {}
        tw = state.get("twin_report") or {}
        parts = ["### Multi-Agent Financial Synthesis (Offline Deterministic Mode)"]
        if cf:
            parts.append(
                f"- **Cashflow & Budgets:** Monthly savings ₹{cf.get('monthly_savings', 0):,.0f} "
                f"({cf.get('savings_rate_pct', 0)}% rate), {cf.get('budgets_count', 0)} active budgets, "
                f"recurring subscriptions burn ₹{cf.get('monthly_subscription_burn', 0):,.0f}/mo."
            )
        if pf:
            tgt = pf.get("target_allocation") or {}
            parts.append(
                f"- **Portfolio & Age Glide Path:** Portfolio ₹{pf.get('portfolio_value', 0):,.0f} "
                f"(+{pf.get('return_pct', 0)}%). At age {pf.get('age')}, risk score is {pf.get('risk_score')}/100 "
                f"with target {tgt.get('equity_pct')}% Equity / {tgt.get('debt_pct')}% Debt."
            )
        if tc:
            parts.append(
                f"- **Credit & Resilience:** Estimated credit score {tc.get('credit_score')} ({tc.get('credit_risk')}), "
                f"monthly EMI ₹{tc.get('monthly_emi', 0):,.0f}."
            )
        if bz.get("available"):
            parts.append(
                f"- **Business CFO ML:** Cash ₹{bz.get('cash_balance_inr', 0):,.0f}, Credit Risk {bz.get('credit_risk_score')}/1000, "
                f"Open AR ₹{bz.get('open_receivables_inr', 0):,.0f} (ML avg delay {bz.get('ml_avg_delay_days')}d), "
                f"Stress Test Min Cash ₹{bz.get('stress_min_cash_inr', 0):,.0f}."
            )
        if tw.get("available"):
            parts.append(
                f"- **Personal–Business Twin:** Verdict **{tw.get('verdict')}** — recommended safe draw "
                f"₹{tw.get('safe_withdrawal_recommended', 0):,.0f}/mo (max ₹{tw.get('safe_withdrawal_max', 0):,.0f}/mo)."
            )
        advice_text = "\n".join(parts)

    trace = _record_step(
        state,
        "synthesizer_node",
        "completed",
        t0,
        f"Synthesized advice via unified LLM ({model_used})",
    )
    return {"final_advice": advice_text, "llm_model_used": model_used, "execution_trace": trace}


def _route_edge(state: AdvisorState) -> Literal[
    "cashflow_budget_agent", "portfolio_age_agent", "tax_credit_agent", "business_cfo_agent", "financial_twin_agent"
]:
    r = state.get("route", "FULL")
    if r == "PORTFOLIO":
        return "portfolio_age_agent"
    if r == "TAX_CREDIT":
        return "tax_credit_agent"
    if r == "BUSINESS":
        return "business_cfo_agent"
    if r == "TWIN":
        return "financial_twin_agent"
    return "cashflow_budget_agent"


def _after_cashflow(state: AdvisorState) -> Literal["portfolio_age_agent", "synthesizer_node"]:
    return "portfolio_age_agent" if state.get("route") == "FULL" else "synthesizer_node"


def _after_portfolio(state: AdvisorState) -> Literal["tax_credit_agent", "synthesizer_node"]:
    return "tax_credit_agent" if state.get("route") == "FULL" else "synthesizer_node"


def _after_tax(state: AdvisorState) -> Literal["business_cfo_agent", "synthesizer_node"]:
    return "business_cfo_agent" if state.get("route") == "FULL" else "synthesizer_node"


def _after_business(state: AdvisorState) -> Literal["financial_twin_agent", "synthesizer_node"]:
    return "financial_twin_agent" if state.get("route") in ("FULL", "BUSINESS") else "synthesizer_node"


def build_advisor_graph():
    if not _HAS_LANGGRAPH or StateGraph is None:
        return None
    builder = StateGraph(AdvisorState)
    builder.add_node("router_node", router_node)
    builder.add_node("cashflow_budget_agent", cashflow_budget_agent)
    builder.add_node("portfolio_age_agent", portfolio_age_agent)
    builder.add_node("tax_credit_agent", tax_credit_agent)
    builder.add_node("business_cfo_agent", business_cfo_agent)
    builder.add_node("financial_twin_agent", financial_twin_agent)
    builder.add_node("synthesizer_node", synthesizer_node)

    builder.add_edge(START, "router_node")
    builder.add_conditional_edges("router_node", _route_edge)
    builder.add_conditional_edges("cashflow_budget_agent", _after_cashflow)
    builder.add_conditional_edges("portfolio_age_agent", _after_portfolio)
    builder.add_conditional_edges("tax_credit_agent", _after_tax)
    builder.add_conditional_edges("business_cfo_agent", _after_business)
    builder.add_edge("financial_twin_agent", "synthesizer_node")
    builder.add_edge("synthesizer_node", END)
    return builder.compile()


_COMPILED_GRAPH = build_advisor_graph()


async def _run_fallback_graph(state: AdvisorState) -> AdvisorState:
    state.update(await router_node(state))
    route = state.get("route", "FULL")
    if route == "PORTFOLIO":
        state.update(await portfolio_age_agent(state))
    elif route == "TAX_CREDIT":
        state.update(await tax_credit_agent(state))
    elif route == "CASHFLOW":
        state.update(await cashflow_budget_agent(state))
    elif route == "BUSINESS":
        state.update(await business_cfo_agent(state))
        state.update(await financial_twin_agent(state))
    elif route == "TWIN":
        state.update(await financial_twin_agent(state))
    else:
        state.update(await cashflow_budget_agent(state))
        state.update(await portfolio_age_agent(state))
        state.update(await tax_credit_agent(state))
        state.update(await business_cfo_agent(state))
        state.update(await financial_twin_agent(state))
    state.update(await synthesizer_node(state))
    return state


async def run_langgraph_advisor(
    user_id: str,
    query: str,
    focus_mode: str = "AUTO",
    org_id: Optional[str] = None,
) -> dict[str, Any]:
    """Execute the compiled LangGraph multi-agent workflow and return state + trace."""
    t_total = time.perf_counter()
    initial_state: AdvisorState = {
        "user_id": user_id,
        "org_id": org_id,
        "query": query,
        "focus_mode": focus_mode,
        "nlp_analysis": {},
        "route": "FULL",
        "cashflow_report": {},
        "portfolio_report": {},
        "tax_credit_report": {},
        "business_report": {},
        "twin_report": {},
        "final_advice": "",
        "llm_model_used": settings.LLM_MODEL,
        "execution_trace": [],
    }
    if _COMPILED_GRAPH is not None:
        result = await _COMPILED_GRAPH.ainvoke(initial_state)
    else:
        result = await _run_fallback_graph(initial_state)

    return {
        "query": query,
        "route": result["route"],
        "llm_model_used": result["llm_model_used"],
        "total_duration_ms": round((time.perf_counter() - t_total) * 1000, 1),
        "nlp_analysis": result["nlp_analysis"],
        "specialist_reports": {
            "cashflow_budget": result.get("cashflow_report") or None,
            "portfolio_age": result.get("portfolio_report") or None,
            "tax_credit": result.get("tax_credit_report") or None,
            "business_cfo": result.get("business_report") or None,
            "financial_twin": result.get("twin_report") or None,
        },
        "final_advice": result["final_advice"],
        "execution_trace": result["execution_trace"],
        "graph_topology": {
            "nodes": [
                "router_node",
                "cashflow_budget_agent",
                "portfolio_age_agent",
                "tax_credit_agent",
                "business_cfo_agent",
                "financial_twin_agent",
                "synthesizer_node",
            ],
            "edges": [
                ["START", "router_node"],
                ["router_node", "cashflow_budget_agent | portfolio_age_agent | tax_credit_agent | business_cfo_agent | financial_twin_agent"],
                ["cashflow_budget_agent", "portfolio_age_agent (if FULL) / synthesizer_node"],
                ["portfolio_age_agent", "tax_credit_agent (if FULL) / synthesizer_node"],
                ["tax_credit_agent", "business_cfo_agent (if FULL) / synthesizer_node"],
                ["business_cfo_agent", "financial_twin_agent (if FULL/BUSINESS) / synthesizer_node"],
                ["financial_twin_agent", "synthesizer_node"],
                ["synthesizer_node", "END"],
            ],
        },
    }
