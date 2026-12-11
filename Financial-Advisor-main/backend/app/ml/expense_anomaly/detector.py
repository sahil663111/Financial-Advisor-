"""
Expense Anomaly Detector — Isolation Forest + Robust MAD (v2)
Combines multivariate Isolation Forest with Median Absolute Deviation (MAD)
for resilient anomaly detection on skewed financial expense data.
"""
from typing import Iterable, Optional
import numpy as np
from sklearn.ensemble import IsolationForest


class AnomalyDetector:
    """
    Detects expense anomalies using Isolation Forest + Robust Modified Z-Score (MAD).
    Gracefully falls back to robust MAD when fewer than 8 historical samples exist.
    """
    model_version: str = "isolation-forest-mad-v2"
    threshold_sigma: float = 2.5
    min_iforest_samples: int = 8

    def _modified_z_score(self, amount: float, values: np.ndarray) -> tuple[float, float, float]:
        median = float(np.median(values))
        mad = float(np.median(np.abs(values - median)))
        if mad > 1e-6:
            z = 0.6745 * (amount - median) / mad
            scale = mad / 0.6745
        else:
            mean = float(np.mean(values))
            std = float(np.std(values)) or max(median * 0.25, 1.0)
            z = (amount - mean) / std
            scale = std
        return float(z), median, float(scale)

    def detect(
        self,
        amount: float,
        category: str,
        historical_avg: float,
        historical_std: float,
        sample_count: int,
        historical_amounts: Optional[Iterable[float]] = None,
    ) -> dict:
        """
        Detect whether a single expense amount is anomalous.
        If `historical_amounts` has >= 8 entries, runs Isolation Forest + MAD.
        Otherwise uses robust MAD / Z-score fallback (requires >= 3 samples).
        """
        amounts_list = [float(a) for a in historical_amounts] if historical_amounts is not None else []
        effective_count = max(sample_count, len(amounts_list))
        if effective_count < 3:
            return {"is_anomaly": False, "z_score": 0.0, "reason": None, "severity": None, "algorithm": "insufficient_data"}

        if len(amounts_list) >= self.min_iforest_samples:
            arr = np.asarray(amounts_list, dtype=float)
            mod_z, median, scale = self._modified_z_score(amount, arr)

            # Build 4D feature matrix: amount, log1p(amount), ratio to median, normalized deviation
            safe_med = max(median, 1.0)
            X_train = np.column_stack([
                arr,
                np.log1p(np.maximum(arr, 0.0)),
                arr / safe_med,
                np.abs(arr - median) / max(scale, 1.0),
            ])
            x_cand = np.array([[
                amount,
                np.log1p(max(amount, 0.0)),
                amount / safe_med,
                abs(amount - median) / max(scale, 1.0),
            ]])

            iso = IsolationForest(
                n_estimators=100,
                contamination=0.08,
                random_state=42,
            )
            iso.fit(X_train)
            pred = int(iso.predict(x_cand)[0])
            if_score = float(iso.decision_function(x_cand)[0])

            # Flag upward spikes caught by Isolation Forest or strong MAD outlier
            is_high_outlier = (pred == -1 and amount > median * 1.4) or mod_z > 3.0
            if is_high_outlier:
                severity = "HIGH" if (mod_z > 4.0 or if_score < -0.15) else "MEDIUM"
                return {
                    "is_anomaly": True,
                    "z_score": round(mod_z, 2),
                    "iforest_score": round(if_score, 4),
                    "severity": severity,
                    "algorithm": "isolation_forest+mad",
                    "reason": (
                        f"Isolation Forest & robust baseline flagged this {category.lower()} expense (₹{amount:,.0f}). "
                        f"Typical median is ₹{median:,.0f} (normal range ₹{max(0.0, median - scale):,.0f}–₹{median + scale:,.0f})."
                    ),
                }
            return {
                "is_anomaly": False,
                "z_score": round(mod_z, 2),
                "iforest_score": round(if_score, 4),
                "severity": None,
                "algorithm": "isolation_forest+mad",
                "reason": None,
            }

        # Fallback for 3..7 samples (summary stats only)
        std = historical_std or max(historical_avg * 0.3, 1.0)
        z_score = (amount - historical_avg) / std if std > 0 else 0.0

        if z_score > self.threshold_sigma:
            severity = "HIGH" if z_score > 4.0 else "MEDIUM"
            return {
                "is_anomaly": True,
                "z_score": round(z_score, 2),
                "severity": severity,
                "algorithm": "zscore_fallback",
                "reason": (
                    f"This {category.lower()} expense (₹{amount:,.0f}) is unusually high. "
                    f"Your typical range is ₹{max(0.0, historical_avg - std):,.0f}–₹{historical_avg + std:,.0f} "
                    f"(avg ₹{historical_avg:,.0f})."
                ),
            }

        return {
            "is_anomaly": False,
            "z_score": round(z_score, 2),
            "severity": None,
            "algorithm": "zscore_fallback",
            "reason": None,
        }

    def get_model_info(self) -> dict:
        return {
            "model_version": self.model_version,
            "type": "isolation_forest_and_mad",
            "min_iforest_samples": self.min_iforest_samples,
            "threshold_sigma": self.threshold_sigma,
        }
