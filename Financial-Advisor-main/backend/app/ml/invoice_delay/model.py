"""
Invoice Payment-Delay & Overdue Risk ML Model.

Predicts:
  1. expected_delay_days (regression: days past due_date; negative = early)
  2. late_probability (classification: probability payment arrives after due_date)

Safeguard:
  Models trained on synthetic data are explicitly tagged:
    training_source = "synthetic"
    production_activated = False
  Real-data models require >= 20 verified paid invoices from the organization.
"""
from datetime import datetime, timedelta
import json
import math
from pathlib import Path
from typing import Any, Optional
import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier, GradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score, roc_auc_score


ARTIFACTS_DIR = Path(__file__).resolve().parent.parent / "artifacts"
SYNTHETIC_MODEL_PATH = ARTIFACTS_DIR / "invoice_delay_synthetic.joblib"
SYNTHETIC_METRICS_PATH = ARTIFACTS_DIR / "invoice_delay_metrics.json"

FEATURE_COLUMNS = [
    "amount",
    "log_amount",
    "payment_terms_days",
    "gst_pct",
    "line_item_count",
    "issue_month",
    "is_quarter_end",
    "customer_hist_avg_delay",
    "customer_hist_late_rate",
    "customer_invoice_count",
]


def generate_synthetic_invoices(n: int = 900, seed: int = 42) -> pd.DataFrame:
    """
    Generate a reproducible synthetic B2B Indian invoice history dataset
    with realistic customer payment archetypes, seasonality, and size effects.
    """
    rng = np.random.default_rng(seed)

    # 30 synthetic customer archetypes with distinct payment discipline
    num_customers = 30
    customer_base_delay = rng.normal(loc=2.5, scale=7.5, size=num_customers)
    customer_volatility = rng.uniform(2.0, 6.0, size=num_customers)
    customer_terms = rng.choice([15, 30, 45, 60], size=num_customers, p=[0.2, 0.45, 0.25, 0.1])

    start_dt = datetime(2024, 1, 1)
    rows = []
    # Track cumulative customer history chronologically (no leakage)
    cust_delays: dict[int, list[float]] = {i: [] for i in range(num_customers)}

    for idx in range(n):
        cust_id = int(rng.integers(0, num_customers))
        issue_dt = start_dt + timedelta(days=int(idx * (700 / n)))
        terms = int(customer_terms[cust_id])
        due_dt = issue_dt + timedelta(days=terms)

        amount = float(np.round(np.exp(rng.normal(10.6, 0.85)), 2))  # ~10k to ~3L INR
        gst_pct = float(rng.choice([0.0, 5.0, 12.0, 18.0], p=[0.08, 0.12, 0.2, 0.6]))
        line_count = int(rng.integers(1, 7))
        issue_month = issue_dt.month
        is_qtr_end = 1 if issue_month in (3, 6, 9, 12) else 0

        hist = cust_delays[cust_id]
        hist_count = len(hist)
        hist_avg_delay = float(np.mean(hist)) if hist else 0.0
        hist_late_rate = float(np.mean([1.0 if d > 0 else 0.0 for d in hist])) if hist else 0.25

        # True underlying DGP (nonlinear + seasonal + size friction + customer habit)
        size_effect = 2.8 * max(0.0, math.log10(max(amount, 1000.0)) - 4.2)
        terms_effect = -0.08 * (terms - 30)
        qtr_effect = 3.2 if is_qtr_end else 0.0
        line_effect = 0.6 * max(0, line_count - 2)
        noise = float(rng.normal(0.0, customer_volatility[cust_id]))

        actual_delay = round(
            customer_base_delay[cust_id] + size_effect + terms_effect + qtr_effect + line_effect + noise,
            1,
        )
        # Cannot pay before issue date
        actual_delay = max(-float(terms) + 1.0, actual_delay)
        days_to_pay = max(1.0, float(terms) + actual_delay)
        paid_dt = issue_dt + timedelta(days=days_to_pay)
        is_late = 1 if actual_delay > 0 else 0

        rows.append({
            "invoice_id": f"SYN-{idx + 1:04d}",
            "customer_id": f"CUST-{cust_id + 1:02d}",
            "issue_date": issue_dt,
            "due_date": due_dt,
            "paid_date": paid_dt,
            "amount": amount,
            "log_amount": math.log1p(amount),
            "payment_terms_days": float(terms),
            "gst_pct": gst_pct,
            "line_item_count": float(line_count),
            "issue_month": float(issue_month),
            "is_quarter_end": float(is_qtr_end),
            "customer_hist_avg_delay": hist_avg_delay,
            "customer_hist_late_rate": hist_late_rate,
            "customer_invoice_count": float(hist_count),
            "delay_days": actual_delay,
            "is_late": is_late,
        })
        cust_delays[cust_id].append(actual_delay)

    return pd.DataFrame(rows)


def train_and_evaluate(
    df: pd.DataFrame,
    training_source: str = "synthetic",
    production_activated: bool = False,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """
    Chronologically split df (80% train / 20% holdout), train GBDT regressor + classifier,
    evaluate against median baseline, and return (bundle, metrics).
    """
    df_sorted = df.sort_values("issue_date").reset_index(drop=True)
    split_idx = max(10, int(len(df_sorted) * 0.8))
    train_df = df_sorted.iloc[:split_idx]
    test_df = df_sorted.iloc[split_idx:]
    if len(test_df) < 5:
        test_df = df_sorted.iloc[-min(5, len(df_sorted)):]

    X_train = train_df[FEATURE_COLUMNS].to_numpy(dtype=float)
    y_train_delay = train_df["delay_days"].to_numpy(dtype=float)
    y_train_late = train_df["is_late"].to_numpy(dtype=int)

    X_test = test_df[FEATURE_COLUMNS].to_numpy(dtype=float)
    y_test_delay = test_df["delay_days"].to_numpy(dtype=float)
    y_test_late = test_df["is_late"].to_numpy(dtype=int)

    reg = GradientBoostingRegressor(
        n_estimators=140,
        learning_rate=0.06,
        max_depth=3,
        subsample=0.85,
        random_state=42,
    )
    reg.fit(X_train, y_train_delay)
    preds_delay = reg.predict(X_test)

    median_baseline = float(np.median(y_train_delay))
    baseline_preds = np.full_like(y_test_delay, median_baseline, dtype=float)

    model_mae = float(mean_absolute_error(y_test_delay, preds_delay))
    baseline_mae = float(mean_absolute_error(y_test_delay, baseline_preds))
    model_rmse = float(math.sqrt(mean_squared_error(y_test_delay, preds_delay)))
    model_r2 = float(r2_score(y_test_delay, preds_delay)) if len(y_test_delay) >= 2 else 0.0

    # Train classifier if both classes exist
    clf = None
    roc_auc = None
    late_acc = None
    if len(np.unique(y_train_late)) >= 2:
        clf = GradientBoostingClassifier(
            n_estimators=120,
            learning_rate=0.06,
            max_depth=3,
            random_state=42,
        )
        clf.fit(X_train, y_train_late)
        if len(np.unique(y_test_late)) >= 2:
            probs = clf.predict_proba(X_test)[:, 1]
            roc_auc = round(float(roc_auc_score(y_test_late, probs)), 4)
        late_acc = round(float(np.mean(clf.predict(X_test) == y_test_late)), 4)

    importances = {
        col: round(float(imp), 4)
        for col, imp in sorted(
            zip(FEATURE_COLUMNS, reg.feature_importances_),
            key=lambda x: x[1],
            reverse=True,
        )
    }

    training_feature_stats = {
        "amount_mean": round(float(train_df["amount"].mean()), 2),
        "amount_std": round(float(train_df["amount"].std(ddof=0) or 1.0), 2),
        "terms_mean": round(float(train_df["payment_terms_days"].mean()), 2),
        "terms_std": round(float(train_df["payment_terms_days"].std(ddof=0) or 1.0), 2),
        "delay_mean": round(float(np.mean(y_train_delay)), 2),
        "delay_std": round(float(np.std(y_train_delay) or 1.0), 2),
        "late_rate": round(float(np.mean(y_train_late)), 4),
    }

    metrics = {
        "model_name": "invoice_payment_delay_gbdt",
        "model_version": "gbdt-delay-v1",
        "training_source": training_source,
        "production_activated": bool(production_activated and training_source != "synthetic"),
        "trained_at": datetime.utcnow().isoformat(),
        "total_samples": int(len(df_sorted)),
        "train_samples": int(len(train_df)),
        "holdout_samples": int(len(test_df)),
        "holdout_mae_days": round(model_mae, 3),
        "baseline_median_mae_days": round(baseline_mae, 3),
        "mae_improvement_days": round(baseline_mae - model_mae, 3),
        "holdout_rmse_days": round(model_rmse, 3),
        "holdout_r2": round(model_r2, 4),
        "late_classification_accuracy": late_acc,
        "late_roc_auc": roc_auc,
        "median_baseline_delay_days": round(median_baseline, 2),
        "feature_importances": importances,
        "training_feature_stats": training_feature_stats,
        "disclaimer": (
            "Synthetic demonstration pipeline only — not validated on real customer invoices."
            if training_source == "synthetic"
            else "Trained on organization historical paid invoices."
        ),
    }

    bundle = {
        "regressor": reg,
        "classifier": clf,
        "feature_columns": FEATURE_COLUMNS,
        "metrics": metrics,
    }
    return bundle, metrics


def save_synthetic_artifact(bundle: dict[str, Any], metrics: dict[str, Any]) -> None:
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, SYNTHETIC_MODEL_PATH)
    SYNTHETIC_METRICS_PATH.write_text(json.dumps(metrics, indent=2), encoding="utf-8")


def load_synthetic_artifact() -> Optional[dict[str, Any]]:
    if SYNTHETIC_MODEL_PATH.exists():
        try:
            bundle = joblib.load(SYNTHETIC_MODEL_PATH)
            metrics = bundle.get("metrics") or {} if isinstance(bundle, dict) else {}
            if "training_feature_stats" not in metrics:
                return None
            return bundle
        except Exception:
            return None
    return None


def predict_invoice_delay(bundle: dict[str, Any], feature_row: dict[str, float]) -> dict[str, Any]:
    x = np.array([[float(feature_row.get(col, 0.0)) for col in FEATURE_COLUMNS]], dtype=float)
    reg = bundle["regressor"]
    clf = bundle.get("classifier")
    pred_delay = float(reg.predict(x)[0])

    if clf is not None:
        late_prob = float(clf.predict_proba(x)[0][1])
    else:
        # Logistic squashing fallback around 0 delay days
        late_prob = 1.0 / (1.0 + math.exp(-0.28 * pred_delay))

    risk_tier = "HIGH" if late_prob >= 0.65 or pred_delay >= 10 else ("MEDIUM" if late_prob >= 0.35 or pred_delay >= 3 else "LOW")
    return {
        "predicted_delay_days": round(pred_delay, 1),
        "late_probability": round(late_prob, 3),
        "risk_tier": risk_tier,
    }
