"""Run the 660-case independent Indian financial NLP benchmark and print precision/recall/F1."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.individual.ai_lab.nlp_engine import evaluate_nlp_pipeline


def main() -> int:
    result = evaluate_nlp_pipeline(extended=True)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
