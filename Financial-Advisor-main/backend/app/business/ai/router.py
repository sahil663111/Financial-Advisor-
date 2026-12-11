import json
from datetime import datetime
from typing import AsyncGenerator, Optional
from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from bson import ObjectId

from app.database import get_db
from app.business.rbac.dependencies import OrgContext, require_org_member
from app.business.ai.schemas import SendMessageRequest
from app.business.ai.tools import TOOL_DEFINITIONS, TOOL_FUNCTIONS
from app.utils.llm import stream_chat_with_tools

router = APIRouter(tags=["Business - AI CFO"])

SYSTEM_PROMPT = """You are a highly professional AI Virtual CFO and CA for a business.

Your role:
- Answer questions about the business's finances using ONLY data from the provided tools.
- Give clear, actionable financial advice, insights, and scenario analysis based on real data.
- Distinguish between actual historical data, ML predictions/forecasts, and your own assumptions.
- Do NOT hallucinate financial facts, revenue, or cash figures. Use the tools.
- Use professional formatting (e.g. bolding key terms, using markdown tables if helpful).
- Format numbers in Indian format (₹, lakhs, crores).

If data is unavailable or the user asks for something not covered by your tools, state that the data is currently unavailable.
"""

@router.get("/organizations/{org_id}/ai/conversations")
async def list_conversations(
    ctx: OrgContext = Depends(require_org_member),
    db=Depends(get_db)
):
    """List all AI conversations for the organization."""
    cursor = db.biz_ai_conversations.find({"org_id": ctx.org_id}).sort("updated_at", -1)
    results = []
    async for doc in cursor:
        doc["id"] = str(doc.pop("_id"))
        results.append(doc)
    return results

@router.post("/organizations/{org_id}/ai/conversations")
async def create_conversation(
    ctx: OrgContext = Depends(require_org_member),
    db=Depends(get_db)
):
    """Create a new AI conversation."""
    doc = {
        "org_id": ctx.org_id,
        "title": "New Conversation",
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow()
    }
    result = await db.biz_ai_conversations.insert_one(doc)
    doc["id"] = str(result.inserted_id)
    doc.pop("_id", None)
    return doc

@router.get("/organizations/{org_id}/ai/conversations/{conversation_id}/messages")
async def get_messages(
    conversation_id: str,
    ctx: OrgContext = Depends(require_org_member),
    db=Depends(get_db)
):
    """Get all messages in a conversation (enforces organization ownership)."""
    from app.utils.exceptions import bad_request, not_found
    if not ObjectId.is_valid(conversation_id):
        raise bad_request("Invalid conversation ID")
    conv = await db.biz_ai_conversations.find_one(
        {"_id": ObjectId(conversation_id), "org_id": ctx.org_id}
    )
    if not conv:
        raise not_found("Conversation")

    cursor = db.biz_ai_messages.find(
        {"conversation_id": conversation_id, "$or": [{"org_id": ctx.org_id}, {"org_id": {"$exists": False}}]}
    ).sort("created_at", 1)
    messages = []
    async for doc in cursor:
        doc["id"] = str(doc.pop("_id"))
        messages.append(doc)
    return messages

@router.post("/organizations/{org_id}/ai/conversations/{conversation_id}/messages")
async def send_message(
    conversation_id: str,
    request: SendMessageRequest,
    ctx: OrgContext = Depends(require_org_member),
    db=Depends(get_db)
):
    """
    Send a message to the AI CFO. Uses Gemini tool calling.
    Returns a streaming Server-Sent Events (SSE) response.
    """
    from app.utils.exceptions import bad_request, not_found
    if not ObjectId.is_valid(conversation_id):
        raise bad_request("Invalid conversation ID")
    conv = await db.biz_ai_conversations.find_one(
        {"_id": ObjectId(conversation_id), "org_id": ctx.org_id}
    )
    if not conv:
        raise not_found("Conversation")

    # 1. Save user message
    now = datetime.utcnow()
    await db.biz_ai_messages.insert_one({
        "conversation_id": conversation_id,
        "org_id": ctx.org_id,
        "role": "user",
        "content": request.message,
        "created_at": now
    })

    # Update conversation title if first real message
    count = await db.biz_ai_messages.count_documents({"conversation_id": conversation_id})
    if count <= 2:
        title = request.message[:50] + ("..." if len(request.message) > 50 else "")
        await db.biz_ai_conversations.update_one(
            {"_id": ObjectId(conversation_id), "org_id": ctx.org_id},
            {"$set": {"title": title, "updated_at": now}}
        )

    # 2. Build History for Gemini
    history_cursor = db.biz_ai_messages.find(
        {"conversation_id": conversation_id}
    ).sort("created_at", 1).limit(20)
    history = [doc async for doc in history_cursor]
    
    chat_history = [
        {
            "role": "user" if msg["role"].lower() == "user" else "assistant",
            "content": msg["content"],
        }
        for msg in history[:-1]  # exclude the one we just saved
    ]

    # 3. Stream Generator via unified LLM abstraction
    async def generate() -> AsyncGenerator[str, None]:
        try:
            async def _exec_tool(fn_name: str, fn_args: dict):
                if fn_name in TOOL_FUNCTIONS:
                    return await TOOL_FUNCTIONS[fn_name](ctx.org_id)
                return {"error": f"Tool {fn_name} not found"}

            full_response = ""
            async for piece in stream_chat_with_tools(
                system_prompt=SYSTEM_PROMPT,
                history=chat_history,
                user_message=request.message,
                tool_definitions=TOOL_DEFINITIONS,
                tool_executor=_exec_tool,
                max_calls=5,
            ):
                full_response += piece
                yield f"data: {json.dumps({'content': piece})}\n\n"

            # Save the final assistant message to DB
            await db.biz_ai_messages.insert_one({
                "conversation_id": conversation_id,
                "org_id": ctx.org_id,
                "role": "model",
                "content": full_response,
                "created_at": datetime.utcnow()
            })

            yield "data: [DONE]\n\n"

        except Exception as e:
            yield f"data: {json.dumps({'error': str(e)})}\n\n"
            yield "data: [DONE]\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")

from app.business.ai.scheduler import generate_and_save_executive_summary

@router.get("/organizations/{org_id}/ai/insights/summary")
async def get_insights_summary(
    ctx: OrgContext = Depends(require_org_member),
    db=Depends(get_db)
):
    """
    Fetch the latest high-level executive summary, or generate one if none exists.
    """
    latest = await db.biz_ai_summaries.find_one(
        {"org_id": ctx.org_id},
        sort=[("generated_at", -1)]
    )
    
    if latest:
        latest.pop("_id", None)
        return latest
        
    # Fallback to on-the-fly generation if missing
    doc = await generate_and_save_executive_summary(ctx.org_id, db)
    doc.pop("_id", None)
    return doc
