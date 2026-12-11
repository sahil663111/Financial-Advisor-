"""
Model Context Protocol (MCP) Server for AI Financial OS (Individual Section).

Can be run standalone over stdio for Claude Desktop / Cursor / Antigravity:
    python -m app.mcp_server
and is also queried directly by the in-app MCP Explorer endpoints.
"""
import asyncio
from contextvars import ContextVar
import json
import os
from typing import Optional

import inspect
try:
    from mcp.server.mcpserver import MCPServer
except Exception:
    class _ToolDef:
        def __init__(self, name: str, description: str, fn):
            self.name = name
            self.description = description
            self.fn = fn
            sig = inspect.signature(fn)
            self.input_schema = {
                "type": "object",
                "properties": {k: {"type": "string"} for k in sig.parameters},
            }

    class _ResourceDef:
        def __init__(self, uri: str, name: str, description: str, fn):
            self.uri = uri
            self.name = name
            self.description = description
            self.mime_type = "application/json"
            self.fn = fn

    class _TextBlock:
        def __init__(self, text: str):
            self.text = text
            self.content = text

    class MCPServer:
        def __init__(self, name: str):
            self.name = name
            self._tools: dict[str, _ToolDef] = {}
            self._resources: dict[str, _ResourceDef] = {}

        def tool(self):
            def _dec(fn):
                self._tools[fn.__name__] = _ToolDef(fn.__name__, (fn.__doc__ or "").strip(), fn)
                return fn
            return _dec

        def resource(self, uri: str):
            def _dec(fn):
                self._resources[uri] = _ResourceDef(uri, fn.__name__, (fn.__doc__ or "").strip(), fn)
                return fn
            return _dec

        async def list_tools(self):
            return list(self._tools.values())

        async def list_resources(self):
            return list(self._resources.values())

        async def call_tool(self, name: str, arguments: dict):
            if name not in self._tools:
                raise ValueError(f"Unknown MCP tool: {name}")
            fn = self._tools[name].fn
            res = await fn(**arguments) if inspect.iscoroutinefunction(fn) else fn(**arguments)
            return [_TextBlock(str(res))]

        async def read_resource(self, uri: str):
            if uri not in self._resources:
                raise ValueError(f"Unknown MCP resource: {uri}")
            fn = self._resources[uri].fn
            res = await fn() if inspect.iscoroutinefunction(fn) else fn()
            return [_TextBlock(str(res))]

        async def run_stdio_async(self):
            raise RuntimeError("Install the 'mcp' package to run stdio transport")

from app.database import connect_to_mongodb, get_db
from app.individual.ai.tools.financial_tools import (
    get_budgets_and_pots_summary,
    get_financial_summary,
    get_investments,
    get_personalized_age_plan,
    get_subscriptions_summary,
)
from app.individual.ai_lab.nlp_engine import parse_financial_text

mcp = MCPServer("ai-financial-os-individual")


_HTTP_CALLER_EMAIL: ContextVar[Optional[str]] = ContextVar("_HTTP_CALLER_EMAIL", default=None)


def bind_http_caller_email(email: Optional[str]):
    return _HTTP_CALLER_EMAIL.set(email.strip().lower() if email else None)


def reset_http_caller_email(token) -> None:
    _HTTP_CALLER_EMAIL.reset(token)


def _get_authorized_mcp_email() -> Optional[str]:
    http_email = _HTTP_CALLER_EMAIL.get()
    if http_email:
        return http_email
    val = os.getenv("MCP_AUTHORIZED_USER_EMAIL", "").strip().lower()
    return val or None


async def _resolve_user_id(user_email: Optional[str] = None) -> str:
    """
    Fail-closed MCP user resolution:
    - HTTP API callers bind verified JWT identity via `_HTTP_CALLER_EMAIL` ContextVar.
    - Standalone stdio callers must configure `MCP_AUTHORIZED_USER_EMAIL` (fail closed otherwise).
    """
    authorized_email = _get_authorized_mcp_email()
    requested = (user_email or "").strip().lower()

    if not authorized_email:
        raise PermissionError(
            "MCP access denied: set MCP_AUTHORIZED_USER_EMAIL for standalone stdio or invoke via authenticated HTTP API."
        )

    if requested and requested != authorized_email:
        raise PermissionError(
            f"MCP caller is scoped to '{authorized_email}' and cannot access '{user_email}'."
        )
    target_email = authorized_email

    db = get_db()
    if db is None:
        await connect_to_mongodb()
        db = get_db()
    user = await db.users.find_one({"email": target_email})
    if not user:
        raise ValueError(f"User with email '{target_email}' not found")
    return str(user["_id"])


@mcp.tool()
async def get_individual_financial_summary(user_email: Optional[str] = None) -> str:
    """Get monthly income, expenses, savings rate, portfolio value, and credit score for the authorized individual user."""
    uid = await _resolve_user_id(user_email)
    data = await get_financial_summary(uid)
    return json.dumps(data, indent=2, default=str)


@mcp.tool()
async def get_age_based_glide_path_plan(
    user_email: Optional[str] = None,
    age: Optional[int] = None,
) -> str:
    """Compute age-based decaying risk score, target Equity/Debt/Gold mix, and personalized suggestions."""
    uid = await _resolve_user_id(user_email)
    data = await get_personalized_age_plan(uid, age=age)
    return json.dumps(data, indent=2, default=str)


@mcp.tool()
async def get_budgets_and_pots(user_email: Optional[str] = None) -> str:
    """Fetch live monthly category budget utilization and Jupiter-style savings pots."""
    uid = await _resolve_user_id(user_email)
    data = await get_budgets_and_pots_summary(uid)
    return json.dumps(data, indent=2, default=str)


@mcp.tool()
async def get_recurring_subscriptions(user_email: Optional[str] = None) -> str:
    """Fetch active recurring bills, subscriptions, monthly burn, and upcoming due dates."""
    uid = await _resolve_user_id(user_email)
    data = await get_subscriptions_summary(uid)
    return json.dumps(data, indent=2, default=str)


@mcp.tool()
async def get_portfolio_holdings(user_email: Optional[str] = None) -> str:
    """Fetch individual investment holdings, total P&L, and returns."""
    uid = await _resolve_user_id(user_email)
    data = await get_investments(uid)
    return json.dumps(data, indent=2, default=str)


@mcp.tool()
async def parse_financial_nlp_command(text: str) -> str:
    """Parse natural-language expense/income text using spaCy + TF-IDF NLP into structured fields."""
    return json.dumps(parse_financial_text(text), indent=2, default=str)


@mcp.resource("financial://individual/schema")
def get_financial_schema() -> str:
    """Return the Individual Financial OS collection schema and expense categories."""
    return json.dumps({
        "expense_categories": [
            "FOOD", "TRAVEL", "SHOPPING", "BILLS", "RENT",
            "EMI", "MEDICAL", "EDUCATION", "ENTERTAINMENT", "INVESTMENT", "OTHER",
        ],
        "asset_types": ["STOCKS", "MUTUAL_FUNDS", "ETF", "BONDS", "FD", "GOLD", "OTHER"],
        "risk_profiles": ["CONSERVATIVE", "MODERATE", "AGGRESSIVE"],
    }, indent=2)


@mcp.resource("financial://individual/tax-slabs-india")
def get_india_tax_slabs() -> str:
    """Return Indian FY 2024-25 New & Old regime slab overview."""
    return json.dumps({
        "new_regime": {
            "0-3L": "0%", "3L-7L": "5%", "7L-10L": "10%",
            "10L-12L": "15%", "12L-15L": "20%", "15L+": "30%",
            "standard_deduction": 75000,
        },
        "ltcg_equity_exemption": 125000,
    }, indent=2)


if __name__ == "__main__":
    asyncio.run(mcp.run_stdio_async())
