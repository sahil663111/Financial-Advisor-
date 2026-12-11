from app.jarvis.planner import build_deterministic_plan
from app.jarvis.schemas import FrontendContextEnvelope

def plan(text, turn_state=None):
    return build_deterministic_plan(raw_text=text,
        context=FrontendContextEnvelope(page_key="individual_dashboard", current_path="/individual/dashboard", filters={}),
        thread_context={"turn_state": turn_state or {}})

def test_generic_spending_concern_offers_analysis_without_unsolicited_tools():
    result = plan("I think I'm spending too much.")
    assert result.intent == "offer_spending_analysis"
    assert result.steps == []
    assert result.expecting_follow_up

def test_yes_resolves_only_server_owned_read_offer_never_a_mutation():
    result = plan("Yes, please", {"pending_read_offer": "expense_compare"})
    assert [step.tool for step in result.steps] == ["expense.compare_monthly"]
    unrelated = plan("Yes, please")
    assert unrelated is None or all("commit" not in step.tool for step in unrelated.steps)
    pending = plan("Yes, please", {"pending_read_offer": "expense_compare", "pending_proposal": {"tool_name": "expense.commit_create"}})
    assert pending is None or all("commit" not in step.tool for step in pending.steps)
