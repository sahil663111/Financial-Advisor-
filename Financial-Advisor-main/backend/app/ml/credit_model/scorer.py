"""
Personal Credit Scorer v2 — Gradient Boosting + Feature Attributions.

Upgrades v1 weighted scoring with a trained scikit-learn GradientBoostingRegressor
and GradientBoostingClassifier (distress probability) calibrated on deterministic
synthetic credit profiles, plus per-feature point attributions.
Supports retraining via `fit_from_real_outcomes` when labeled bureau/repayment data exists.

All scores remain ESTIMATED credit health indicators — never official CIBIL/bureau scores.
"""
from typing import Any, Optional
import numpy as np
from sklearn.ensemble import GradientBoostingClassifier, GradientBoostingRegressor


def _build_synthetic_credit_dataset(n: int = 800, seed: int = 42) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    repayment = rng.uniform(55.0, 100.0, size=n)
    utilization = rng.uniform(0.0, 95.0, size=n)
    dti = rng.uniform(0.0, 0.85, size=n)
    accounts = rng.integers(0, 10, size=n).astype(float)
    missed = rng.poisson(0.6, size=n).astype(float)
    loan_to_annual_income = rng.uniform(0.0, 5.0, size=n)

    # Underlying risk signal spanning healthy (750-880) to high-risk (350-620)
    score_raw = (
        560.0
        + 5.2 * (repayment - 50.0)
        - 1.85 * utilization
        - 165.0 * np.maximum(0.0, dti - 0.15)
        - 26.0 * missed
        + 10.0 * np.minimum(accounts, 5.0)
        - 14.0 * np.maximum(0.0, loan_to_annual_income - 2.0)
        + rng.normal(0.0, 12.0, size=n)
    )
    score_target = np.clip(score_raw, 300.0, 900.0)
    distress_label = ((score_target < 650.0) | (missed >= 3) | ((utilization > 80.0) & (dti > 0.55))).astype(int)

    X = np.column_stack([repayment, utilization, dti, accounts, missed, loan_to_annual_income])
    return X, score_target, distress_label


class CreditScorer:
    """
    Estimates credit health (300-900) and financial distress risk using Gradient Boosting.
    ⚠️ This is an ESTIMATED Credit Health indicator, not an official CIBIL/bureau score.
    """

    model_version: str = "gbdt-credit-v2"
    score_min: int = 300
    score_max: int = 900
    feature_names: tuple[str, ...] = (
        "repayment_history_pct",
        "credit_utilization_pct",
        "debt_to_income_ratio",
        "num_credit_accounts",
        "num_missed_payments",
        "loan_to_annual_income",
    )

    def __init__(self) -> None:
        self.training_source: str = "synthetic_calibration"
        self.production_activated: bool = False
        self._reg = GradientBoostingRegressor(n_estimators=80, max_depth=3, learning_rate=0.08, random_state=42)
        self._clf = GradientBoostingClassifier(n_estimators=80, max_depth=3, learning_rate=0.08, random_state=42)
        self._baseline_vec = np.array([[95.0, 30.0, 0.25, 3.0, 0.0, 1.0]], dtype=float)
        self._baseline_score: float = 0.0
        self._fitted: bool = False

    def _ensure_fitted(self) -> None:
        if self._fitted:
            return
        X, y_score, y_distress = _build_synthetic_credit_dataset()
        self._reg.fit(X, y_score)
        self._clf.fit(X, y_distress)
        self._baseline_score = float(self._reg.predict(self._baseline_vec)[0])
        self._fitted = True

    def fit_from_real_outcomes(self, records: list[dict[str, Any]]) -> dict[str, Any]:
        """Retrain regressor & classifier when labeled real repayment/outcome rows (>= 30) are provided."""
        if len(records) < 30:
            return {"trained": False, "reason": "At least 30 labeled credit outcome records required."}
        self._ensure_fitted()
        X_rows, y_scores, y_flags = [], [], []
        for r in records:
            inc = max(float(r.get("monthly_income") or 0.0), 1.0)
            dti = min(1.5, float(r.get("monthly_emi") or 0.0) / inc)
            lti = min(10.0, float(r.get("total_loans") or 0.0) / (inc * 12.0))
            X_rows.append([
                float(r.get("repayment_history_pct", 100.0)),
                float(r.get("credit_utilization_pct", 0.0)),
                dti,
                float(r.get("num_credit_accounts", 0)),
                float(r.get("num_missed_payments", 0)),
                lti,
            ])
            y_scores.append(float(r["target_score"]))
            y_flags.append(int(r.get("defaulted", 0)))
        X = np.asarray(X_rows, dtype=float)
        self._reg.fit(X, np.asarray(y_scores, dtype=float))
        if len(set(y_flags)) >= 2:
            self._clf.fit(X, np.asarray(y_flags, dtype=int))
        self.training_source = "real_labeled_outcomes"
        self.production_activated = True
        self.model_version = "gbdt-credit-v2-real"
        self._baseline_score = float(self._reg.predict(self._baseline_vec)[0])
        self._fitted = True
        return {"trained": True, "samples": len(records), "model_version": self.model_version}

    def score(
        self,
        monthly_income: float,
        total_loans: float,
        monthly_emi: float,
        credit_utilization_pct: float,
        repayment_history_pct: float,
        num_credit_accounts: int,
        num_missed_payments: int,
    ) -> dict[str, Any]:
        self._ensure_fitted()
        dti = min(1.5, monthly_emi / monthly_income) if monthly_income > 0 else 0.85
        lti = min(10.0, total_loans / (monthly_income * 12.0)) if monthly_income > 0 else 4.0

        # Preserve transparent component scores alongside ML prediction
        components = {
            "repayment_history": round(min(repayment_history_pct / 100.0, 1.0) * 35.0, 1),
            "credit_utilization": round(max(0.0, 1.0 - (credit_utilization_pct / 100.0)) * 30.0, 1),
            "debt_to_income": round((max(0.0, 1.0 - (min(dti, 1.0) / 0.5)) * 20.0) if monthly_income > 0 else 0.0, 1),
            "credit_mix": round(min(num_credit_accounts / 5.0, 1.0) * 10.0, 1),
            "payment_consistency": round(max(0.0, 1.0 - (num_missed_payments * 0.2)) * 5.0, 1),
        }

        x_vec = np.array([[
            float(repayment_history_pct),
            float(credit_utilization_pct),
            float(dti),
            float(num_credit_accounts),
            float(num_missed_payments),
            float(lti),
        ]], dtype=float)

        ml_score = float(self._reg.predict(x_vec)[0])
        distress_prob = round(float(self._clf.predict_proba(x_vec)[0][1]), 3)
        score = max(self.score_min, min(self.score_max, int(round(ml_score))))

        # Sensitivity attribution vs healthy baseline profile
        attributions: list[dict[str, Any]] = []
        for idx, fname in enumerate(self.feature_names):
            cf = self._baseline_vec.copy()
            cf[0, idx] = x_vec[0, idx]
            delta_pts = round(float(self._reg.predict(cf)[0]) - self._baseline_score, 1)
            attributions.append({"feature": fname, "impact_points": delta_pts})
        attributions.sort(key=lambda item: abs(item["impact_points"]), reverse=True)

        if score >= 750:
            risk_category = "LOW"
        elif score >= 650:
            risk_category = "MEDIUM"
        else:
            risk_category = "HIGH"

        suggestions = self._generate_suggestions(
            credit_utilization_pct, repayment_history_pct, monthly_emi, monthly_income, num_missed_payments
        )
        trajectory = self._predict_trajectory(score, repayment_history_pct, credit_utilization_pct)

        return {
            "estimated_credit_score": score,
            "risk_category": risk_category,
            "distress_probability": distress_prob,
            "component_scores": components,
            "feature_contributions": attributions,
            "suggestions": suggestions,
            "trajectory": trajectory,
            "model_version": self.model_version,
            "training_source": self.training_source,
            "production_activated": self.production_activated,
            "disclaimer": "This is an estimated credit health score calibrated on synthetic profiles, not an official CIBIL/bureau score.",
        }

    def _generate_suggestions(self, utilization, repayment, emi, income, missed) -> list[str]:
        suggestions = []
        if utilization > 30:
            suggestions.append(f"Reduce credit card utilization below 30% (current: {utilization:.0f}%)")
        if repayment < 95:
            suggestions.append("Maintain 100% on-time payments to improve repayment history")
        if income > 0 and emi / income > 0.4:
            suggestions.append(f"Your EMI/income ratio ({emi/income*100:.0f}%) is high. Aim to keep it below 40%")
        if missed > 0:
            suggestions.append(f"Avoid missed payments — you have {missed} missed payment(s) recorded")
        if not suggestions:
            suggestions.append("Keep maintaining your excellent credit habits!")
        return suggestions

    def _predict_trajectory(self, score, repayment, utilization) -> str:
        if repayment >= 100 and utilization <= 30:
            return "IMPROVING"
        if repayment < 90 or utilization > 70 or score < 620:
            return "DECLINING"
        return "STABLE"

    def get_model_info(self) -> dict[str, Any]:
        return {
            "model_version": self.model_version,
            "type": "gradient_boosting",
            "training_source": self.training_source,
            "production_activated": self.production_activated,
            "features": list(self.feature_names),
        }
