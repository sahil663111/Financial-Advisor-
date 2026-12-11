import json
from datetime import datetime
from typing import AsyncGenerator, Optional
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from bson import ObjectId
from app.auth.dependencies import get_current_user
from app.database import get_db
from app.individual.ai.tools.financial_tools import (
    TOOL_DEFINITIONS,
    TOOL_FUNCTIONS,
    get_budgets_and_pots_summary,
    get_credit_profile,
    get_expenses,
    get_financial_health,
    get_financial_summary,
    get_goals,
    get_income,
    get_investments,
    get_personalized_age_plan,
    get_subscriptions_summary,
)
from app.utils.llm import generate_text, run_chat_with_tools, stream_chat_with_tools

router = APIRouter(prefix="/ai", tags=["Individual - AI Advisor"])

SYSTEM_PROMPT = """You are a professional AI Financial Advisor for an Indian individual user.

Your role:
- Answer questions about the user's personal finances using ONLY data from the provided tools
- Give clear, actionable financial advice based on real data
- Use Indian financial context (₹, Indian tax laws, Indian markets)
- Distinguish between actual data, estimates, projections, and assumptions
- Never guarantee investment returns
- Be concise but thorough

Available tools let you access:
- Financial summary (income, expenses, savings)
- Expense breakdown by category and month
- Income sources
- Investment portfolio
- Estimated credit health (NOT official CIBIL score)
- Financial Health Score
- Financial goals

Important rules:
- Always use tools to fetch real data before answering financial questions
- Label projections as "projected" or "estimated"
- For official credit scores, clarify this is an estimated health score, not CIBIL
- Be empathetic but honest about financial situations
- Format numbers in Indian format (use ₹ symbol, use lakhs/crores for large numbers)
"""


def format_inr(amount: float) -> str:
    """Format number in Indian numbering system."""
    if amount >= 10_000_000:
        return f"₹{amount/10_000_000:.2f} Cr"
    elif amount >= 100_000:
        return f"₹{amount/100_000:.2f} L"
    else:
        return f"₹{amount:,.0f}"


class SendMessageRequest(BaseModel):
    content: str
    conversation_id: Optional[str] = None


@router.get("/conversations")
async def list_conversations(
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    cursor = db.ai_conversations.find(
        {"user_id": current_user["_id"]}
    ).sort("updated_at", -1).limit(20)
    convs = []
    async for doc in cursor:
        doc["_id"] = str(doc["_id"])
        convs.append(doc)
    return convs


@router.post("/conversations")
async def create_conversation(
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    now = datetime.utcnow()
    doc = {
        "user_id": current_user["_id"],
        "title": "New Conversation",
        "created_at": now,
        "updated_at": now,
    }
    result = await db.ai_conversations.insert_one(doc)
    doc["_id"] = str(result.inserted_id)
    return doc


@router.get("/conversations/{conversation_id}/messages")
async def get_messages(
    conversation_id: str,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    # Verify conversation belongs to user
    conv = await db.ai_conversations.find_one(
        {"_id": ObjectId(conversation_id), "user_id": current_user["_id"]}
    )
    if not conv:
        from app.utils.exceptions import not_found
        raise not_found("Conversation")

    cursor = db.ai_messages.find(
        {"conversation_id": conversation_id}
    ).sort("created_at", 1)
    messages = []
    async for doc in cursor:
        doc["_id"] = str(doc["_id"])
        messages.append(doc)
    return messages


@router.post("/conversations/{conversation_id}/messages")
async def send_message(
    conversation_id: str,
    request: SendMessageRequest,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """
    Send a message to the AI advisor.
    Uses Gemini function calling to fetch real financial data.
    Returns streaming response.
    """
    # Verify conversation
    conv = await db.ai_conversations.find_one(
        {"_id": ObjectId(conversation_id), "user_id": current_user["_id"]}
    )
    if not conv:
        from app.utils.exceptions import not_found
        raise not_found("Conversation")

    # Save user message
    now = datetime.utcnow()
    await db.ai_messages.insert_one({
        "conversation_id": conversation_id,
        "user_id": current_user["_id"],
        "role": "USER",
        "content": request.content,
        "created_at": now,
    })

    # Update conversation title if first message
    msg_count = await db.ai_messages.count_documents({"conversation_id": conversation_id})
    if msg_count <= 2:
        title = request.content[:60] + ("..." if len(request.content) > 60 else "")
        await db.ai_conversations.update_one(
            {"_id": ObjectId(conversation_id)},
            {"$set": {"title": title, "updated_at": now}},
        )

    # Load conversation history
    history_cursor = db.ai_messages.find(
        {"conversation_id": conversation_id, "role": {"$in": ["USER", "ASSISTANT"]}}
    ).sort("created_at", 1).limit(20)
    history = [doc async for doc in history_cursor]

    async def generate() -> AsyncGenerator[str, None]:
        try:
            chat_history = [
                {
                    "role": "user" if msg["role"] == "USER" else "assistant",
                    "content": msg["content"],
                }
                for msg in history[:-1]
            ]

            async def _exec_tool(fn_name: str, fn_args: dict):
                fn_args = dict(fn_args or {})
                fn_args["user_id"] = current_user["_id"]
                tool_fn = TOOL_FUNCTIONS.get(fn_name)
                if not tool_fn:
                    return {"error": f"Unknown tool: {fn_name}"}
                return await tool_fn(**fn_args)

            full_response = ""
            async for piece in stream_chat_with_tools(
                system_prompt=SYSTEM_PROMPT,
                history=chat_history,
                user_message=request.content,
                tool_definitions=TOOL_DEFINITIONS,
                tool_executor=_exec_tool,
                max_calls=5,
            ):
                full_response += piece
                yield piece

            if not full_response:
                full_response = "I processed your request successfully but have no further information."
                yield full_response

            # Save assistant response
            await db.ai_messages.insert_one({
                "conversation_id": conversation_id,
                "user_id": current_user["_id"],
                "role": "ASSISTANT",
                "content": full_response,
                "created_at": datetime.utcnow(),
            })

            await db.ai_conversations.update_one(
                {"_id": ObjectId(conversation_id)},
                {"$set": {"updated_at": datetime.utcnow()}},
            )

        except Exception as e:
            error_msg = f"I encountered an error processing your request: {str(e)}"
            yield error_msg
            await db.ai_messages.insert_one({
                "conversation_id": conversation_id,
                "user_id": current_user["_id"],
                "role": "ASSISTANT",
                "content": error_msg,
                "created_at": datetime.utcnow(),
            })

    return StreamingResponse(generate(), media_type="text/plain")


@router.get("/quick-chat")
async def quick_chat(
    q: str,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Quick one-off question without conversation history via unified LLM."""
    try:
        text = await generate_text(q, system_prompt=SYSTEM_PROMPT)
        return {"response": text or "I could not process your request."}
    except Exception as e:
        return {"response": f"Error: {str(e)}", "error": True}


class AvatarChatRequest(BaseModel):
    message: str
    history: list[dict[str, str]] = []
    language_id: Optional[str] = "en-IN"
    language_instruction: Optional[str] = None


async def _gather_individual_context(user_id: str, full_name: str, db) -> dict:
    import asyncio

    results = await asyncio.gather(
        get_financial_summary(user_id),
        get_expenses(user_id),
        get_income(user_id),
        get_investments(user_id),
        get_credit_profile(user_id),
        get_financial_health(user_id),
        get_goals(user_id),
        get_personalized_age_plan(user_id),
        get_budgets_and_pots_summary(user_id),
        get_subscriptions_summary(user_id),
        return_exceptions=True,
    )
    keys = [
        "summary", "expenses", "income", "investments", "credit",
        "health", "goals", "age_plan", "budgets_pots", "subscriptions",
    ]
    ctx: dict = {"user_name": full_name}
    for k, res in zip(keys, results):
        ctx[k] = res if not isinstance(res, Exception) else {}

    # Also compute Net Worth items if present
    nw_assets = 0.0
    nw_liabilities = 0.0
    try:
        async for item in db.net_worth_items.find({"user_id": user_id}):
            amt = float(item.get("amount", 0.0))
            if item.get("item_type") == "LIABILITY":
                nw_liabilities += amt
            else:
                nw_assets += amt
    except Exception:
        pass
    ctx["net_worth_items"] = {
        "assets_inr": round(nw_assets, 2),
        "liabilities_inr": round(nw_liabilities, 2),
    }
    return ctx


def _build_avatar_fallback_reply(query: str, ctx: dict, language_id: str = "en-IN") -> str:
    q = query.lower()
    s = ctx.get("summary") or {}
    ap = ctx.get("age_plan") or {}
    bp = ctx.get("budgets_pots") or {}
    subs = ctx.get("subscriptions") or {}
    goals = ctx.get("goals") or {}
    credit = ctx.get("credit") or {}
    nw = ctx.get("net_worth_items") or {}
    name = (ctx.get("user_name") or "there").split()[0]

    inc = float(s.get("monthly_income_inr") or 0)
    exp = float(s.get("monthly_expenses_inr") or 0)
    sav = inc - exp
    rate = float(s.get("savings_rate_pct") or 0)
    port = float(s.get("portfolio_value_inr") or 0)
    sub_burn = float(subs.get("monthly_subscription_burn") or 0)
    tgt = ap.get("target_allocation") or {}
    is_hinglish = language_id == "hinglish"
    is_hindi = language_id == "hi-IN"

    if any(k in q for k in ("spend", "budget", "expense", "subscription", "bill", "cut", "kharch")):
        b_list = bp.get("budgets") or []
        over = [b.get("category") for b in b_list if b.get("status") in ("EXCEEDED", "NEAR_LIMIT")]
        if is_hinglish:
            over_txt = f" Dhyan dein: {', '.join(over)} budget limit ke paas ya upar hai." if over else ""
            return (
                f"{name}, is mahine aapki income {format_inr(inc)} aur kharch {format_inr(exp)} raha, "
                f"yaani net savings {format_inr(sav)} ({rate:.1f}% savings rate) hai. "
                f"Active subscriptions par {format_inr(sub_burn)}/month ja raha hai.{over_txt} "
                f"Agar aap discretionary spend 15% kam karein toh har mahine lagbhag {format_inr(exp * 0.15)} extra SIP mein daal sakte hain."
            )
        if is_hindi:
            return (
                f"{name}, इस महीने आपकी आय {format_inr(inc)} और खर्च {format_inr(exp)} है, "
                f"जिससे शुद्ध बचत {format_inr(sav)} ({rate:.1f}%) बनती है। "
                f"मासिक सब्सक्रिप्शन खर्च {format_inr(sub_burn)} है। अनावश्यक खर्च में 15% कटौती करके आप हर महीने {format_inr(exp * 0.15)} अतिरिक्त निवेश कर सकते हैं।"
            )
        over_txt = f" Watch categories near/over limit: {', '.join(over)}." if over else ""
        return (
            f"{name}, this month you earned {format_inr(inc)} and spent {format_inr(exp)}, "
            f"leaving net savings of {format_inr(sav)} ({rate:.1f}% savings rate). "
            f"Your active recurring subscriptions burn about {format_inr(sub_burn)} per month.{over_txt} "
            f"Trimming 15% of discretionary spend frees roughly {format_inr(exp * 0.15)} extra for your SIPs."
        )

    if any(k in q for k in ("portfolio", "invest", "age", "risk", "stock", "sip", "rebalance")):
        if is_hinglish:
            return (
                f"{name}, aapke portfolio ki current value {format_inr(port)} hai. "
                f"Aapki age {ap.get('age', 32)} ke hisaab se risk score {ap.get('risk_appetite_score', 75)}/100 hai, "
                f"aur target mix {tgt.get('equity_pct', 65)}% Equity, {tgt.get('debt_pct', 25)}% Debt aur {tgt.get('gold_pct', 10)}% Gold hona chahiye. "
                f"Apna {format_inr(max(0.0, sav))} monthly surplus core index aur debt funds mein rebalance karein."
            )
        if is_hindi:
            return (
                f"{name}, आपके निवेश पोर्टफोलियो का मूल्य {format_inr(port)} है। "
                f"आपकी उम्र {ap.get('age', 32)} के अनुसार लक्ष्य आवंटन {tgt.get('equity_pct', 65)}% इक्विटी, "
                f"{tgt.get('debt_pct', 25)}% डेट और {tgt.get('gold_pct', 10)}% गोल्ड है।"
            )
        return (
            f"{name}, your investment portfolio is currently worth {format_inr(port)}. "
            f"At age {ap.get('age', 32)}, your risk appetite score is {ap.get('risk_appetite_score', 75)} out of 100, "
            f"with a target mix of {tgt.get('equity_pct', 65)}% Equity, {tgt.get('debt_pct', 25)}% Debt, and {tgt.get('gold_pct', 10)}% Gold. "
            f"Direct your monthly surplus of {format_inr(max(0.0, sav))} into core index and debt funds to stay aligned with your glide path."
        )

    if any(k in q for k in ("tax", "80c", "regime", "itr")):
        if is_hinglish:
            return (
                f"{name}, aapki annualised income lagbhag {format_inr(inc * 12)} hai. "
                f"Tax bachane ke liye Tax Planner mein Old vs New Regime compare karein, aur ELSS / PPF / NPS ke under Section 80C aur 80CCD(1B) ka full use karein."
            )
        return (
            f"{name}, based on your {format_inr(inc * 12)} annualised income, compare Old vs New Regime in the Tax Planner "
            f"and maximize Section 80C (ELSS/PPF) plus ₹50,000 NPS under 80CCD(1B) if opting for the Old Regime."
        )

    if any(k in q for k in ("goal", "credit", "debt", "loan", "score", "retire", "net worth")):
        g_list = goals.get("goals") or []
        c_score = s.get("estimated_credit_score") or credit.get("estimated_credit_score")
        if is_hinglish:
            return (
                f"{name}, aapke {len(g_list)} active goals hain, net assets {format_inr(nw.get('assets_inr', 0))}, "
                f"aur estimated credit score {c_score or 'N/A'} hai (official CIBIL nahi). "
                f"Har mahine {format_inr(max(0.0, sav))} ki savings ko high-interest debt kam karne aur top goals mein automate karein."
            )
        return (
            f"{name}, you have {len(g_list)} active financial goals and an estimated credit health score of {c_score or 'N/A'} "
            f"(not an official CIBIL score). With {format_inr(max(0.0, sav))} monthly savings, "
            f"prioritize high-interest debt first and automate monthly transfers into your top goal pots."
        )

    if is_hinglish:
        return (
            f"Namaste {name}! Aapka live snapshot: monthly income {format_inr(inc)}, expenses {format_inr(exp)}, "
            f"net savings {format_inr(sav)} ({rate:.1f}% rate), aur portfolio {format_inr(port)} hai. "
            f"Age {ap.get('age', 32)} par target mix {tgt.get('equity_pct', 65)}% Equity / {tgt.get('debt_pct', 25)}% Debt hai. "
            f"Aap mujhse budgets, investments, tax ya goals ke baare mein pooch sakte hain!"
        )
    if is_hindi:
        return (
            f"नमस्ते {name}! इस महीने आपकी आय {format_inr(inc)}, खर्च {format_inr(exp)}, "
            f"शुद्ध बचत {format_inr(sav)} ({rate:.1f}%) और पोर्टफोलियो {format_inr(port)} है। "
            f"बजट, निवेश, टैक्स या लक्ष्यों के बारे में कोई भी प्रश्न पूछें।"
        )
    return (
        f"Namaste {name}! Here is your live snapshot: monthly income {format_inr(inc)}, expenses {format_inr(exp)}, "
        f"net savings {format_inr(sav)} ({rate:.1f}% rate), and portfolio value {format_inr(port)}. "
        f"At age {ap.get('age', 32)}, your target allocation is {tgt.get('equity_pct', 65)}% Equity / "
        f"{tgt.get('debt_pct', 25)}% Debt. Ask me about your budgets, subscriptions, portfolio, or goals!"
    )


@router.get("/avatar-context")
async def get_avatar_context(
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Hydrate the 3D Financial Avatar with the user's complete Individual financial profile."""
    ctx = await _gather_individual_context(current_user["_id"], current_user.get("full_name", "User"), db)
    s = ctx.get("summary") or {}
    ap = ctx.get("age_plan") or {}
    bp = ctx.get("budgets_pots") or {}
    subs = ctx.get("subscriptions") or {}
    goals = ctx.get("goals") or {}
    first_name = (current_user.get("full_name") or "there").split()[0]

    inc = float(s.get("monthly_income_inr") or 0)
    exp = float(s.get("monthly_expenses_inr") or 0)
    sav = inc - exp
    port = float(s.get("portfolio_value_inr") or 0)

    greeting = (
        f"Namaste {first_name}! I've loaded your live financial profile — "
        f"your monthly savings are {format_inr(sav)} ({s.get('savings_rate_pct', 0)}% rate), "
        f"your portfolio is {format_inr(port)}, and your health score is {s.get('financial_health_score') or 'active'}. "
        f"Ask me anything about your spending, investments, taxes, or goals!"
    )

    return {
        "user": {"name": current_user.get("full_name"), "email": current_user.get("email")},
        "snapshot": {
            "monthly_income": inc,
            "monthly_expenses": exp,
            "monthly_savings": sav,
            "savings_rate_pct": s.get("savings_rate_pct", 0),
            "portfolio_value": port,
            "total_debt": s.get("total_debt_inr", 0),
            "credit_score": s.get("estimated_credit_score"),
            "health_score": s.get("financial_health_score"),
            "age": ap.get("age"),
            "risk_score": ap.get("risk_appetite_score"),
            "target_allocation": ap.get("target_allocation"),
            "budgets_count": len(bp.get("budgets") or []),
            "pots_count": len(bp.get("pots") or []),
            "subscriptions_burn": subs.get("monthly_subscription_burn", 0),
            "goals_count": len(goals.get("goals") or []),
        },
        "personalized_greeting": greeting,
    }


def _format_compact_avatar_context(ctx: dict) -> str:
    s = ctx.get("summary") or {}
    ap = ctx.get("age_plan") or {}
    bp = ctx.get("budgets_pots") or {}
    subs = ctx.get("subscriptions") or {}
    inv = ctx.get("investments") or {}
    goals = ctx.get("goals") or {}
    exp_data = ctx.get("expenses") or {}
    nw = ctx.get("net_worth_items") or {}
    tgt = ap.get("target_allocation") or {}

    top_cats = ", ".join(
        f"{k}: {format_inr(float(v))}"
        for k, v in list((exp_data.get("by_category") or {}).items())[:5]
    ) or "None"
    budgets_str = ", ".join(
        f"{b.get('category')} ({b.get('utilization_pct')}% used, {b.get('status')})"
        for b in (bp.get("budgets") or [])[:5]
    ) or "None"
    goals_str = ", ".join(
        f"{g.get('name')} ({g.get('progress_pct', 0)}%)"
        for g in (goals.get("goals") or [])[:4]
    ) or "None"
    holdings_str = ", ".join(
        f"{h.get('name')} ({format_inr(float(h.get('current_value', 0)))})"
        for h in (inv.get("holdings") or [])[:5]
    ) or "None"

    return (
        f"User: {ctx.get('user_name')}\n"
        f"Monthly Income: {format_inr(float(s.get('monthly_income_inr') or 0))}, "
        f"Expenses: {format_inr(float(s.get('monthly_expenses_inr') or 0))}, "
        f"Savings: {format_inr(float(s.get('monthly_savings_inr') or 0))} ({s.get('savings_rate_pct', 0)}%)\n"
        f"Top Expense Categories: {top_cats}\n"
        f"Budgets: {budgets_str}\n"
        f"Monthly Subscriptions Burn: {format_inr(float(subs.get('monthly_subscription_burn') or 0))}\n"
        f"Portfolio: {format_inr(float(s.get('portfolio_value_inr') or 0))} | Holdings: {holdings_str}\n"
        f"Net Worth Assets: {format_inr(float(nw.get('assets_inr') or 0))}, Liabilities: {format_inr(float(nw.get('liabilities_inr') or 0))}\n"
        f"Credit Score (est.): {s.get('estimated_credit_score')}, Health Score: {s.get('financial_health_score')}/100\n"
        f"Age: {ap.get('age', 32)}, Risk Score: {ap.get('risk_appetite_score', 75)}/100, "
        f"Target Mix: {tgt.get('equity_pct', 65)}% Equity / {tgt.get('debt_pct', 25)}% Debt / {tgt.get('gold_pct', 10)}% Gold\n"
        f"Goals: {goals_str}"
    )


@router.post("/avatar-chat")
async def avatar_chat(
    body: AvatarChatRequest,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Context-aware conversational endpoint for the 3D Talking Financial Avatar."""
    import asyncio

    ctx = await _gather_individual_context(current_user["_id"], current_user.get("full_name", "User"), db)
    compact_ctx = _format_compact_avatar_context(ctx)

    lang_rule = body.language_instruction or (
        "Respond in warm, natural Indian English suitable for spoken audio using ₹, lakhs, and crores."
    )
    avatar_system_prompt = (
        "You are a concise, helpful Indian 3D Financial Advisor speaking directly to the user.\n"
        "Rules: 2-4 crisp spoken sentences (under 90 words), no markdown tables, use ONLY the user's real figures below.\n"
        f"LANGUAGE RULE (MANDATORY): {lang_rule}\n\n"
        f"LIVE USER FINANCIAL PROFILE:\n{compact_ctx}"
    )

    history_text = "\n".join(
        f"{'User' if m.get('role') == 'user' else 'Advisor'}: {m.get('content', '')}"
        for m in body.history[-4:]
    )
    user_prompt = (
        (f"Prior turns:\n{history_text}\n\n" if history_text else "")
        + f"Question: {body.message}\n"
        + f"Reply directly in the requested language ({body.language_id or 'en-IN'}):"
    )

    model_used = "live-llm"
    try:
        reply = await asyncio.wait_for(
            generate_text(
                prompt=user_prompt,
                system_prompt=avatar_system_prompt,
            ),
            timeout=25.0,
        )
        if not reply or not reply.strip():
            raise ValueError("Empty LLM response")
    except Exception:
        model_used = "context-fallback"
        reply = _build_avatar_fallback_reply(body.message, ctx, body.language_id or "en-IN")

    return {
        "reply": reply,
        "mode": model_used,
    }
