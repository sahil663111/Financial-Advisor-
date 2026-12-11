"""
Reproducible training & holdout evaluation script for the Invoice Payment-Delay ML model.
Generates 900 synthetic B2B invoices, trains GradientBoostingRegressor + Classifier,
evaluates against the median baseline on an 80/20 chronological holdout, and writes
artifacts to backend/app/ml/artifacts/.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.ml.invoice_delay.model import (
    generate_synthetic_invoices,
    train_and_evaluate,
    save_synthetic_artifact,
)


def main():
    df = generate_synthetic_invoices(n=900, seed=42)
    bundle, metrics = train_and_evaluate(
        df,
        training_source="synthetic",
        production_activated=False,
    )
    save_synthetic_artifact(bundle, metrics)
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
