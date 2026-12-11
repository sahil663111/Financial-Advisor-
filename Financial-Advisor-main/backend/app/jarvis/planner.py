"""
JARVIS Hybrid Conversational & Task Planner.
Combines:
  1. First-class typed Dialogue Supervision (GREETING, SMALL_TALK, FINANCIAL_ADVICE,
     EXPLAIN_SCREEN, SLEEP, CANCEL, HELP, CLARIFICATION, UNSUPPORTED, FOLLOW_UP, CORRECTION, TASK_REQUEST)
  2. Fast deterministic intent/entity routing (never invoking financial tools for greetings/dialogue)
  3. Multi-turn context & suggested-budget resolution
  4. Optional structured LLM planner validated strictly against `TOOL_REGISTRY` (`extra="forbid"`)
"""
from datetime import datetime
import json
import re
from typing import Any, Optional

from app.config import settings
from app.jarvis.personality import JARVIS_PERSONA
from app.individual.ai_lab.langgraph_advisor import _extract_twin_query_params
from app.individual.ai_lab.nlp_engine import _extract_amount, parse_financial_text
from app.jarvis.schemas import (
    DialogueDecisionType,
    ExecutionPlan,
    FrontendContextEnvelope,
    PlannedStep,
)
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
    (("3d avatar", "financial avatar", "talking avatar", "avatar"), "avatar"),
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


def _user_first_name(user: Optional[dict[str, Any]], user_prefs: Optional[dict[str, Any]]) -> str:
    raw = ""
    if user_prefs and user_prefs.get("preferred_name"):
        raw = str(user_prefs["preferred_name"]).strip()
    elif user and user.get("full_name"):
        raw = str(user["full_name"]).strip()
    if not raw:
        return ""
    return raw.split()[0]


def _local_day_period(timezone_name: Optional[str]) -> str:
    try:
        from zoneinfo import ZoneInfo
        hr = datetime.now(ZoneInfo(timezone_name or "Asia/Kolkata")).hour
    except Exception:
        hr = datetime.now().hour
    return "morning" if hr < 12 else ("afternoon" if hr < 17 else "evening")


def build_deterministic_plan(
    *,
    raw_text: str,
    context: FrontendContextEnvelope,
    thread_context: dict[str, Any],
    feedback_rows: list[dict] | None = None,
    user: Optional[dict[str, Any]] = None,
    user_prefs: Optional[dict[str, Any]] = None,
) -> Optional[ExecutionPlan]:
    raw_clean = (raw_text or "").strip()
    text = strip_wake_prefix(raw_clean)
    q = text.lower().strip()
    q_clean = re.sub(r"[?!.,]+$", "", q).strip()
    turn_state = thread_context.get("turn_state") or {}
    first_name = _user_first_name(user, user_prefs)
    name_suffix = f", {first_name}" if first_name else ""
    day_period = _local_day_period(context.timezone)

    # Resolve only the immediately preceding, server-owned read-only offer.
    # This is never an approval path for a pending mutation.
    if (q_clean in {"yes", "yes please", "yes, please", "yes do that", "do that", "please do", "go ahead"}
            and turn_state.get("pending_read_offer") == "expense_compare"
            and not turn_state.get("pending_proposal")):
        return ExecutionPlan(
            intent="compare_monthly_spending", dialogue_mode=DialogueDecisionType.FOLLOW_UP,
            steps=[PlannedStep(step_id="s1", tool="expense.compare_monthly",
                arguments={"period_a": "this_month", "period_b": "last_month"},
                rationale="Run the read-only spending comparison just offered in this thread.")],
        )

    # ── 1. Conversational Greetings, Social & Lifecycle Controls (NEVER emit financial tools) ──
    if re.fullmatch(
        r"(?:hi(?:\s+there)?|hello(?:\s+there)?|hey(?:\s+there)?|yo|good\s+(?:morning|afternoon|evening)|namaste|are\s+you\s+(?:there|awake|ready|listening)|(?:hey|ok|hi(?:\s+there)?|hello(?:\s+there)?)\s+jarvis|jarvis)",
        q_clean,
    ):
        msg = f"Good {day_period}{name_suffix}. I'm here and ready to help with your finances or navigate Financial OS. How's your {day_period} going?"
        return ExecutionPlan(
            intent="dialogue_greeting",
            dialogue_mode=DialogueDecisionType.GREETING,
            direct_response=msg,
            spoken_response=f"Good {day_period}{name_suffix}. How can I help you today?",
            expecting_follow_up=True,
            steps=[],
        )

    if re.fullmatch(
        r"(?:how\s+are\s+you(?:\s+doing)?|how's\s+it\s+going|thank\s*you(?:\s+jarvis)?|thanks(?:\s+jarvis)?|appreciate\s+it|who\s+are\s+you|good\s+job|nice\s+work|great|cool)",
        q_clean,
    ):
        if "thank" in q_clean or "appreciate" in q_clean:
            msg = f"You're welcome{name_suffix}. Let me know if you'd like to check anything else."
        elif "who are you" in q_clean:
            msg = "I'm JARVIS, your voice and text Financial OS assistant. I can answer questions from your real financial data, explain options, navigate pages, and stage sensitive actions for your approval."
        else:
            msg = f"Ready to help{name_suffix}. What would you like to review or work on?"
        return ExecutionPlan(
            intent="dialogue_small_talk",
            dialogue_mode=DialogueDecisionType.SMALL_TALK,
            direct_response=msg,
            spoken_response=msg,
            expecting_follow_up=True,
            steps=[],
        )

    # Sleep vs Turn Off Mic vs Stop Talking
    if any(k in q_clean for k in ("turn off microphone", "turn off mic", "disable mic", "disable microphone", "mic off", "mute mic")):
        return ExecutionPlan(
            intent="control_mic_off",
            dialogue_mode=DialogueDecisionType.SLEEP,
            expecting_follow_up=False,
            steps=[PlannedStep(step_id="s1", tool="ui.disarm_mic", arguments={}, rationale="Turn off all microphone capture.")],
        )

    if re.search(r"\b(?:go\s+to\s+sleep|return\s+to\s+standby|standby|dismiss|shut\s+down|close\s+jarvis)\b", q_clean) or q_clean in ("sleep", "close", "minimize", "that's all thanks", "that is all"):
        return ExecutionPlan(
            intent="control_standby",
            dialogue_mode=DialogueDecisionType.SLEEP,
            direct_response="You're welcome. I'll return to armed standby.",
            spoken_response="Returning to standby.",
            expecting_follow_up=False,
            steps=[PlannedStep(step_id="s1", tool="ui.close_overlay", arguments={}, rationale="Return JARVIS to armed standby.")],
        )

    if re.fullmatch(r"(?:stop|stop\s+talking|stop\s+speaking|be\s+quiet|cancel|never\s+mind|nevermind)", q_clean):
        return ExecutionPlan(
            intent="control_stop_speech",
            dialogue_mode=DialogueDecisionType.CANCEL,
            direct_response="Stopped. Tell me whenever you want to pick up again.",
            spoken_response="Stopped.",
            expecting_follow_up=False,
            steps=[],
        )

    if any(k in q_clean for k in ("what can you do", "your capabilities", "help me understand what you do")) or q_clean == "help":
        return ExecutionPlan(
            intent="capabilities_help",
            dialogue_mode=DialogueDecisionType.HELP,
            steps=[PlannedStep(step_id="s1", tool="system.capabilities_summary", arguments={}, rationale="Inspect user/device enabled capabilities.")],
        )

    if any(k in q_clean for k in ("what am i looking at", "explain this screen", "explain this page", "what's on my screen")):
        filter_str = f" Active filters: {context.filters}." if context.filters else ""
        org_str = f" Active business org ID ending in {context.active_org_id[-6:]}." if context.active_org_id else ""
        msg = f"You're currently on '{context.page_key}' ({context.current_path}).{filter_str}{org_str} Ask me to filter records, compare months, or open another page anytime."
        return ExecutionPlan(
            intent="explain_screen",
            dialogue_mode=DialogueDecisionType.EXPLAIN_SCREEN,
            direct_response=msg,
            spoken_response=msg,
            expecting_follow_up=True,
            steps=[],
        )

    if any(k in q_clean for k in ("what were you doing", "current task", "pending action", "status of my request")):
        pending = turn_state.get("pending_proposal")
        last_dom = turn_state.get("last_domain")
        if pending:
            msg = f"You have a pending confirmation proposal for {pending.get('tool_name')} ({pending.get('arguments')}). You can approve, edit, or reject it on screen."
        elif last_dom:
            msg = f"In our last step we were reviewing your {last_dom} data. What would you like to check next?"
        else:
            msg = "I'm idle right now with no pending background operations."
        return ExecutionPlan(
            intent="status_summary",
            dialogue_mode=DialogueDecisionType.GENERAL_QUESTION,
            direct_response=msg,
            spoken_response=msg,
            steps=[],
        )

    # Preference persistence ("Remember that I prefer short answers")
    if re.search(r"\b(?:remember|prefer|always give)\b", q_clean) and any(w in q_clean for w in ("short", "concise", "brief", "detailed", "balanced", "call me")):
        pref_args: dict[str, Any] = {}
        if any(w in q_clean for w in ("short", "concise", "brief")):
            pref_args["verbosity"] = "CONCISE"
        elif "detailed" in q_clean:
            pref_args["verbosity"] = "DETAILED"
        m_call = re.search(r"call me ([a-zA-Z]{2,30})", text, re.I)
        if m_call:
            pref_args["preferred_name"] = m_call.group(1).strip()
        if pref_args:
            return ExecutionPlan(
                intent="update_preferences",
                dialogue_mode=DialogueDecisionType.TASK_REQUEST,
                steps=[PlannedStep(step_id="s1", tool="preference.update", arguments=pref_args, rationale="Persist explicit user communication preference.")],
            )

    if any(k in q_clean for k in ("forget this conversation", "clear this conversation", "delete this conversation")):
        msg = "Use the trash icon at the top of this console (or confirm deletion) to clear this conversation thread from active memory. Note: compliance audit logs for committed financial actions are retained per policy."
        return ExecutionPlan(
            intent="forget_conversation_info",
            dialogue_mode=DialogueDecisionType.TASK_REQUEST,
            direct_response=msg,
            spoken_response=msg,
            steps=[],
        )

    # ── 2. Privacy & Theme UI controls ──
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

    # ── 3. Conversational correction to previous pending proposal ("Actually, make it ₹550") ──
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
                dialogue_mode=DialogueDecisionType.CORRECTION,
                steps=[
                    PlannedStep(
                        step_id="s1",
                        tool=prop["tool_name"],
                        arguments=updated_args,
                        rationale="Revise pending proposal and invalidate prior digest.",
                    )
                ],
            )

    # ── 4. Desktop companion commands (explicit allowlist only) ──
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

    # ── 5. Explicit Non-Mutating Financial Advice & Coaching ──
    if (
        any(k in q_clean for k in ("worried", "spending too much", "overspending", "what should i do", "help me reduce", "should i reduce", "could we do something about"))
        and not re.search(r"\b(?:set\s+the\s+suggested|create\s+a\s+budget|set\s+it\s+to)\b", q_clean)
    ):
        if "subscription" in q_clean:
            return ExecutionPlan(
                intent="advise_subscriptions",
                dialogue_mode=DialogueDecisionType.FINANCIAL_ADVICE,
                steps=[PlannedStep(step_id="s1", tool="subscription.list", arguments={}, rationale="Inspect active recurring subscriptions to advise cleanly without mutating.")],
            )
        cat = _detect_category(q_clean)
        pct_match = re.search(r"(\d+(?:\.\d+)?)\s*%", q_clean)
        date_hint = _detect_date_preset(q_clean)
        if not cat and not pct_match and "reduce" not in q_clean and not date_hint and "lately" not in q_clean and "overspending" not in q_clean:
            return ExecutionPlan(
                intent="offer_spending_analysis", dialogue_mode=DialogueDecisionType.FINANCIAL_ADVICE,
                direct_response=("We can review recurring bills and the categories that changed most. "
                    "Would you like me to compare your recorded spending this month with last month?"),
                expecting_follow_up=True, steps=[],
            )
        intent_name = "advise_budget_reduction" if pct_match or "reduce" in q_clean else "advise_spending"
        return ExecutionPlan(
            intent=intent_name,
            dialogue_mode=DialogueDecisionType.FINANCIAL_ADVICE,
            steps=[PlannedStep(step_id="s1", tool="expense.summary", arguments={"period_label": _detect_date_preset(q_clean) or "this_month", "category": cat}, rationale="Review real spending totals before offering advice.")],
        )

    # "Set the suggested food budget" (commits prior advice suggestion into approval proposal)
    if ("suggested" in q_clean and "budget" in q_clean) and turn_state.get("suggested_budget"):
        sb = turn_state["suggested_budget"]
        return ExecutionPlan(
            intent="create_budget",
            dialogue_mode=DialogueDecisionType.TASK_REQUEST,
            steps=[
                PlannedStep(
                    step_id="s1",
                    tool="budget.commit_upsert",
                    arguments={
                        "category": sb["category"],
                        "monthly_limit": float(sb["monthly_limit"]),
                        "alert_threshold_pct": 80.0,
                    },
                    rationale="Stage suggested category budget for user confirmation.",
                )
            ],
        )

    # Ambiguous affordability ("Can I afford this?" without purchase amount)
    if re.search(r"\bcan i afford (?:this|it|that)\b", q_clean) and _extract_amount(text)[0] is None:
        return ExecutionPlan(
            intent="clarify_affordability",
            dialogue_mode=DialogueDecisionType.CLARIFICATION,
            clarification_needed=True,
            clarification_question="Which purchase and approximate ₹ amount are you considering? Once you share that, I can check it against your cash flow and goals.",
        )

    # Unsupported outbound money transfers / live equity trades / non-financial tasks
    if re.search(r"\b(?:send|transfer|wire|upi)\s+(?:₹|rs\.?|inr)?\s*\d+.*\bto\b", q_clean) or any(
        k in q_clean for k in ("buy bitcoin", "buy stock", "predict next week", "lottery", "weather forecast")
    ):
        msg = "I can't execute direct money transfers, external UPI payouts, or live stock/crypto orders—Financial OS keeps payment transfers out of autonomous assistant scope for your safety. I can still analyze affordability, track expenses, or simulate goals."
        return ExecutionPlan(
            intent="unsupported_capability",
            dialogue_mode=DialogueDecisionType.UNSUPPORTED,
            direct_response=msg,
            spoken_response="I can't perform external transfers or live trades, though I can analyze affordability or simulations.",
            steps=[],
        )

    # ── 6. Proactive alert rule creation ──
    if any(k in q for k in ("tell me if", "alert me", "notify me", "warn me", "create alert")):
        thresh = _extract_number_or_word(text)
        if "runway" in q:
            if thresh is None:
                return ExecutionPlan(
                    intent="create_alert",
                    dialogue_mode=DialogueDecisionType.CLARIFICATION,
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

    # ── 7. Financial Twin Simulation ──
    _is_explicit_nav = bool(re.search(r"\b(?:open|go\s+to|navigate(?:\s+to)?|take\s+me\s+to|switch\s+to)\b", q))
    if not _is_explicit_nav and (
        any(k in q for k in ("withdraw", "owner draw", "twin", "hire", "sales fall", "revenue drop", "revenue falls"))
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

    # ── 8. Business invoices / ML / CFO / Reports ──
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

    if any(k in q for k in ("download", "export")) and any(k in q for k in ("report", "p&l", "profit", "balance sheet", "trial balance", "cashflow", "cash flow", "monthly business review")):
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

    # ── 8b. Extended Business Operations, Accounting, Payroll & ML Reconciliation ──
    _org_hint = context.active_org_id or turn_state.get("last_org_id")
    _is_pure_nav = bool(
        re.search(
            r"(?:^|(?:can you|could you|please|now|hey jarvis,?)\s+)(?:open|go\s+to|navigate|take\s+me\s+to|switch\s+to)\b",
            q,
        )
    )

    if any(k in q for k in ("create invoice", "issue invoice", "generate invoice", "bill client")):
        amt, _ = _extract_amount(text)
        m_cust = re.search(r"\bfor\s+([A-Za-z0-9 &.,'-]{2,60}?)(?:\s+(?:for|of|worth|amount|gst|@|at|₹|rs|inr)\b|$)", text, re.I)
        cust_name = m_cust.group(1).strip(" ,.") if m_cust else None
        if amt is None or amt <= 0:
            return ExecutionPlan(
                intent="create_business_invoice",
                dialogue_mode=DialogueDecisionType.CLARIFICATION,
                clarification_needed=True,
                clarification_question="What ₹ amount should the client invoice be issued for?",
            )
        if not cust_name:
            return ExecutionPlan(
                intent="create_business_invoice",
                dialogue_mode=DialogueDecisionType.CLARIFICATION,
                clarification_needed=True,
                clarification_question=f"Which customer should I issue the ₹{amt:,.0f} invoice to?",
            )
        m_gst = re.search(r"(\d+(?:\.\d+)?)\s*%\s*gst", q)
        gst_pct = float(m_gst.group(1)) if m_gst else 18.0
        return ExecutionPlan(
            intent="create_business_invoice",
            steps=[
                PlannedStep(
                    step_id="s1",
                    tool="business.commit_create_invoice",
                    arguments={
                        "org_id": _org_hint,
                        "customer_name": cust_name,
                        "item_description": f"Services for {cust_name}",
                        "quantity": 1.0,
                        "unit_price": float(amt),
                        "gst_rate_pct": min(28.0, max(0.0, gst_pct)),
                    },
                    rationale="Stage GST-calculated client invoice with double-entry ledger posting for approval.",
                )
            ],
        )

    if not _is_pure_nav and "gst" in q and any(k in q for k in ("summary", "liability", "itc", "payable", "calendar", "filing", "how much")):
        return ExecutionPlan(
            intent="business_gst_summary",
            steps=[
                PlannedStep(
                    step_id="s1",
                    tool="business.gst_summary",
                    arguments={"org_id": _org_hint, "months": 1},
                    rationale="Compute business Output GST, Input Tax Credit, and net liability.",
                )
            ],
        )

    if not _is_pure_nav and "trial balance" in q:
        return ExecutionPlan(
            intent="business_trial_balance",
            steps=[
                PlannedStep(
                    step_id="s1",
                    tool="business.trial_balance",
                    arguments={"org_id": _org_hint},
                    rationale="Verify double-entry accounting Trial Balance.",
                )
            ],
        )

    if "reconcil" in q:
        amt, _ = _extract_amount(text)
        if amt is None or amt <= 0:
            return ExecutionPlan(
                intent="business_reconcile_suggest",
                dialogue_mode=DialogueDecisionType.CLARIFICATION,
                clarification_needed=True,
                clarification_question="What transaction ₹ amount and description should I match against open invoices/bills?",
            )
        direction = "DEBIT" if any(k in q for k in ("debit", "paid", "outflow", "vendor", "bill")) else "CREDIT"
        return ExecutionPlan(
            intent="business_reconcile_suggest",
            steps=[
                PlannedStep(
                    step_id="s1",
                    tool="business.reconcile_suggest",
                    arguments={
                        "org_id": _org_hint,
                        "amount": float(amt),
                        "description": text[:200],
                        "direction": direction,
                    },
                    rationale="Run ML text+amount bank reconciliation matching.",
                )
            ],
        )

    if not _is_pure_nav and "payroll" in q and any(k in q for k in ("summary", "run", "headcount", "employee", "payout", "total", "status")):
        return ExecutionPlan(
            intent="business_payroll_summary",
            steps=[
                PlannedStep(
                    step_id="s1",
                    tool="business.payroll_summary",
                    arguments={"org_id": _org_hint},
                    rationale="Summarize organization payroll runs and employee headcount.",
                )
            ],
        )

    if not _is_pure_nav and (("business health" in q) or ("business" in q and "credit risk" in q)):
        return ExecutionPlan(
            intent="business_health_and_credit",
            steps=[
                PlannedStep(
                    step_id="s1",
                    tool="business.health_and_credit",
                    arguments={"org_id": _org_hint},
                    rationale="Evaluate organization Business Health Score and credit risk.",
                )
            ],
        )

    if not _is_pure_nav and any(k in q for k in ("customer segment", "customer cluster", "payment behavior", "concentration risk", "rfm")):
        return ExecutionPlan(
            intent="business_customer_segments",
            steps=[
                PlannedStep(
                    step_id="s1",
                    tool="business.customer_segments",
                    arguments={"org_id": _org_hint},
                    rationale="Cluster B2B customers by payment punctuality and revenue concentration.",
                )
            ],
        )

    if not _is_pure_nav and any(k in q for k in ("duplicate bill", "duplicate expense", "duplicate invoice", "scan duplicate", "find duplicate", "double bill")):
        return ExecutionPlan(
            intent="business_duplicate_scan",
            steps=[
                PlannedStep(
                    step_id="s1",
                    tool="business.duplicate_scan",
                    arguments={"org_id": _org_hint},
                    rationale="Scan organization expenses and invoices for near-duplicate postings.",
                )
            ],
        )

    if not _is_pure_nav and any(k in q for k in ("invoice", "receivable")) and any(k in q for k in ("list", "show", "aging", "open", "status", "check")):
        status_filter = "OVERDUE" if "overdue" in q else ("PAID" if "paid" in q else None)
        return ExecutionPlan(
            intent="business_invoices_list",
            steps=[
                PlannedStep(
                    step_id="s1",
                    tool="business.invoices_list",
                    arguments={"org_id": _org_hint, "status": status_filter},
                    rationale="List organization invoices and receivables aging.",
                )
            ],
        )

    # ── 9. Contextual spike question ──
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

    # ── 10. Monthly spending comparison ──
    if "compare" in q and (
        "spend" in q or "expense" in q or "month" in q or turn_state.get("last_domain") == "expenses"
    ):
        cat = _detect_category(q) or turn_state.get("last_category")
        steps_cmp: list[PlannedStep] = []
        if "open" in q and "expense" in q:
            steps_cmp.append(
                PlannedStep(
                    step_id="s1",
                    tool="ui.navigate",
                    arguments={"page_key": "expenses", "query_params": {}},
                    rationale="Navigate to expenses page as requested.",
                )
            )
        steps_cmp.append(
            PlannedStep(
                step_id=f"s{len(steps_cmp) + 1}",
                tool="expense.compare_monthly",
                arguments={"period_a": "this_month", "period_b": "last_month", "category": cat},
                rationale="Compare spending across last month vs this month and render chart.",
            )
        )
        return ExecutionPlan(intent="compare_monthly_spending", steps=steps_cmp)

    # ── 11. Budget creation ──
    if "budget" in q and any(v in q for v in ("create", "set", "add", "update", "make")):
        amt, _ = _extract_amount(text)
        cat = _detect_category(q)
        if amt is None or amt <= 0:
            return ExecutionPlan(
                intent="create_budget",
                dialogue_mode=DialogueDecisionType.CLARIFICATION,
                clarification_needed=True,
                clarification_question="What monthly ₹ limit should I propose for that budget?",
            )
        if not cat:
            return ExecutionPlan(
                intent="create_budget",
                dialogue_mode=DialogueDecisionType.CLARIFICATION,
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

    # ── 12. Savings pot / Goal creation ──
    if any(k in q for k in ("savings pot", "create pot", "new pot")) and any(v in q for v in ("create", "add", "make")):
        amt, _ = _extract_amount(text)
        if amt is None or amt <= 0:
            return ExecutionPlan(
                intent="create_pot",
                dialogue_mode=DialogueDecisionType.CLARIFICATION,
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
                dialogue_mode=DialogueDecisionType.CLARIFICATION,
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

    # ── 12b. Personal Income, Investment & Subscription Creation ──
    if any(v in q for v in ("add ", "log ", "record ")) and any(k in q for k in ("income", "salary", "earnings", "freelance")) and "summary" not in q:
        amt, _ = _extract_amount(text)
        if amt is None or amt <= 0:
            return ExecutionPlan(
                intent="record_income",
                dialogue_mode=DialogueDecisionType.CLARIFICATION,
                clarification_needed=True,
                clarification_question="How much ₹ income would you like to record?",
            )
        src = "SALARY" if "salary" in q else ("FREELANCE" if "freelance" in q else ("DIVIDEND" if "dividend" in q else "OTHER"))
        return ExecutionPlan(
            intent="record_income",
            steps=[
                PlannedStep(
                    step_id="s1",
                    tool="income.commit_create",
                    arguments={
                        "source": src,
                        "amount": float(amt),
                        "frequency": "MONTHLY",
                        "description": text[:160].strip(),
                    },
                    rationale="Stage income record for explicit confirmation.",
                )
            ],
        )

    if any(k in q for k in ("add investment", "log investment", "record investment", "add holding", "add mutual fund", "add etf")):
        amt, _ = _extract_amount(text)
        m_units = re.search(r"(\d+(?:\.\d+)?)\s*(?:units?|shares?)", q)
        qty = float(m_units.group(1)) if m_units else 1.0
        if amt is None or amt <= 0:
            return ExecutionPlan(
                intent="create_investment",
                dialogue_mode=DialogueDecisionType.CLARIFICATION,
                clarification_needed=True,
                clarification_question="What purchase price per unit (in ₹) should I use for that holding?",
            )
        atype = "ETF" if "etf" in q else ("STOCKS" if "stock" in q else ("FD" if "fd" in q or "fixed deposit" in q else ("GOLD" if "gold" in q else "MUTUAL_FUNDS")))
        m_name = re.search(r"(?:of|for)\s+([A-Za-z0-9 &.-]{2,50}?)(?:\s+(?:at|@|for|worth|₹|rs|inr)\b|$)", text, re.I)
        hname = m_name.group(1).strip() if m_name else f"{atype.replace('_', ' ').title()} Holding"
        return ExecutionPlan(
            intent="create_investment",
            steps=[
                PlannedStep(
                    step_id="s1",
                    tool="investment.commit_create",
                    arguments={
                        "asset_type": atype,
                        "name": hname,
                        "quantity": qty,
                        "purchase_price": float(amt),
                    },
                    rationale="Stage investment holding for explicit confirmation.",
                )
            ],
        )

    if any(v in q for v in ("add ", "create ", "new ", "track ")) and "subscription" in q:
        amt, _ = _extract_amount(text)
        if amt is None or amt <= 0:
            return ExecutionPlan(
                intent="create_subscription",
                dialogue_mode=DialogueDecisionType.CLARIFICATION,
                clarification_needed=True,
                clarification_question="What is the recurring ₹ amount for that subscription?",
            )
        cycle = "YEARLY" if ("yearly" in q or "annual" in q) else ("QUARTERLY" if "quarterly" in q else "MONTHLY")
        cleaned_sub = re.sub(r"\b(add|create|new|track|monthly|yearly|annual|quarterly|subscription|bill|for|of|₹|rs|inr)\b|\d+(?:,\d+)*(?:\.\d+)?", " ", q, flags=re.I)
        sub_name = " ".join(cleaned_sub.split()).title() or "Recurring Subscription"
        return ExecutionPlan(
            intent="create_subscription",
            steps=[
                PlannedStep(
                    step_id="s1",
                    tool="subscription.commit_create",
                    arguments={
                        "name": sub_name[:80],
                        "amount": float(amt),
                        "billing_cycle": cycle,
                    },
                    rationale="Stage recurring subscription for explicit confirmation.",
                )
            ],
        )

    # ── 13. Expense creation ──
    if any(v in q for v in ("add ", "log ", "record ", "spent ", "paid ")) and not any(k in q for k in ("open ", "show ", "navigate", "go to", "filter")):
        parsed = parse_financial_text(text, feedback_rows=feedback_rows)
        if parsed.get("intent") == "LOG_EXPENSE":
            if parsed.get("amount") is None or parsed["amount"] <= 0:
                return ExecutionPlan(
                    intent="record_expense",
                    dialogue_mode=DialogueDecisionType.CLARIFICATION,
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

    # ── 14. Follow-up expense queries & Multi-turn resolution ──
    if (
        any(k in q for k in ("how much did i spend", "total spend", "my spending", "my expenses summary", "what about this month", "what about last month"))
        or (q_clean in ("show me just food", "only food", "just food") and turn_state.get("last_domain") == "expenses")
    ):
        preset = _detect_date_preset(q) or "this_month"
        cat = _detect_category(q) or (turn_state.get("last_category") if "what about" in q else None)
        return ExecutionPlan(
            intent="query_expenses",
            dialogue_mode=DialogueDecisionType.FOLLOW_UP if "what about" in q or "just" in q else DialogueDecisionType.TASK_REQUEST,
            steps=[
                PlannedStep(
                    step_id="s1",
                    tool="expense.summary",
                    arguments={"period_label": preset, "category": cat},
                    rationale="Retrieve real spending totals for period.",
                )
            ],
        )

    # ── 14b. Extended Personal Reads, ML Insights & Calculators (non-nav queries) ──
    if not _is_pure_nav:
        if any(k in q for k in ("calculate sip", "sip calculator", "goal sip", "calculate emi", "loan emi", "emi calculator")) or (
            ("sip" in q or "emi" in q or "loan" in q) and any(v in q for v in ("calculate", "compute", "prepay"))
        ):
            amt, _ = _extract_amount(text)
            if amt is None or amt <= 0:
                return ExecutionPlan(
                    intent="calculator_sip_loan",
                    dialogue_mode=DialogueDecisionType.CLARIFICATION,
                    clarification_needed=True,
                    clarification_question="What ₹ monthly SIP or loan principal amount should I calculate?",
                )
            mode = "EMI" if ("emi" in q or "loan" in q) else ("GOAL_SIP" if ("goal" in q or "reach" in q or "target" in q) else "SIP")
            m_yrs = re.search(r"(\d+(?:\.\d+)?)\s*(?:years?|yrs?)", q)
            years = float(m_yrs.group(1)) if m_yrs else (20.0 if mode == "EMI" else 10.0)
            m_rate = re.search(r"(\d+(?:\.\d+)?)\s*%", q)
            rate = float(m_rate.group(1)) if m_rate else (8.5 if mode == "EMI" else 12.0)
            m_pre = re.search(r"prepay(?:ment)?\s*(?:of\s*)?(?:₹|rs\.?|inr)?\s*(\d+(?:,\d+)*(?:\.\d+)?)", q)
            extra_pre = float(m_pre.group(1).replace(",", "")) if m_pre else 0.0
            return ExecutionPlan(
                intent="calculator_sip_loan",
                steps=[
                    PlannedStep(
                        step_id="s1",
                        tool="calculator.sip_and_loan",
                        arguments={
                            "mode": mode,
                            "amount": float(amt),
                            "annual_rate_pct": min(50.0, max(0.1, rate)),
                            "years": min(50.0, max(0.5, years)),
                            "extra_monthly_prepayment": extra_pre,
                        },
                        rationale=f"Run deterministic {mode} financial calculation.",
                    )
                ],
            )

        if "emergency fund" in q and any(k in q for k in ("check", "status", "cover", "readiness", "enough", "shortfall", "how many months")):
            m_mo = re.search(r"(\d+)\s*[- ]?month", q)
            t_months = int(m_mo.group(1)) if m_mo else 6
            amt, _ = _extract_amount(text)
            return ExecutionPlan(
                intent="emergency_fund_check",
                steps=[
                    PlannedStep(
                        step_id="s1",
                        tool="emergency_fund.check",
                        arguments={
                            "target_months": min(24, max(3, t_months)),
                            "monthly_essential_expense": float(amt) if amt and amt > 0 else None,
                        },
                        rationale="Check emergency fund coverage months.",
                    )
                ],
            )

        if ("avalanche" in q or "snowball" in q or "debt payoff" in q) or (
            "net worth" in q and any(k in q for k in ("what is", "summary", "check", "calculate"))
        ):
            amt, _ = _extract_amount(text)
            return ExecutionPlan(
                intent="net_worth_summary",
                steps=[
                    PlannedStep(
                        step_id="s1",
                        tool="net_worth.summary",
                        arguments={"extra_monthly": float(amt) if amt and amt > 0 else 0.0},
                        rationale="Compute net worth and Avalanche vs Snowball debt payoff plan.",
                    )
                ],
            )

        if "income" in q and any(k in q for k in ("summary", "earned", "how much", "total", "stream", "salary")):
            return ExecutionPlan(
                intent="income_summary",
                steps=[PlannedStep(step_id="s1", tool="income.summary", arguments={}, rationale="Summarize personal income streams.")],
            )

        if any(k in q for k in ("budget overrun", "forecast budget", "budget forecast", "overshoot budget", "predict budget")):
            return ExecutionPlan(
                intent="budget_ml_forecast",
                steps=[PlannedStep(step_id="s1", tool="budget.ml_forecast", arguments={}, rationale="Predict mid-month category budget overruns.")],
            )

        if any(k in q for k in ("portfolio risk", "diversification score", "value at risk", "var", "correlation cluster", "holding risk")):
            return ExecutionPlan(
                intent="portfolio_ml_risk",
                steps=[PlannedStep(step_id="s1", tool="investment.ml_risk", arguments={}, rationale="Evaluate portfolio risk clustering and 95% monthly VaR.")],
            )

        if any(k in q for k in ("portfolio", "holdings")) and any(k in q for k in ("summary", "value", "performance", "pnl", "return", "allocation", "how")):
            return ExecutionPlan(
                intent="portfolio_summary",
                steps=[PlannedStep(step_id="s1", tool="investment.portfolio_summary", arguments={}, rationale="Summarize investment holdings and returns.")],
            )

        if "tax" in q and any(k in q for k in ("estimate", "calculate", "old vs new", "regime", "liability", "how much tax")):
            amt, _ = _extract_amount(text)
            return ExecutionPlan(
                intent="tax_estimate",
                steps=[
                    PlannedStep(
                        step_id="s1",
                        tool="tax.estimate",
                        arguments={"gross_income": float(amt) if amt and amt > 0 else None},
                        rationale="Compare FY 2024-25 Old vs New Regime income tax.",
                    )
                ],
            )

        if any(k in q for k in ("credit score", "credit profile", "financial health score", "health score check", "check my financial health")):
            return ExecutionPlan(
                intent="credit_health_check",
                steps=[PlannedStep(step_id="s1", tool="credit.health_check", arguments={}, rationale="Check Financial Health Score and credit status.")],
            )

        if any(k in q for k in ("detect recurring", "scan recurring", "find recurring", "recurring pattern", "cadence")):
            return ExecutionPlan(
                intent="subscription_detect_recurring",
                steps=[PlannedStep(step_id="s1", tool="subscription.detect_recurring", arguments={}, rationale="Run ML cadence detection on historical expenses.")],
            )

        if any(k in q for k in ("personalized plan", "age-based plan", "glide path", "asset allocation plan")):
            m_age = re.search(r"\bage\s*(\d{2})\b", q)
            risk = "AGGRESSIVE" if "aggressive" in q else ("CONSERVATIVE" if "conservative" in q else None)
            return ExecutionPlan(
                intent="personalized_plan_advice",
                steps=[
                    PlannedStep(
                        step_id="s1",
                        tool="plan.personalized_advice",
                        arguments={
                            "age": int(m_age.group(1)) if m_age else None,
                            "risk_preference": risk,
                        },
                        rationale="Generate age-based personalized allocation plan.",
                    )
                ],
            )

    # ── 15. Multi-step Navigation + Date/Category Filter + Highlight ──
    target_page = None
    for kws, pkey in _PAGE_KEYWORDS:
        if any(kw in q for kw in kws):
            target_page = pkey
            break

    has_nav_or_filter_verb = any(
        k in q for k in ("open ", "go to ", "navigate", "take me to", "switch to", "show only", "filter", "show my net worth", "show food")
    )
    if (target_page and (has_nav_or_filter_verb or "show " in q)) or any(k in q for k in ("open ", "go to ", "navigate ", "show only", "filter")):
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

        if "highlight" in q:
            target_id = "biggest_transaction" if ("biggest" in q or "largest" in q) else "primary_metric"
            steps.append(
                PlannedStep(
                    step_id=f"s{len(steps) + 1}",
                    tool="ui.highlight",
                    arguments={"target_id": target_id, "page_key": target_page or context.page_key},
                    depends_on=[steps[-1].step_id] if steps else [],
                    rationale="Highlight requested element on page.",
                )
            )

        if steps:
            return ExecutionPlan(intent="navigate_and_control", steps=steps[:10])

    if "highlight" in q:
        target_id = "biggest_transaction" if ("biggest" in q or "largest" in q) else "primary_metric"
        return ExecutionPlan(
            intent="highlight_element",
            steps=[PlannedStep(step_id="s1", tool="ui.highlight", arguments={"target_id": target_id, "page_key": context.page_key}, rationale="Highlight requested element.")],
        )

    # ── 16. Subscriptions, Goals, Budgets, FIRE reads ──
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
    user: Optional[dict[str, Any]] = None,
    user_prefs: Optional[dict[str, Any]] = None,
) -> ExecutionPlan:
    """
    Build a validated Dialogue + ExecutionPlan.
    Uses fast deterministic classification for dialogue, greetings, and well-defined OS commands;
    uses optional LLM structured planner when configured; falls back gracefully when offline.
    """
    det = build_deterministic_plan(
        raw_text=raw_text,
        context=context,
        thread_context=thread_context,
        feedback_rows=feedback_rows,
        user=user,
        user_prefs=user_prefs,
    )
    if det is not None:
        return det

    # Offline calibrated ML semantic intent classifier before LLM calls (never handles mutations or vague general chat)
    cleaned_sem = strip_wake_prefix(raw_text).lower()
    if any(k in cleaned_sem for k in ("overrun", "value at risk", "diversif", "customer segment", "duplicate", "double bill", "reconcil", "concentration")):
        from app.jarvis.semantic_router import get_semantic_router
        sem_hit = get_semantic_router().predict(cleaned_sem)
        if sem_hit and sem_hit["tool"] in eligible_tool_names:
            tname = sem_hit["tool"]
            sem_args: dict[str, Any] = {}
            if tname.startswith("business.") or tname == "twin.simulate":
                sem_args["org_id"] = context.active_org_id
            return ExecutionPlan(
                intent=f"semantic_{tname.replace('.', '_')}",
                dialogue_mode=DialogueDecisionType.TASK_REQUEST,
                steps=[
                    PlannedStep(
                        step_id="s1",
                        tool=tname,
                        arguments=sem_args,
                        rationale=f"Matched via semantic ML classifier ({sem_hit['confidence']:.2f}).",
                    )
                ],
                planner_source="semantic_ml_router",
            )

    # Optional LLM structured conversational & planning router when API key configured
    if settings.gemini_api_keys_list or settings.LLM_API_KEY or settings.OPENROUTER_API_KEY:
        prompt = (
            "You are JARVIS Dialogue & Tool Planner for Financial OS. Return STRICT JSON ONLY:\n"
            '{"intent":"string","dialogue_mode":"GREETING|SMALL_TALK|GENERAL_QUESTION|FINANCIAL_ADVICE|CLARIFICATION|TASK_REQUEST|UNSUPPORTED",'
            '"direct_response":null,"clarification_needed":false,"clarification_question":null,'
            '"steps":[{"step_id":"s1","tool":"tool.name","arguments":{},"depends_on":[]}]}\n'
            f"Allowed tools ONLY (never invent tools or URLs): {eligible_tool_names}\n"
            "Rules: For greetings/general chat return steps=[] and a warm direct_response without claiming human emotions. "
            "Never invoke mutation tools without confirmation.\n"
            f"Context page={context.page_key}, active_org_id={context.active_org_id}, filters={context.filters}\n"
            f"User message: {raw_text}"
        )
        try:
            raw_json = await generate_text(prompt, system_prompt=JARVIS_PERSONA + "Output valid JSON only.")
            parsed = json.loads(strip_json_fences(raw_json))
            d_mode_raw = str(parsed.get("dialogue_mode") or "TASK_REQUEST").upper()
            try:
                d_mode = DialogueDecisionType(d_mode_raw)
            except ValueError:
                d_mode = DialogueDecisionType.TASK_REQUEST

            if parsed.get("clarification_needed") and parsed.get("clarification_question"):
                return ExecutionPlan(
                    intent=str(parsed.get("intent") or "llm_clarification"),
                    dialogue_mode=DialogueDecisionType.CLARIFICATION,
                    clarification_needed=True,
                    clarification_question=str(parsed["clarification_question"])[:400],
                    planner_source="llm_structured",
                )

            if parsed.get("direct_response") and not parsed.get("steps"):
                dr = str(parsed["direct_response"])[:1600]
                return ExecutionPlan(
                    intent=str(parsed.get("intent") or "llm_dialogue"),
                    dialogue_mode=d_mode,
                    direct_response=dr,
                    spoken_response=dr[:280],
                    steps=[],
                    planner_source="llm_structured",
                )

            steps: list[PlannedStep] = []
            for st in (parsed.get("steps") or [])[:8]:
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
                    dialogue_mode=d_mode,
                    steps=steps,
                    planner_source="llm_structured",
                )
        except Exception:
            pass

    # If the user asked an open-ended general/financial question without LLM configured, delegate safely only for financial terms
    cleaned_q = strip_wake_prefix(raw_text).lower()
    if any(w in cleaned_q for w in ("tax", "investment", "portfolio", "debt", "credit", "runway", "cash", "profit", "invoice", "budget", "expense", "retire", "loan", "emi", "sip", "saving")):
        return ExecutionPlan(
            intent="specialist_review",
            dialogue_mode=DialogueDecisionType.FINANCIAL_ADVICE,
            steps=[
                PlannedStep(
                    step_id="s1",
                    tool="agent.delegate_specialist",
                    arguments={
                        "query": strip_wake_prefix(raw_text),
                        "focus_mode": "AUTO",
                        "org_id": context.active_org_id,
                    },
                    rationale="Delegate domain question to LangGraph specialist coordinator.",
                )
            ],
            planner_source="specialist_fallback",
        )

    # Honest conversational no-LLM fallback for non-financial general chat
    fallback_msg = (
        "I'm running in local deterministic mode without an active cloud/local LLM key configured, "
        "so open-ended general chat is limited. Ask me anything about your expenses, budgets, goals, "
        "simulations, business invoices/CFO metrics, or say 'What can you do?' to explore available tools."
    )
    return ExecutionPlan(
        intent="general_question_offline",
        dialogue_mode=DialogueDecisionType.GENERAL_QUESTION,
        direct_response=fallback_msg,
        spoken_response="Running in local mode without an LLM key. Ask about your finances or say 'What can you do?'.",
        steps=[],
        planner_source="deterministic_offline_boundary",
    )
