import json
from datetime import datetime
from typing import AsyncGenerator, Optional
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from bson import ObjectId
from app.auth.dependencies import get_current_user
from app.database import get_db
from app.individual.ai.tools.financial_tools import TOOL_DEFINITIONS, TOOL_FUNCTIONS
from app.utils.llm import generate_text, stream_chat_with_tools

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
