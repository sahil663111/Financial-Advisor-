"""
Individual AI, NLP, LangGraph & MCP Lab Router.
Prefix: /api/v1/individual/ai-lab
"""
from datetime import datetime
import json
from pathlib import Path
from typing import Any, Optional
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.auth.dependencies import get_current_user
from app.database import get_db
from app.individual.ai_lab.langgraph_advisor import run_langgraph_advisor
from app.individual.ai_lab.nlp_engine import parse_financial_text, evaluate_nlp_pipeline
from app.mcp_server import mcp as mcp_server, bind_http_caller_email, reset_http_caller_email
from app.utils.exceptions import bad_request, forbidden

router = APIRouter(prefix="/ai-lab", tags=["Individual - AI, NLP, LangGraph & MCP Lab"])


class NLPParseRequest(BaseModel):
    text: str = Field(..., min_length=2, max_length=500)


class LangGraphRequest(BaseModel):
    query: str = Field(..., min_length=3, max_length=1000)
    focus_mode: str = Field("AUTO", pattern="^(AUTO|CASHFLOW|PORTFOLIO|TAX_CREDIT|BUSINESS|TWIN|FULL)$")
    org_id: Optional[str] = None


class MCPCallRequest(BaseModel):
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class MCPResourceRequest(BaseModel):
    uri: str


@router.post("/nlp/parse")
async def nlp_parse(
    body: NLPParseRequest,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Parse natural language expense/income text using spaCy/tokenization + feedback-trained ML classifier."""
    feedback_rows = [
        doc async for doc in db.expense_classifier_feedback.find(
            {"user_id": current_user["_id"]}
        ).sort("created_at", -1).limit(200)
    ]
    return parse_financial_text(body.text, feedback_rows=feedback_rows)


@router.post("/nlp/commit")
async def nlp_parse_and_commit(
    body: NLPParseRequest,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Parse natural language text and immediately persist it to Expenses or Income."""
    feedback_rows = [
        doc async for doc in db.expense_classifier_feedback.find(
            {"user_id": current_user["_id"]}
        ).sort("created_at", -1).limit(200)
    ]
    parsed = parse_financial_text(body.text, feedback_rows=feedback_rows)
    if parsed["amount"] is None or parsed["amount"] <= 0:
        raise bad_request("Could not detect a valid ₹ amount in your sentence. Try e.g. 'Spent 450 on Swiggy via UPI'.")

    now = datetime.utcnow()
    tx_date = datetime.fromisoformat(parsed["date"])
    user_id = current_user["_id"]

    if parsed["intent"] == "LOG_INCOME":
        doc = {
            "user_id": user_id,
            "source": parsed["income_source"],
            "amount": float(parsed["amount"]),
            "frequency": "ONE_TIME",
            "description": parsed["description"],
            "date": tx_date,
            "is_active": True,
            "created_at": now,
        }
        res = await db.income.insert_one(doc)
        return {
            "saved_to": "income",
            "record_id": str(res.inserted_id),
            "parsed": parsed,
        }

    doc = {
        "user_id": user_id,
        "amount": float(parsed["amount"]),
        "category": parsed["category"],
        "description": parsed["description"],
        "date": tx_date,
        "payment_method": parsed["payment_method"],
        "merchant": parsed["merchant"],
        "is_anomaly": False,
        "anomaly_reason": None,
        "ml_category_confidence": parsed["confidence"],
        "created_at": now,
        "updated_at": now,
    }
    res = await db.expenses.insert_one(doc)
    return {
        "saved_to": "expenses",
        "record_id": str(res.inserted_id),
        "parsed": parsed,
    }


@router.post("/langgraph/run")
async def run_langgraph(
    body: LangGraphRequest,
    current_user: dict = Depends(get_current_user),
):
    """Execute the LangChain + LangGraph multi-agent advisory pipeline (including Business CFO & Financial Twin)."""
    return await run_langgraph_advisor(
        user_id=current_user["_id"],
        query=body.query,
        focus_mode=body.focus_mode,
        org_id=body.org_id,
    )


@router.get("/eval")
async def evaluate_ai_lab(
    extended: bool = False,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Run deterministic evaluation benchmark on NLP + feedback-trained classifier."""
    feedback_rows = [
        doc async for doc in db.expense_classifier_feedback.find(
            {"user_id": current_user["_id"]}
        ).sort("created_at", -1).limit(200)
    ]
    return evaluate_nlp_pipeline(feedback_rows=feedback_rows, extended=extended)


@router.get("/mcp/manifest")
async def get_mcp_manifest(
    current_user: dict = Depends(get_current_user),
):
    """Inspect live tools & resources registered on the MCPServer('ai-financial-os-individual')."""
    tools = await mcp_server.list_tools()
    resources = await mcp_server.list_resources()
    backend_dir = str(Path(__file__).resolve().parents[3])

    return {
        "server_name": mcp_server.name,
        "transport": "stdio / in-process",
        "user_email": current_user["email"],
        "tools": [
            {
                "name": t.name,
                "description": t.description,
                "input_schema": getattr(t, "input_schema", getattr(t, "inputSchema", {})),
            }
            for t in tools
        ],
        "resources": [
            {
                "uri": str(r.uri),
                "name": r.name,
                "description": r.description,
                "mime_type": getattr(r, "mime_type", getattr(r, "mimeType", "application/json")),
            }
            for r in resources
        ],
        "client_config": {
            "mcpServers": {
                "ai-financial-os": {
                    "command": "python",
                    "args": ["-m", "app.mcp_server"],
                    "cwd": backend_dir,
                }
            }
        },
    }


@router.post("/mcp/call")
async def call_mcp_tool(
    body: MCPCallRequest,
    current_user: dict = Depends(get_current_user),
):
    """Execute a tool directly on the MCPServer instance (enforces caller identity)."""
    args = dict(body.arguments or {})
    if body.name != "parse_financial_nlp_command":
        supplied_email = args.get("user_email")
        if supplied_email and str(supplied_email).strip().lower() != current_user["email"].strip().lower():
            raise forbidden()
        args["user_email"] = current_user["email"]

    ctx_tok = bind_http_caller_email(current_user["email"])
    try:
        result = await mcp_server.call_tool(body.name, args)
    finally:
        reset_http_caller_email(ctx_tok)
    # Extract text blocks from MCP CallToolResult / sequence
    contents = result.content if hasattr(result, "content") else result
    texts = []
    for c in contents:
        texts.append(getattr(c, "text", str(c)))
    raw_output = "\n".join(texts)

    parsed_json: Optional[Any] = None
    try:
        parsed_json = json.loads(raw_output)
    except Exception:
        pass

    return {
        "tool": body.name,
        "arguments": args,
        "raw": raw_output,
        "parsed": parsed_json,
    }


@router.post("/mcp/resource")
async def read_mcp_resource(
    body: MCPResourceRequest,
    current_user: dict = Depends(get_current_user),
):
    """Read an MCP resource URI directly from the MCPServer."""
    res = await mcp_server.read_resource(body.uri)
    blocks = res.contents if hasattr(res, "contents") else res
    texts = [getattr(b, "content", getattr(b, "text", str(b))) for b in blocks]
    return {"uri": body.uri, "content": "\n".join(texts)}
