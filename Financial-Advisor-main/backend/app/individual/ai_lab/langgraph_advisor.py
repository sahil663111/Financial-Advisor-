"""
LangChain + LangGraph Multi-Agent Financial Advisory Graph.

Architecture:
  START
    -> router_node (NLP + Intent classification -> chooses specialist path)
    -> [cashflow_budget_agent | portfolio_age_agent | tax_credit_agent]
    -> synthesizer_node (LangChain ChatOpenAI / Gemini executive synthesis)
    -> END

Returns the final personalized advice AND the full node-by-node execution trace
so the UI can visualize the LangGraph state transitions live.
"""
from datetime import datetime
import time
from typing import Any, Literal, TypedDict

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
from app.utils.llm import is_gemini_provider, strip_think_tags


class AdvisorState(TypedDict):
    user_id: str
    query: str
    focus_mode: str  # AUTO | CASHFLOW | PORTFOLIO | TAX_CREDIT | FULL
    nlp_analysis: dict[str, Any]
    route: str
    cashflow_report: dict[str, Any]
    portfolio_report: dict[str, Any]
    tax_credit_report: dict[str, Any]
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


async def router_node(state: AdvisorState) -> dict[str, Any]:
    t0 = time.perf_counter()
    query = state["query"]
    focus = (state.get("focus_mode") or "AUTO").upper()
    nlp_info = parse_financial_text(query)

    q_lower = query.lower()
    if focus in ("CASHFLOW", "PORTFOLIO", "TAX_CREDIT", "FULL"):
        route = focus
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


async def synthesizer_node(state: AdvisorState) -> dict[str, Any]:
    t0 = time.perf_counter()
    context_payload = {
        "cashflow_budget": state.get("cashflow_report") or {},
        "portfolio_age_glide_path": state.get("portfolio_report") or {},
        "tax_credit_health": state.get("tax_credit_report") or {},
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

    if not is_gemini_provider() and _HAS_LANGGRAPH and ChatOpenAI is not None:
        try:
            llm_kwargs: dict[str, Any] = {
                "model": settings.LLM_MODEL,
                "base_url": settings.LLM_BASE_URL,
                "api_key": settings.LLM_API_KEY or "lm-studio",
                "timeout": 45.0,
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
        except Exception as e:
            advice_text = ""
            model_used = f"deterministic-fallback ({type(e).__name__})"

    if not advice_text:
        # Deterministic LangGraph fallback if local LLM server is unreachable
        cf = state.get("cashflow_report") or {}
        pf = state.get("portfolio_report") or {}
        tc = state.get("tax_credit_report") or {}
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
        advice_text = "\n".join(parts)

    trace = _record_step(
        state,
        "synthesizer_node",
        "completed",
        t0,
        f"Synthesized advice via LangChain ({model_used})",
    )
    return {"final_advice": advice_text, "llm_model_used": model_used, "execution_trace": trace}


def _route_edge(state: AdvisorState) -> Literal["cashflow_budget_agent", "portfolio_age_agent", "tax_credit_agent"]:
    r = state.get("route", "FULL")
    if r == "PORTFOLIO":
        return "portfolio_age_agent"
    if r == "TAX_CREDIT":
        return "tax_credit_agent"
    return "cashflow_budget_agent"


def _after_cashflow(state: AdvisorState) -> Literal["portfolio_age_agent", "synthesizer_node"]:
    return "portfolio_age_agent" if state.get("route") == "FULL" else "synthesizer_node"


def _after_portfolio(state: AdvisorState) -> Literal["tax_credit_agent", "synthesizer_node"]:
    return "tax_credit_agent" if state.get("route") == "FULL" else "synthesizer_node"


def build_advisor_graph():
    if not _HAS_LANGGRAPH or StateGraph is None:
        return None
    builder = StateGraph(AdvisorState)
    builder.add_node("router_node", router_node)
    builder.add_node("cashflow_budget_agent", cashflow_budget_agent)
    builder.add_node("portfolio_age_agent", portfolio_age_agent)
    builder.add_node("tax_credit_agent", tax_credit_agent)
    builder.add_node("synthesizer_node", synthesizer_node)

    builder.add_edge(START, "router_node")
    builder.add_conditional_edges("router_node", _route_edge)
    builder.add_conditional_edges("cashflow_budget_agent", _after_cashflow)
    builder.add_conditional_edges("portfolio_age_agent", _after_portfolio)
    builder.add_edge("tax_credit_agent", "synthesizer_node")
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
    else:
        state.update(await cashflow_budget_agent(state))
        state.update(await portfolio_age_agent(state))
        state.update(await tax_credit_agent(state))
    state.update(await synthesizer_node(state))
    return state


async def run_langgraph_advisor(user_id: str, query: str, focus_mode: str = "AUTO") -> dict[str, Any]:
    """Execute the compiled LangGraph multi-agent workflow and return state + trace."""
    t_total = time.perf_counter()
    initial_state: AdvisorState = {
        "user_id": user_id,
        "query": query,
        "focus_mode": focus_mode,
        "nlp_analysis": {},
        "route": "FULL",
        "cashflow_report": {},
        "portfolio_report": {},
        "tax_credit_report": {},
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
        },
        "final_advice": result["final_advice"],
        "execution_trace": result["execution_trace"],
        "graph_topology": {
            "nodes": [
                "router_node",
                "cashflow_budget_agent",
                "portfolio_age_agent",
                "tax_credit_agent",
                "synthesizer_node",
            ],
            "edges": [
                ["START", "router_node"],
                ["router_node", "cashflow_budget_agent"],
                ["router_node", "portfolio_age_agent"],
                ["router_node", "tax_credit_agent"],
                ["cashflow_budget_agent", "portfolio_age_agent (if FULL) / synthesizer_node"],
                ["portfolio_age_agent", "tax_credit_agent (if FULL) / synthesizer_node"],
                ["tax_credit_agent", "synthesizer_node"],
                ["synthesizer_node", "END"],
            ],
        },
    }
