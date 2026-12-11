"""
Business Credit Risk & Cash-Crunch ML Service.

Combines transparent accounting ratio checks with a calibrated GradientBoostingClassifier
estimating SME cash-crunch / default risk (trained on synthetic SME financial baselines
and clearly labeled as such until real labeled SME outcomes are supplied).
"""
from datetime import datetime
from typing import List

import numpy as np
from sklearn.ensemble import GradientBoostingClassifier

from app.business.finance.cashflow_service import get_cash_metrics
from app.business.finance.statements_service import get_financial_ratios
from app.business.ml.schemas import CreditRiskResponse


def _build_sme_risk_classifier() -> GradientBoostingClassifier:
    rng = np.random.default_rng(101)
    n = 600
    current_ratio = rng.uniform(0.3, 3.5, size=n)
    debt_equity = rng.uniform(0.0, 4.0, size=n)
    net_margin = rng.uniform(-25.0, 35.0, size=n)
    rec_days = rng.uniform(5.0, 140.0, size=n)
    runway = rng.uniform(0.0, 18.0, size=n)

    distress = (
        ((current_ratio < 1.0) & (runway < 3.0))
        | (net_margin < -8.0)
        | ((debt_equity > 2.2) & (rec_days > 80.0))
        | (runway < 1.5)
    ).astype(int)

    X = np.column_stack([current_ratio, debt_equity, net_margin, rec_days, runway])
    clf = GradientBoostingClassifier(n_estimators=60, max_depth=3, learning_rate=0.08, random_state=101)
    clf.fit(X, distress)
    return clf


_SME_RISK_CLF: GradientBoostingClassifier | None = None


def _get_sme_risk_classifier() -> GradientBoostingClassifier:
    global _SME_RISK_CLF
    if _SME_RISK_CLF is None:
        _SME_RISK_CLF = _build_sme_risk_classifier()
    return _SME_RISK_CLF


async def calculate_credit_risk(org_id: str, db) -> CreditRiskResponse:
    """
    Calculate Business Credit Risk (0-1000) + calibrated ML cash-crunch probability.
    """
    ratios_result = await get_financial_ratios(org_id, db)
    ratios = ratios_result.get("ratios", {})
    metrics = await get_cash_metrics(org_id, db)

    score = 500
    positive_factors: List[str] = []
    risk_factors: List[str] = []

    def get_val(key):
        item = ratios.get(key, {})
        val = item.get("value")
        return float(val) if val is not None else None

    current_ratio = get_val("current_ratio")
    if current_ratio is not None:
        if current_ratio >= 2.0:
            score += 100
            positive_factors.append(f"Strong liquidity (Current Ratio: {current_ratio}) indicates excellent ability to cover short-term obligations.")
        elif current_ratio >= 1.0:
            score += 40
        else:
            score -= 100
            risk_factors.append(f"Poor liquidity (Current Ratio: {current_ratio}) suggests potential difficulty paying short-term liabilities.")

    debt_equity = get_val("debt_to_equity")
    if debt_equity is not None:
        if debt_equity < 0.5:
            score += 100
            positive_factors.append(f"Low leverage (Debt-to-Equity: {debt_equity}) indicates conservative financing and lower risk.")
        elif debt_equity > 2.0:
            score -= 100
            risk_factors.append(f"High leverage (Debt-to-Equity: {debt_equity}) increases financial risk in downturns.")

    net_margin = get_val("net_margin")
    if net_margin is not None:
        if net_margin > 15.0:
            score += 150
            positive_factors.append(f"Excellent profitability (Net Margin: {net_margin}%) shows strong bottom-line generation.")
        elif net_margin > 0.0:
            score += 50
            positive_factors.append(f"Positive profitability (Net Margin: {net_margin}%).")
        else:
            score -= 150
            risk_factors.append(f"Negative profitability (Net Margin: {net_margin}%) severely impacts creditworthiness.")

    rec_days = get_val("receivable_days")
    if rec_days is not None:
        if rec_days < 30:
            score += 50
            positive_factors.append("Fast collection of receivables (<30 days) improves cash flow reliability.")
        elif rec_days > 90:
            score -= 50
            risk_factors.append(f"Slow collection of receivables ({rec_days} days) risks cash flow crunches.")

    runway = metrics.get("runway_months")
    cash_bal = float(metrics.get("cash_balance", 0.0) or 0.0)
    if runway is None:
        if cash_bal > 0:
            score += 75
            positive_factors.append(
                f"Positive operating cash flow with zero net burn over the last 3 months (Cash: ₹{cash_bal:,.0f})."
            )
    elif runway >= 12.0:
        score += 100
        positive_factors.append(f"Very strong cash runway ({runway} months) provides significant operational safety.")
    elif runway >= 6.0:
        score += 50
    elif runway > 0 and runway < 3.0:
        score -= 100
        risk_factors.append(f"Critically short cash runway ({runway} months) indicates high default risk.")
    elif runway <= 0:
        score -= 100
        risk_factors.append("Zero cash runway detected with ongoing burn.")

    # Calibrated ML cash-crunch probability
    x_sme = np.array([[
        current_ratio if current_ratio is not None else 1.2,
        debt_equity if debt_equity is not None else 0.8,
        net_margin if net_margin is not None else 5.0,
        rec_days if rec_days is not None else 35.0,
        float(runway) if runway is not None else (12.0 if cash_bal > 0 else 2.0),
    ]], dtype=float)
    ml_distress_prob = round(float(_get_sme_risk_classifier().predict_proba(x_sme)[0, 1]), 3)

    # Light ML blend bounded so deterministic accounting ratios stay primary
    ml_adj = int(round((0.5 - ml_distress_prob) * 80))
    score = max(0, min(1000, score + ml_adj))

    if score >= 750:
        category = "Low Risk"
    elif score >= 500:
        category = "Medium Risk"
    else:
        category = "High Risk"

    now = datetime.utcnow()
    doc = {
        "org_id": org_id,
        "score": score,
        "category": category,
        "positive_factors": positive_factors,
        "risk_factors": risk_factors,
        "ml_distress_probability": ml_distress_prob,
        "model_version": "gbdt-sme-risk-v2",
        "training_source": "synthetic_sme_calibration",
        "created_at": now,
    }
    await db.credit_risk.insert_one(doc)

    return CreditRiskResponse(
        score=score,
        risk_category=category,
        positive_factors=positive_factors,
        risk_factors=risk_factors,
        last_updated=now,
        ml_distress_probability=ml_distress_prob,
        model_version="gbdt-sme-risk-v2",
        training_source="synthetic_sme_calibration",
    )
