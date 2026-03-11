from __future__ import annotations

import os
import re
import json
import subprocess
import tempfile
import warnings
from pathlib import Path
from typing import Any, Dict, List, Optional

SUPPORTED_ENGINES = ("autogluon", "pycaret", "tpot")
ENSEMBLE_ALIASES = {"ensemble", "all", "multi", "blend"}


def _configure_loky_env() -> None:
    # On Windows, joblib/loky may try to probe physical cores via a subprocess
    # and emit a noisy CreateProcess traceback if system tools are unavailable.
    if os.name != "nt" or os.getenv("LOKY_MAX_CPU_COUNT"):
        return
    cpu_count = max(1, int(os.cpu_count() or 1))
    os.environ["LOKY_MAX_CPU_COUNT"] = str(cpu_count)


_configure_loky_env()
warnings.filterwarnings(
    "ignore",
    message=r"Could not find the number of physical cores.*",
    category=UserWarning,
)


def _safe_float(x: Any, default: float = 0.0) -> float:
    try:
        return float(x)
    except Exception:
        return default


def _safe_int(x: Any, default: int = 0) -> int:
    try:
        return int(x)
    except Exception:
        return default


def _normalize_rate(x: Any) -> float:
    r = _safe_float(x, 0.0)
    if r > 1.0:
        r = r / 100.0
    return max(0.0, min(1.0, r))


def _normalize_return(x: Any) -> float:
    r = _safe_float(x, 0.0)
    # Common cases: 5 means 5%, 0.05 means 5%
    if abs(r) > 2.0 and abs(r) <= 200.0:
        r = r / 100.0
    return max(-1.0, min(1.0, r))


def _patch_numpy_compat() -> None:
    # Legacy TPOT/pickles may still reference deprecated numpy aliases.
    try:
        import warnings
        import numpy as np  # type: ignore

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=FutureWarning)
            has_float = hasattr(np, "float")
            has_int = hasattr(np, "int")
            has_bool = hasattr(np, "bool")

        if not has_float:
            np.float = float  # type: ignore[attr-defined]
        if not has_int:
            np.int = int  # type: ignore[attr-defined]
        if not has_bool:
            np.bool = bool  # type: ignore[attr-defined]
    except Exception:
        pass


def _news_features(card: Dict[str, Any]) -> Dict[str, Any]:
    topic = str(card.get("topic", "일반"))
    category = str(card.get("category", "국제"))
    region = str(card.get("region", "GLOBAL"))
    why_len = len(str(card.get("why_important", "")).strip())
    wh_len = len(str(card.get("what_happened", "")).strip())
    source_links = card.get("source_links") or []
    return {
        "evidence_count": int(card.get("evidence_count", 0) or 0),
        "trusted_outlet_count": int(card.get("trusted_outlet_count", 0) or 0),
        "impact_score": _safe_float(card.get("impact_score", 0)),
        "density_score": _safe_float(card.get("density_score", 0)),
        "final_score": _safe_float(card.get("final_score", 0)),
        "cause_confidence_score": _safe_float(card.get("cause_confidence_score", 0)),
        "impact_reliability_score": _safe_float(card.get("impact_reliability_score", 0)),
        "priority_story": 1 if bool(card.get("priority_story")) else 0,
        "why_len": why_len,
        "what_len": wh_len,
        "source_link_count": len(source_links),
        "topic": topic,
        "category": category,
        "region": region,
    }


def _news_heuristic_score(card: Dict[str, Any]) -> float:
    f = _news_features(card)
    base = (
        f["final_score"] * 0.32
        + f["impact_score"] * 0.20
        + f["density_score"] * 0.20
        + f["cause_confidence_score"] * 0.12
        + f["impact_reliability_score"] * 0.12
        + min(10.0, f["evidence_count"] * 2.5)
        + min(8.0, f["trusted_outlet_count"] * 2.0)
        + (5.0 if f["priority_story"] else 0.0)
    )
    if f["category"] in {"경제", "정치"}:
        base += 2.5
    if f["topic"] in {"금리/채권", "환율", "정책/지정학", "증시", "기술/반도체"}:
        base += 2.5
    return min(100.0, base)


def _parse_horizon_months(horizon: str) -> int:
    nums = [int(x) for x in re.findall(r"\d+", str(horizon or ""))]
    if not nums:
        return 6
    if len(nums) == 1:
        return nums[0]
    return nums[-1]


def _asset_class_score(asset_class: str) -> float:
    a = (asset_class or "").lower()
    if any(k in a for k in ["equity", "stock", "주식"]):
        return 12.0
    if any(k in a for k in ["etf"]):
        return 11.0
    if any(k in a for k in ["bond", "채권"]):
        return 8.0
    if any(k in a for k in ["commodity", "원자재"]):
        return 7.0
    if any(k in a for k in ["crypto", "가상"]):
        return 5.0
    return 6.0


def _idea_features(card: Dict[str, Any], context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    context = context or {}
    title = str(card.get("title", "")).strip()
    thesis = str(card.get("thesis", "")).strip()
    asset_class = str(card.get("asset_class", "unknown")).strip()
    tickers = card.get("tickers") or []
    triggers = card.get("triggers") or []
    risks = card.get("risks") or []
    checklist = card.get("checklist") or []
    sizing_hint = str(card.get("sizing_hint", "")).strip()
    horizon = str(card.get("horizon", "")).strip()

    tickers_norm = [str(t).strip().upper() for t in tickers if str(t).strip()]
    ticker_like = [t for t in tickers_norm if re.match(r"^[A-Z0-9.\-]{1,12}$", t)]

    return {
        "title_len": len(title),
        "thesis_len": len(thesis),
        "ticker_count": len(tickers_norm),
        "ticker_like_count": len(ticker_like),
        "trigger_count": len([x for x in triggers if str(x).strip()]),
        "risk_count": len([x for x in risks if str(x).strip()]),
        "checklist_count": len([x for x in checklist if str(x).strip()]),
        "horizon_months": _parse_horizon_months(horizon),
        "has_sizing_hint": 1 if len(sizing_hint) >= 8 else 0,
        "asset_class": asset_class,
        "focus": str(context.get("focus", "")).strip(),
        "news_count": _safe_int(context.get("news_count", 0)),
        "lens_count": _safe_int(context.get("lens_count", 0)),
        "memory_fact_count": _safe_int(context.get("memory_fact_count", 0)),
        "outcome_count": _safe_int(context.get("outcome_count", 0)),
        "outcome_hit_rate": _normalize_rate(context.get("outcome_hit_rate", context.get("idea_hit_rate", 0))),
        "outcome_avg_return": _normalize_return(context.get("outcome_avg_return", context.get("idea_avg_return", 0))),
        "outcome_sample_count": _safe_int(
            context.get("outcome_sample_count", context.get("idea_feedback_samples", context.get("outcome_count", 0)))
        ),
    }


def _idea_heuristic_score(card: Dict[str, Any], context: Optional[Dict[str, Any]] = None) -> float:
    f = _idea_features(card, context=context)
    score = 25.0
    score += min(18.0, f["trigger_count"] * 4.5)
    score += min(10.0, f["checklist_count"] * 2.5)
    score += min(10.0, f["ticker_like_count"] * 3.0)
    score += min(10.0, f["thesis_len"] / 40.0)
    score += _asset_class_score(str(f["asset_class"]))
    score += min(7.0, f["lens_count"] * 0.8)
    score += min(5.0, f["memory_fact_count"] * 0.7)
    score += min(4.0, f["outcome_count"] * 0.6)
    score += min(4.0, f["outcome_sample_count"] * 0.4)

    # Backtest/live feedback: reward persistent hit-rate and penalize weak post outcomes.
    if f["outcome_sample_count"] >= 3:
        score += max(-12.0, min(12.0, (f["outcome_hit_rate"] - 0.5) * 40.0))
        score += max(-8.0, min(8.0, f["outcome_avg_return"] * 120.0))
    elif f["outcome_sample_count"] > 0:
        score += max(-4.0, min(4.0, (f["outcome_hit_rate"] - 0.5) * 16.0))

    score -= min(10.0, max(0, f["risk_count"] - f["trigger_count"]) * 2.0)
    if 1 <= f["horizon_months"] <= 24:
        score += 4.0
    if f["has_sizing_hint"]:
        score += 4.0
    return max(0.0, min(100.0, score))


def _try_autogluon_scores(features: List[Dict[str, Any]], model_path: str) -> Optional[List[float]]:
    from autogluon.tabular import TabularPredictor  # type: ignore
    import pandas as pd  # type: ignore

    predictor = TabularPredictor.load(model_path)
    df = pd.DataFrame(features)
    proba = predictor.predict_proba(df)
    if hasattr(proba, "shape") and getattr(proba, "shape")[1] >= 2:
        col = proba.columns[-1]
        return [float(v) * 100.0 for v in proba[col].tolist()]
    pred = predictor.predict(df)
    return [float(v) * 100.0 for v in pred.tolist()]


def _try_pycaret_scores(features: List[Dict[str, Any]], model_path: str) -> Optional[List[float]]:
    pycaret_python = os.getenv("POLYMATH_PYCARET_PYTHON", "").strip()
    bridge = Path(__file__).resolve().parents[1] / "scripts" / "pycaret_score_bridge.py"

    # Preferred path: dedicated pycaret runtime (separate venv) via bridge process.
    if pycaret_python and bridge.exists():
        with tempfile.TemporaryDirectory(prefix="polymath_pycaret_") as tmpd:
            in_path = Path(tmpd) / "features.json"
            out_path = Path(tmpd) / "scores.json"
            in_path.write_text(json.dumps(features, ensure_ascii=False), encoding="utf-8")
            cmd = [
                pycaret_python,
                str(bridge),
                "--model-path",
                model_path,
                "--features-json",
                str(in_path),
                "--output-json",
                str(out_path),
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True)
            if proc.returncode == 0 and out_path.exists():
                try:
                    data = json.loads(out_path.read_text(encoding="utf-8"))
                    raw_scores = data.get("scores")
                    if isinstance(raw_scores, list) and len(raw_scores) == len(features):
                        scores = [float(x) * 100.0 for x in raw_scores]
                        return scores
                except Exception:
                    pass
            # If dedicated runtime is configured but bridge fails, don't force in-process import.
            return None

    # Fallback path: in-process pycaret import from current runtime.
    from pycaret.classification import load_model, predict_model  # type: ignore
    import pandas as pd  # type: ignore

    model = load_model(model_path)
    df = pd.DataFrame(features)
    out = predict_model(model, data=df, raw_score=True)
    score_cols = [c for c in out.columns if str(c).lower().startswith("score")]
    if score_cols:
        return [float(v) * 100.0 for v in out[score_cols[-1]].tolist()]
    if "prediction_score" in out.columns:
        return [float(v) * 100.0 for v in out["prediction_score"].tolist()]
    if hasattr(model, "predict_proba"):
        try:
            proba = model.predict_proba(df)
            if hasattr(proba, "shape") and getattr(proba, "shape")[1] >= 2:
                return [float(v) * 100.0 for v in proba[:, -1].tolist()]
        except Exception:
            pass
    return None


def _try_tpot_scores(features: List[Dict[str, Any]], model_path: str) -> Optional[List[float]]:
    import joblib  # type: ignore
    import pandas as pd  # type: ignore

    _patch_numpy_compat()
    pipe = joblib.load(model_path)
    df = pd.DataFrame(features)

    # TPOT model is trained on numeric-only matrix; align with saved one-hot columns when available.
    cols_path = Path(model_path).with_name("feature_columns.json")
    if cols_path.exists():
        try:
            train_cols = json.loads(cols_path.read_text(encoding="utf-8"))
            if isinstance(train_cols, list) and train_cols:
                df = pd.get_dummies(df, dummy_na=True)
                df = df.reindex(columns=train_cols, fill_value=0)
        except Exception:
            pass

    if hasattr(pipe, "predict_proba"):
        p = pipe.predict_proba(df)
        if hasattr(p, "__len__") and len(p) and len(p[0]) >= 2:
            return [float(row[-1]) * 100.0 for row in p]
    pred = pipe.predict(df)
    return [float(v) * 100.0 for v in pred]


def _resolve_engine_list(raw: str, default: Optional[List[str]] = None) -> List[str]:
    default = default or ["autogluon", "pycaret", "tpot"]
    engines = []
    for tok in str(raw or "").split(","):
        e = tok.strip().lower()
        if not e:
            continue
        if e in SUPPORTED_ENGINES and e not in engines:
            engines.append(e)
    return engines or default


def _parse_weight_map(raw: str, default: Dict[str, float]) -> Dict[str, float]:
    weights = dict(default)
    spec = str(raw or "").strip()
    if not spec:
        return weights

    for part in spec.split(","):
        piece = part.strip()
        if ":" not in piece:
            continue
        k, v = piece.split(":", 1)
        key = k.strip().lower()
        if key not in SUPPORTED_ENGINES:
            continue
        val = _safe_float(v, -1.0)
        if val >= 0:
            weights[key] = val
    return weights


def _normalize_weights(weights: Dict[str, float], engines: List[str]) -> Dict[str, float]:
    active = {e: max(0.0, _safe_float(weights.get(e, 0.0), 0.0)) for e in engines}
    s = sum(active.values())
    if s <= 0:
        if not engines:
            return {}
        u = 1.0 / float(len(engines))
        return {e: u for e in engines}
    return {e: v / s for e, v in active.items()}


def _resolve_model_path(task_prefix: str, engine: str, base_model_path: str) -> str:
    """
    Resolve per-engine model path for ranking.
    Priority:
    1) {task_prefix}_{ENGINE}_MODEL_PATH
    2) base_model_path (legacy single-engine path)
    """
    env_key = f"{task_prefix}_{engine.upper()}_MODEL_PATH"
    by_engine = os.getenv(env_key, "").strip()
    if by_engine:
        return by_engine
    return str(base_model_path or "").strip()


def _run_ensemble_scores(
    *,
    features: List[Dict[str, Any]],
    task_prefix: str,
    base_model_path: str,
    engines_raw: str,
    weights_raw: str,
    default_weights: Dict[str, float],
) -> Optional[Dict[str, Any]]:
    engines = _resolve_engine_list(engines_raw)
    weights = _normalize_weights(_parse_weight_map(weights_raw, default_weights), engines)
    if not engines:
        return None

    engine_scores: Dict[str, List[float]] = {}
    for engine in engines:
        mp = _resolve_model_path(task_prefix, engine, base_model_path)
        if not mp:
            continue
        try:
            scores = _run_engine_scores(features, engine=engine, model_path=mp)
            if scores and len(scores) == len(features):
                engine_scores[engine] = [float(x) for x in scores]
        except Exception:
            continue

    if not engine_scores:
        return None

    active_engines = [e for e in engines if e in engine_scores]
    active_weights = _normalize_weights(weights, active_engines)
    final_scores = []
    for i in range(len(features)):
        score = 0.0
        for eng in active_engines:
            score += active_weights.get(eng, 0.0) * engine_scores[eng][i]
        final_scores.append(score)

    return {
        "scores": final_scores,
        "engine_used": "ensemble(" + "+".join(active_engines) + ")",
        "engines": active_engines,
        "weights": active_weights,
    }


def _run_engine_scores(features: List[Dict[str, Any]], engine: str, model_path: str) -> Optional[List[float]]:
    if not model_path:
        return None
    if engine == "autogluon":
        return _try_autogluon_scores(features, model_path)
    if engine == "pycaret":
        return _try_pycaret_scores(features, model_path)
    if engine == "tpot":
        return _try_tpot_scores(features, model_path)
    return None


def rank_news_cards(cards: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if not cards:
        return cards

    engine = os.getenv("POLYMATH_AUTOML_ENGINE", "heuristic").strip().lower()
    model_path = os.getenv("POLYMATH_AUTOML_MODEL_PATH", "").strip()
    features = [_news_features(c) for c in cards]
    scores: Optional[List[float]] = None
    engine_used = "heuristic"
    ensemble_meta: Dict[str, Any] = {}

    if engine in ENSEMBLE_ALIASES:
        ens = _run_ensemble_scores(
            features=features,
            task_prefix="POLYMATH_AUTOML",
            base_model_path=model_path,
            engines_raw=os.getenv("POLYMATH_AUTOML_ENSEMBLE_ENGINES", "autogluon,pycaret,tpot"),
            weights_raw=os.getenv("POLYMATH_AUTOML_ENSEMBLE_WEIGHTS", ""),
            default_weights={"autogluon": 0.5, "pycaret": 0.2, "tpot": 0.3},
        )
        if ens:
            scores = ens["scores"]
            engine_used = str(ens.get("engine_used", "ensemble"))
            ensemble_meta = {"engines": ens.get("engines", []), "weights": ens.get("weights", {})}

    if scores is None and model_path:
        try:
            scores = _run_engine_scores(features, engine=engine, model_path=model_path)
            if scores:
                engine_used = engine
        except Exception:
            scores = None
            engine_used = "heuristic"

    if not scores or len(scores) != len(cards):
        scores = [_news_heuristic_score(c) for c in cards]
        engine_used = "heuristic"

    enriched: List[Dict[str, Any]] = []
    for card, score in zip(cards, scores):
        c = dict(card)
        c["automl_score"] = round(float(score), 2)
        c["rank_engine"] = engine_used
        if ensemble_meta:
            c["rank_ensemble"] = ensemble_meta
        enriched.append(c)

    enriched.sort(
        key=lambda c: (
            _safe_float(c.get("automl_score", 0.0)),
            _safe_float(c.get("final_score", 0.0)),
            _safe_float(c.get("impact_score", 0.0)),
            _safe_float(c.get("density_score", 0.0)),
        ),
        reverse=True,
    )
    return enriched


def rank_stock_idea_cards(cards: List[Dict[str, Any]], context: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    if not cards:
        return cards

    engine = os.getenv("POLYMATH_AUTOML_IDEA_ENGINE", os.getenv("POLYMATH_AUTOML_ENGINE", "heuristic")).strip().lower()
    model_path = os.getenv("POLYMATH_AUTOML_IDEA_MODEL_PATH", os.getenv("POLYMATH_AUTOML_MODEL_PATH", "")).strip()
    features = [_idea_features(c, context=context) for c in cards]
    scores: Optional[List[float]] = None
    engine_used = "heuristic"
    ensemble_meta: Dict[str, Any] = {}

    if engine in ENSEMBLE_ALIASES:
        # Mid/Long-term default: TPOT has higher default weight.
        default_weights = {"autogluon": 0.25, "pycaret": 0.2, "tpot": 0.55}
        ens = _run_ensemble_scores(
            features=features,
            task_prefix="POLYMATH_AUTOML_IDEA",
            base_model_path=model_path,
            engines_raw=os.getenv("POLYMATH_AUTOML_IDEA_ENSEMBLE_ENGINES", "autogluon,pycaret,tpot"),
            weights_raw=os.getenv("POLYMATH_AUTOML_IDEA_ENSEMBLE_WEIGHTS", ""),
            default_weights=default_weights,
        )
        if ens:
            scores = ens["scores"]
            engine_used = str(ens.get("engine_used", "ensemble"))
            ensemble_meta = {"engines": ens.get("engines", []), "weights": ens.get("weights", {})}

    if scores is None and model_path:
        try:
            scores = _run_engine_scores(features, engine=engine, model_path=model_path)
            if scores:
                engine_used = engine
        except Exception:
            scores = None
            engine_used = "heuristic"

    if not scores or len(scores) != len(cards):
        scores = [_idea_heuristic_score(c, context=context) for c in cards]
        engine_used = "heuristic"

    enriched: List[Dict[str, Any]] = []
    for card, score in zip(cards, scores):
        c = dict(card)
        c["automl_score"] = round(float(score), 2)
        c["rank_engine"] = engine_used
        if ensemble_meta:
            c["rank_ensemble"] = ensemble_meta
        enriched.append(c)

    enriched.sort(
        key=lambda c: (
            _safe_float(c.get("automl_score", 0.0)),
            len(str(c.get("thesis", "")).strip()),
            len(c.get("triggers", []) or []),
            -len(c.get("risks", []) or []),
        ),
        reverse=True,
    )
    return enriched
