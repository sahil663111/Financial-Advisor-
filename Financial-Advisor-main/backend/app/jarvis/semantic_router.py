"""
JARVIS Semantic Intent Router (TF-IDF + LogisticRegression).

Provides fast offline (<5ms) calibrated semantic routing for natural paraphrases
before falling back to cloud/local LLM generation, while never bypassing deterministic
safety guards, strict Pydantic schemas, or approval workflows.
"""
from functools import lru_cache
from typing import Any, Optional

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, Pipeline


_LABELED_UTTERANCES: list[tuple[str, str]] = [
    # Personal spending & budgets
    ("How much did I spend on groceries lately?", "expense.summary"),
    ("Break down my food expenses for this month", "expense.summary"),
    ("Summarize my recent expenses by category", "expense.summary"),
    ("Compare my expenses between this month and last month", "expense.compare_monthly"),
    ("Did my monthly spending go up compared to last month?", "expense.compare_monthly"),
    ("Show month over month expense comparison chart", "expense.compare_monthly"),
    ("Where do my monthly budgets stand right now?", "budget.list"),
    ("Show me all category spending caps", "budget.list"),
    ("List my active monthly category budgets", "budget.list"),
    ("Which budgets might go over before month end?", "budget.ml_forecast"),
    ("Could my budgets overshoot before the end of the month?", "budget.ml_forecast"),
    ("Forecast my category budget overruns for this month", "budget.ml_forecast"),
    ("Predict mid month budget overrun risk", "budget.ml_forecast"),
    ("What recurring bills and subscriptions am I paying?", "subscription.list"),
    ("List my active monthly subscriptions", "subscription.list"),
    ("Show my recurring subscription charges", "subscription.list"),
    ("Scan my expenses for hidden recurring subscriptions", "subscription.detect_recurring"),
    ("Detect recurring merchant payment patterns", "subscription.detect_recurring"),
    ("Find repeated recurring bills from expense history", "subscription.detect_recurring"),
    ("How much salary and income came in recently?", "income.summary"),
    ("Give me a breakdown of my monthly income streams", "income.summary"),
    ("What is my total earned income this month?", "income.summary"),
    ("What is my total assets minus liabilities net worth?", "net_worth.summary"),
    ("Should I use avalanche or snowball to pay down debt?", "net_worth.summary"),
    ("Compare debt payoff strategies and show net worth", "net_worth.summary"),
    ("How is my stock and mutual fund portfolio doing?", "investment.portfolio_summary"),
    ("Summarize my investment holdings and unrealized PnL", "investment.portfolio_summary"),
    ("Show current value of my investment portfolio", "investment.portfolio_summary"),
    ("Check my portfolio diversification and downside risk", "investment.ml_risk"),
    ("Run a Value at Risk and cluster check on my holdings", "investment.ml_risk"),
    ("Analyze portfolio correlation clusters and monthly VaR", "investment.ml_risk"),
    ("Which tax regime saves me more under old vs new slabs?", "tax.estimate"),
    ("Estimate my FY 2024-25 income tax liability", "tax.estimate"),
    ("Compare old vs new tax regime savings", "tax.estimate"),
    ("Check my credit score and overall financial health", "credit.health_check"),
    ("What is my financial health score and credit risk?", "credit.health_check"),
    ("Review my credit profile utilization and health score", "credit.health_check"),
    ("How many months does my emergency fund cover?", "emergency_fund.check"),
    ("Am I covered for six months of emergency expenses?", "emergency_fund.check"),
    ("Check my emergency fund liquidity readiness", "emergency_fund.check"),
    ("What financial goals do I currently have active?", "goal.list"),
    ("List all my savings goals and target progress", "goal.list"),
    ("Show progress toward my active goals", "goal.list"),
    ("How much extra monthly saving do I need for my goal?", "goal.reverse_plan"),
    ("Run reverse goal planner optimization for affordability", "goal.reverse_plan"),
    ("Find minimum monthly savings needed to hit my goal", "goal.reverse_plan"),
    ("Simulate my retirement FIRE probability", "simulation.fire"),
    ("Run Monte Carlo FIRE retirement simulation", "simulation.fire"),
    ("Check financial independence retirement runway", "simulation.fire"),
    ("Give me an age-adjusted asset allocation glide path", "plan.personalized_advice"),
    ("Recommend an age-based personalized investment plan", "plan.personalized_advice"),
    ("Generate personalized allocation based on my age", "plan.personalized_advice"),
    # Business CFO & ML
    ("Summarize company revenue, cash and profit", "business.summary"),
    ("Give me the business financial KPI summary", "business.summary"),
    ("How is the business cash and revenue performing?", "business.summary"),
    ("Project business cash flow for the next quarter", "business.forecast"),
    ("Generate 3 month company revenue and expense forecast", "business.forecast"),
    ("Show backtested cashflow forecast for the organization", "business.forecast"),
    ("Which customer invoices are at risk of late payment?", "business.invoice_delays"),
    ("Predict overdue invoice payment delay days", "business.invoice_delays"),
    ("Check invoice delay probabilities on open receivables", "business.invoice_delays"),
    ("Flag unusual suspicious business expenses", "business.anomalies"),
    ("Detect outlier anomalous company transactions", "business.anomalies"),
    ("Show Isolation Forest expense anomalies", "business.anomalies"),
    ("Check ML model drift and accuracy metrics", "business.ml_monitoring"),
    ("Inspect PSI and KS drift alerts in ML monitoring", "business.ml_monitoring"),
    ("Show business ML lifecycle and model health", "business.ml_monitoring"),
    ("Stress test business cash runway under a revenue dip", "business.stress_test"),
    ("Simulate business financial shock scenario on cash flow", "business.stress_test"),
    ("Run worst-case stress test on company runway", "business.stress_test"),
    ("Cluster our B2B customers by payment speed and revenue concentration", "business.customer_segments"),
    ("Segment clients into fast payers and delay risks", "business.customer_segments"),
    ("Analyze customer RFM segments and HHI concentration", "business.customer_segments"),
    ("Scan recent company expenses for duplicate bills", "business.duplicate_scan"),
    ("Find duplicate invoices or double billed expenses", "business.duplicate_scan"),
    ("Check for duplicate vendor postings in business expenses", "business.duplicate_scan"),
    ("Compute our GST output tax minus input tax credit", "business.gst_summary"),
    ("Show business GST liability and ITC summary", "business.gst_summary"),
    ("Check net GST payable and compliance calendar", "business.gst_summary"),
    ("Check our double-entry trial balance debits and credits", "business.trial_balance"),
    ("Verify whether company trial balance is balanced", "business.trial_balance"),
    ("Show COA debits and credits in trial balance", "business.trial_balance"),
    ("Evaluate our business health score and default risk", "business.health_and_credit"),
    ("Check SME credit risk and business health score", "business.health_and_credit"),
    ("Assess company financial health and distress probability", "business.health_and_credit"),
    ("Show active employees and latest payroll run totals", "business.payroll_summary"),
    ("Summarize organization headcount and monthly payroll runs", "business.payroll_summary"),
    ("Check business payroll payout status", "business.payroll_summary"),
    ("Simulate withdrawing cash from the business safely", "twin.simulate"),
    ("Can the owner draw money and hire staff under Financial Twin?", "twin.simulate"),
    ("Run linked personal and business Financial Twin simulation", "twin.simulate"),
    ("List active proactive monitoring alert rules", "alert.list"),
    ("Show configured JARVIS financial alert rules", "alert.list"),
    ("Check my active threshold alert monitors", "alert.list"),
]


class JarvisSemanticRouter:
    """Calibrated TF-IDF + LogisticRegression intent/tool router for JARVIS."""

    model_version: str = "tfidf-intent-logreg-v1"

    def __init__(self, confidence_threshold: float = 0.28) -> None:
        self.confidence_threshold = confidence_threshold
        self._pipeline = Pipeline([
            (
                "features",
                FeatureUnion([
                    ("word", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)),
                    ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 4), sublinear_tf=True)),
                ]),
            ),
            ("clf", LogisticRegression(C=8.0, max_iter=500, random_state=42)),
        ])
        texts = [t for t, _ in _LABELED_UTTERANCES]
        labels = [lbl for _, lbl in _LABELED_UTTERANCES]
        self._pipeline.fit(texts, labels)
        self._classes = list(self._pipeline.classes_)

    def predict(self, text: str) -> Optional[dict[str, Any]]:
        cleaned = (text or "").strip()
        if len(cleaned) < 4:
            return None
        probs = self._pipeline.predict_proba([cleaned])[0]
        best_idx = int(np.argmax(probs))
        conf = float(probs[best_idx])
        tool = self._classes[best_idx]
        if conf < self.confidence_threshold:
            return None
        return {
            "tool": tool,
            "confidence": round(conf, 3),
            "model_version": self.model_version,
        }

    def evaluate_training_corpus(self) -> dict[str, Any]:
        correct = 0
        for text, expected in _LABELED_UTTERANCES:
            probs = self._pipeline.predict_proba([text])[0]
            pred = self._classes[int(np.argmax(probs))]
            if pred == expected:
                correct += 1
        total = len(_LABELED_UTTERANCES)
        return {
            "model_version": self.model_version,
            "samples": total,
            "classes": len(self._classes),
            "accuracy": round(correct / max(total, 1), 4),
            "confidence_threshold": self.confidence_threshold,
        }


@lru_cache(maxsize=1)
def get_semantic_router() -> JarvisSemanticRouter:
    return JarvisSemanticRouter()
