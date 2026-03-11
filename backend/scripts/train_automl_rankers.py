from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd  # type: ignore


BACKEND_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from tools.automl_ranker import _idea_features, _news_features  # noqa: E402


NEWS_FEATURE_KEYS = [
    "evidence_count",
    "trusted_outlet_count",
    "impact_score",
    "density_score",
    "final_score",
    "cause_confidence_score",
    "impact_reliability_score",
    "priority_story",
    "why_len",
    "what_len",
    "source_link_count",
    "topic",
    "category",
    "region",
]

IDEA_FEATURE_KEYS = [
    "title_len",
    "thesis_len",
    "ticker_count",
    "ticker_like_count",
    "trigger_count",
    "risk_count",
    "checklist_count",
    "horizon_months",
    "has_sizing_hint",
    "asset_class",
    "focus",
    "news_count",
    "lens_count",
    "memory_fact_count",
    "outcome_count",
    "outcome_hit_rate",
    "outcome_avg_return",
    "outcome_sample_count",
]

TARGET_CANDIDATES = ["label", "target", "y", "is_hit", "hit", "outcome_hit", "is_positive"]
ALL_ENGINES = ["autogluon", "pycaret", "tpot"]


def _load_table(path: Path) -> pd.DataFrame:
    ext = path.suffix.lower()
    if ext == ".csv":
        return pd.read_csv(path)
    if ext in {".jsonl", ".ndjson"}:
        return pd.read_json(path, lines=True)
    if ext == ".json":
        return pd.read_json(path)
    if ext in {".parquet", ".pq"}:
        return pd.read_parquet(path)
    raise ValueError(f"Unsupported data format: {path}")


def _detect_target_col(df: pd.DataFrame, preferred: str) -> str:
    if preferred in df.columns:
        return preferred
    for c in TARGET_CANDIDATES:
        if c in df.columns:
            return c
    raise ValueError(f"Target column not found. expected one of: {[preferred] + TARGET_CANDIDATES}")


def _is_classification_target(s: pd.Series) -> bool:
    if s.dtype == bool:
        return True
    nunique = s.nunique(dropna=True)
    return nunique <= 12


def _prepare_features(df: pd.DataFrame, task: str, target_col: str) -> Tuple[pd.DataFrame, str]:
    if task == "news":
        if all(k in df.columns for k in NEWS_FEATURE_KEYS):
            out = df[NEWS_FEATURE_KEYS + [target_col]].copy()
            return out, target_col

        rows: List[Dict[str, Any]] = []
        for _, row in df.iterrows():
            card = row.to_dict()
            f = _news_features(card)
            f[target_col] = row[target_col]
            rows.append(f)
        return pd.DataFrame(rows), target_col

    if task == "idea":
        if all(k in df.columns for k in IDEA_FEATURE_KEYS):
            out = df[IDEA_FEATURE_KEYS + [target_col]].copy()
            return out, target_col

        rows = []
        for _, row in df.iterrows():
            card = row.to_dict()
            ctx = {
                "focus": row.get("focus", ""),
                "news_count": row.get("news_count", 0),
                "lens_count": row.get("lens_count", 0),
                "memory_fact_count": row.get("memory_fact_count", 0),
                "outcome_count": row.get("outcome_count", 0),
                "outcome_hit_rate": row.get("outcome_hit_rate", row.get("idea_hit_rate", 0)),
                "outcome_avg_return": row.get("outcome_avg_return", row.get("idea_avg_return", 0)),
                "outcome_sample_count": row.get("outcome_sample_count", row.get("idea_feedback_samples", 0)),
            }
            f = _idea_features(card, context=ctx)
            f[target_col] = row[target_col]
            rows.append(f)
        return pd.DataFrame(rows), target_col

    raise ValueError(f"Unknown task: {task}")


def _train_autogluon(df: pd.DataFrame, target_col: str, out_dir: Path, time_limit: int, presets: str) -> Dict[str, Any]:
    from autogluon.tabular import TabularPredictor  # type: ignore

    out_dir.mkdir(parents=True, exist_ok=True)
    y = df[target_col]
    problem_type = "binary" if _is_classification_target(y) else "regression"
    eval_metric = "roc_auc" if problem_type == "binary" else "root_mean_squared_error"

    predictor = TabularPredictor(
        label=target_col,
        problem_type=problem_type,
        eval_metric=eval_metric,
        path=str(out_dir),
    )
    predictor.fit(train_data=df, time_limit=time_limit, presets=presets)
    leaderboard = predictor.leaderboard(silent=True)
    top_model = str(leaderboard.iloc[0]["model"]) if len(leaderboard) else "unknown"
    return {
        "engine": "autogluon",
        "problem_type": problem_type,
        "eval_metric": eval_metric,
        "rows": int(len(df)),
        "features": int(len(df.columns) - 1),
        "top_model": top_model,
        "model_path": str(out_dir),
    }


def _train_pycaret(df: pd.DataFrame, target_col: str, out_dir: Path, session_id: int) -> Dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    y = df[target_col]
    problem_type = "classification" if _is_classification_target(y) else "regression"

    if problem_type == "classification":
        from pycaret.classification import compare_models, finalize_model, save_model, setup  # type: ignore

        setup(data=df, target=target_col, session_id=session_id, verbose=False, html=False, fold=3)
        best = compare_models(sort="AUC", turbo=True)
        final_model = finalize_model(best)
        save_model(final_model, str(out_dir / "model"))
    else:
        from pycaret.regression import compare_models, finalize_model, save_model, setup  # type: ignore

        setup(data=df, target=target_col, session_id=session_id, verbose=False, html=False, fold=3)
        best = compare_models(sort="R2", turbo=True)
        final_model = finalize_model(best)
        save_model(final_model, str(out_dir / "model"))

    return {
        "engine": "pycaret",
        "problem_type": problem_type,
        "rows": int(len(df)),
        "features": int(len(df.columns) - 1),
        "model_path": str(out_dir / "model"),
    }


def _train_tpot(df: pd.DataFrame, target_col: str, out_dir: Path, time_limit_mins: int) -> Dict[str, Any]:
    import joblib  # type: ignore
    from sklearn.model_selection import train_test_split  # type: ignore

    out_dir.mkdir(parents=True, exist_ok=True)
    X = df.drop(columns=[target_col]).copy()
    # TPOT 0.12.x expects numeric matrix; encode categorical columns explicitly.
    X = pd.get_dummies(X, dummy_na=True)
    feature_cols = list(X.columns)
    y = df[target_col]
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
    problem_type = "classification" if _is_classification_target(y) else "regression"

    if problem_type == "classification":
        from tpot import TPOTClassifier  # type: ignore

        model = TPOTClassifier(
            generations=3,
            population_size=20,
            max_time_mins=max(1, time_limit_mins),
            verbosity=2,
            random_state=42,
            n_jobs=1,
        )
    else:
        from tpot import TPOTRegressor  # type: ignore

        model = TPOTRegressor(
            generations=3,
            population_size=20,
            max_time_mins=max(1, time_limit_mins),
            verbosity=2,
            random_state=42,
            n_jobs=1,
        )

    model.fit(X_train, y_train)
    score = float(model.score(X_test, y_test))
    model_path = out_dir / "model.joblib"
    export_path = out_dir / "pipeline.py"
    feature_cols_path = out_dir / "feature_columns.json"
    joblib.dump(model.fitted_pipeline_, model_path)
    model.export(str(export_path))
    feature_cols_path.write_text(json.dumps(feature_cols, ensure_ascii=False), encoding="utf-8")
    return {
        "engine": "tpot",
        "problem_type": problem_type,
        "rows": int(len(df)),
        "features": int(len(df.columns) - 1),
        "validation_score": round(score, 6),
        "model_path": str(model_path),
        "pipeline_path": str(export_path),
        "feature_columns_path": str(feature_cols_path),
    }


def _train_one(
    task: str,
    data_path: Path,
    target_col_hint: str,
    engine: str,
    out_root: Path,
    time_limit: int,
    presets: str,
    session_id: int,
) -> Dict[str, Any]:
    if not data_path.exists():
        raise FileNotFoundError(f"{task} dataset not found: {data_path}")

    raw_df = _load_table(data_path)
    target_col = _detect_target_col(raw_df, target_col_hint)
    train_df, target_col = _prepare_features(raw_df, task=task, target_col=target_col)

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = out_root / f"{task}_{engine}_{ts}"
    if engine == "autogluon":
        res = _train_autogluon(train_df, target_col=target_col, out_dir=out_dir, time_limit=time_limit, presets=presets)
    elif engine == "pycaret":
        res = _train_pycaret(train_df, target_col=target_col, out_dir=out_dir, session_id=session_id)
    elif engine == "tpot":
        res = _train_tpot(train_df, target_col=target_col, out_dir=out_dir, time_limit_mins=max(1, time_limit // 60))
    else:
        raise ValueError(f"Unsupported engine: {engine}")

    res["task"] = task
    res["data_path"] = str(data_path)
    res["target_col"] = target_col
    return res


def _load_manifest_tasks(path: Path) -> Dict[str, Dict[str, Dict[str, Any]]]:
    base: Dict[str, Dict[str, Dict[str, Any]]] = {"news": {}, "idea": {}}
    if not path.exists():
        return base
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        tasks = raw.get("tasks")
        if not isinstance(tasks, dict):
            return base
        for task in ("news", "idea"):
            task_map = tasks.get(task)
            if not isinstance(task_map, dict):
                continue
            for engine in ALL_ENGINES:
                entry = task_map.get(engine)
                if isinstance(entry, dict):
                    base[task][engine] = entry
    except Exception:
        return base
    return base


def _build_ensemble_manifest(
    results: List[Dict[str, Any]],
    base_tasks: Optional[Dict[str, Dict[str, Dict[str, Any]]]] = None,
) -> Dict[str, Any]:
    by_task: Dict[str, Dict[str, Dict[str, Any]]] = base_tasks or {"news": {}, "idea": {}}
    for r in results:
        task = str(r.get("task", ""))
        engine = str(r.get("engine", ""))
        if task not in by_task or engine not in ALL_ENGINES:
            continue
        model_path = str(r.get("model_path", ""))
        if not model_path:
            continue
        by_task[task][engine] = {
            "engine": engine,
            "model_path": model_path,
            "pipeline_path": str(r.get("pipeline_path", "")),
            "rows": int(r.get("rows", 0)),
            "features": int(r.get("features", 0)),
        }

    return {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "tasks": by_task,
        "recommended_env": {
            "POLYMATH_AUTOML_ENGINE": "ensemble",
            "POLYMATH_AUTOML_IDEA_ENGINE": "ensemble",
            "POLYMATH_AUTOML_ENSEMBLE_ENGINES": "autogluon,pycaret,tpot",
            "POLYMATH_AUTOML_IDEA_ENSEMBLE_ENGINES": "autogluon,pycaret,tpot",
            # Mid/long-term default: raise TPOT weight in idea ranking.
            "POLYMATH_AUTOML_ENSEMBLE_WEIGHTS": "autogluon:0.5,pycaret:0.2,tpot:0.3",
            "POLYMATH_AUTOML_IDEA_ENSEMBLE_WEIGHTS": "autogluon:0.25,pycaret:0.2,tpot:0.55",
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Train AutoML ranker models for news and stock idea cards.",
    )
    parser.add_argument("--task", choices=["news", "idea", "both"], default="both")
    parser.add_argument("--engine", choices=["autogluon", "pycaret", "tpot", "all"], default="autogluon")
    parser.add_argument("--news-data", default=str(PROJECT_ROOT / "backend" / "data" / "datasets" / "news_rank_train.jsonl"))
    parser.add_argument("--idea-data", default=str(PROJECT_ROOT / "backend" / "data" / "datasets" / "idea_rank_train.jsonl"))
    parser.add_argument("--target-col", default="label")
    parser.add_argument("--out-root", default=str(PROJECT_ROOT / "backend" / "models" / "automl_rankers"))
    parser.add_argument("--time-limit", type=int, default=300, help="seconds")
    parser.add_argument("--presets", default="medium_quality")
    parser.add_argument("--session-id", type=int, default=42)
    parser.add_argument("--report-path", default=str(PROJECT_ROOT / "backend" / "models" / "automl_rankers" / "latest_report.json"))
    parser.add_argument(
        "--report-dir",
        default=str(PROJECT_ROOT / "backend" / "models" / "automl_rankers" / "reports"),
        help="directory to keep per-run archived reports",
    )
    parser.add_argument(
        "--manifest-path",
        default=str(PROJECT_ROOT / "backend" / "models" / "automl_rankers" / "ensemble_manifest.json"),
        help="path to write per-task per-engine model manifest",
    )
    args = parser.parse_args()

    out_root = Path(args.out_root)
    out_root.mkdir(parents=True, exist_ok=True)

    tasks = ["news", "idea"] if args.task == "both" else [args.task]
    engines = ALL_ENGINES if args.engine == "all" else [args.engine]
    results: List[Dict[str, Any]] = []
    failed: List[Dict[str, str]] = []
    for task in tasks:
        for engine in engines:
            try:
                data_path = Path(args.news_data) if task == "news" else Path(args.idea_data)
                res = _train_one(
                    task=task,
                    data_path=data_path,
                    target_col_hint=args.target_col,
                    engine=engine,
                    out_root=out_root,
                    time_limit=args.time_limit,
                    presets=args.presets,
                    session_id=args.session_id,
                )
                results.append(res)
                print(f"[OK] {task}/{engine} trained: {res.get('model_path')}")
            except Exception as e:
                failed.append({"task": task, "engine": engine, "error": str(e)})
                print(f"[FAIL] {task}/{engine}: {e}")

    report = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "engine": args.engine,
        "task": args.task,
        "results": results,
        "failed": failed,
    }
    report_dir = Path(args.report_dir)
    report_dir.mkdir(parents=True, exist_ok=True)
    archive_name = f"{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}_{args.engine}_{args.task}.json"
    archive_path = report_dir / archive_name
    archive_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    report["archived_report_path"] = str(archive_path)
    report_path = Path(args.report_path)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[REPORT] {report_path}")
    print(f"[ARCHIVE] {archive_path}")

    manifest_path = Path(args.manifest_path)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    prev_tasks = _load_manifest_tasks(manifest_path)
    manifest = _build_ensemble_manifest(results, base_tasks=prev_tasks)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[MANIFEST] {manifest_path}")

    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
