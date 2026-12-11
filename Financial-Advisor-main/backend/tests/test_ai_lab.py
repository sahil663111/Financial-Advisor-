"""Unit tests for the Individual AI Lab: spaCy+TF-IDF NLP, LangGraph routing, and MCPServer."""
import asyncio
import json

from app.individual.ai_lab.langgraph_advisor import _route_edge, build_advisor_graph
from app.individual.ai_lab.nlp_engine import parse_financial_text
from app.mcp_server import mcp as mcp_server


def test_nlp_parse_expense_swiggy():
    parsed = parse_financial_text("Spent 450 rs on Swiggy dinner via UPI yesterday")
    assert parsed["intent"] == "LOG_EXPENSE"
    assert parsed["amount"] == 450.0
    assert parsed["category"] == "FOOD"
    assert parsed["payment_method"] == "UPI"
    assert parsed["date_label"] == "yesterday"
    assert len(parsed["tokens"]) >= 6


def test_nlp_parse_income_salary_lakh():
    parsed = parse_financial_text("Received 1.2L salary from TechCorp")
    assert parsed["intent"] == "LOG_INCOME"
    assert parsed["amount"] == 120000.0
    assert parsed["income_source"] == "SALARY"


def test_nlp_parse_investment_sip():
    parsed = parse_financial_text("Invested 15k in Nifty 50 SIP")
    assert parsed["amount"] == 15000.0
    assert parsed["category"] == "INVESTMENT"


def test_mcp_server_tools_and_resources():
    tools = asyncio.run(mcp_server.list_tools())
    resources = asyncio.run(mcp_server.list_resources())

    tool_names = {t.name for t in tools}
    assert len(tool_names) >= 6
    assert {
        "get_individual_financial_summary",
        "get_age_based_glide_path_plan",
        "get_budgets_and_pots",
        "get_recurring_subscriptions",
        "get_portfolio_holdings",
        "parse_financial_nlp_command",
    }.issubset(tool_names)

    resource_uris = {str(r.uri) for r in resources}
    assert "financial://individual/schema" in resource_uris
    assert "financial://individual/tax-slabs-india" in resource_uris


def test_mcp_call_nlp_tool():
    res = asyncio.run(
        mcp_server.call_tool(
            "parse_financial_nlp_command",
            {"text": "Paid 2499 for Airtel WiFi bill on card"},
        )
    )
    items = getattr(res, "content", res) if not isinstance(res, list) else res
    text_blob = "\n".join(getattr(c, "text", str(c)) for c in items)
    payload = json.loads(text_blob)
    assert payload["amount"] == 2499.0
    assert payload["category"] == "BILLS"
    assert payload["payment_method"] == "CARD"


def test_langgraph_topology_and_routing():
    graph = build_advisor_graph()
    graph_repr = graph.get_graph()
    node_ids = set(graph_repr.nodes.keys())
    assert {
        "router_node",
        "cashflow_budget_agent",
        "portfolio_age_agent",
        "tax_credit_agent",
        "synthesizer_node",
    }.issubset(node_ids)

    assert _route_edge({"route": "CASHFLOW"}) == "cashflow_budget_agent"
    assert _route_edge({"route": "PORTFOLIO"}) == "portfolio_age_agent"
    assert _route_edge({"route": "TAX_CREDIT"}) == "tax_credit_agent"
    assert _route_edge({"route": "FULL"}) == "cashflow_budget_agent"
