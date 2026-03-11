from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd  # type: ignore
from pycaret.classification import load_model, predict_model  # type: ignore


def run(model_path: str, features_json: Path, output_json: Path) -> None:
    features = json.loads(features_json.read_text(encoding="utf-8"))
    if not isinstance(features, list):
        raise ValueError("features_json must contain a JSON list")

    model = load_model(model_path)
    df = pd.DataFrame(features)
    out = predict_model(model, data=df, raw_score=True)

    score_cols = [c for c in out.columns if str(c).lower().startswith("score")]
    if score_cols:
        scores = [float(v) for v in out[score_cols[-1]].tolist()]
    elif "prediction_score" in out.columns:
        scores = [float(v) for v in out["prediction_score"].tolist()]
    elif hasattr(model, "predict_proba"):
        proba = model.predict_proba(df)
        if hasattr(proba, "shape") and getattr(proba, "shape")[1] >= 2:
            scores = [float(v) for v in proba[:, -1].tolist()]
        else:
            scores = []
    else:
        scores = []

    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(json.dumps({"scores": scores}, ensure_ascii=False), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="PyCaret score bridge for separated runtime.")
    parser.add_argument("--model-path", required=True)
    parser.add_argument("--features-json", required=True)
    parser.add_argument("--output-json", required=True)
    args = parser.parse_args()
    run(
        model_path=args.model_path,
        features_json=Path(args.features_json),
        output_json=Path(args.output_json),
    )


if __name__ == "__main__":
    main()
