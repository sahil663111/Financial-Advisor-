"""Unit tests for Individual Net Worth debt payoff simulator & subscription cycles."""
from datetime import datetime
from app.individual.net_worth.router import _simulate_strategy
from app.individual.subscriptions.router import _advance_due_date, _monthly_equivalent


def test_avalanche_saves_more_or_equal_interest_than_baseline():
    debts = [
        {"name": "Personal Loan", "amount": 200000, "interest_rate": 14.0, "monthly_emi": 6000},
        {"name": "Credit Card", "amount": 40000, "interest_rate": 36.0, "monthly_emi": 3000},
    ]
    baseline = _simulate_strategy(debts, 0.0, "AVALANCHE")
    avalanche = _simulate_strategy(debts, 5000.0, "AVALANCHE")
    snowball = _simulate_strategy(debts, 5000.0, "SNOWBALL")

    assert avalanche["months"] < baseline["months"]
    assert avalanche["total_interest"] < baseline["total_interest"]
    assert avalanche["order"][0] == "Credit Card"
    assert snowball["months"] < baseline["months"]


def test_subscription_cycle_helpers():
    assert round(_monthly_equivalent(12000, "YEARLY"), 2) == 1000.0
    assert round(_monthly_equivalent(3000, "QUARTERLY"), 2) == 1000.0
    assert _monthly_equivalent(999, "MONTHLY") == 999.0

    d = datetime(2026, 12, 1)
    assert _advance_due_date(d, "MONTHLY") == datetime(2027, 1, 1)
    assert _advance_due_date(d, "QUARTERLY") == datetime(2027, 3, 1)
    assert _advance_due_date(d, "YEARLY") == datetime(2027, 12, 1)
