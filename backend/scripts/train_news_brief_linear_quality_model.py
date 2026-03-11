from __future__ import annotations

import argparse
import json
import math
import random
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_GOLDEN = "backend/data/learning/news_brief/golden/news_brief_goldens.jsonl"
DEFAULT_OUTPUT = "backend/data/learning/news_brief/model/why_quality_linear.json"


def _read_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    if not path.exists():
        return rows
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except Exception:
            continue
        if isinstance(obj, dict):
            rows.append(obj)
    return rows


def _extract_pairs(summary_text: str) -> List[Tuple[str, str]]:
    lines = str(summary_text or "").splitlines()
    pairs: List[Tuple[str, str]] = []
    cur_head = ""
    for raw in lines:
        line = str(raw or "").strip()
        m_head = re.match(r"^\d+[).]\s+\[[^\]]+\]\s+(.+)$", line)
        if m_head:
            cur_head = str(m_head.group(1) or "").strip()
            continue
        if not cur_head:
            continue
        m_why = re.match(r"^- 왜 중요(?:한지)?:\s*(.+)$", line)
        if m_why:
            why = str(m_why.group(1) or "").strip()
            if why:
                pairs.append((cur_head, why))
            cur_head = ""
    return pairs


def _tokenize(text: str) -> List[str]:
    toks = re.findall(r"[0-9A-Za-z가-힣/]{2,}", str(text or "").lower())
    out: List[str] = []
    seen = set()
    for tok in toks:
        if tok in seen:
            continue
        seen.add(tok)
        out.append(tok)
    return out[:64]


def _feat_keys(headline: str, why: str) -> List[str]:
    h_toks = _tokenize(headline)
    w_toks = _tokenize(why)
    h_set = set(h_toks)
    out: List[str] = []
    for tok in w_toks:
        out.append(f"w:{tok}")
        if tok in h_set:
            out.append(f"ov:{tok}")
    if any(k in why for k in ["금리", "환율", "달러", "국채", "연준", "금리차"]):
        out.append("macro:1")
    if re.fullmatch(r"[\d\.,%\s원달러엔¥$~\-·:]+", why.strip()):
        out.append("numeric_stub:1")
    return out


def _build_dataset(rows: List[Dict[str, Any]], seed: int = 7) -> Tuple[List[Tuple[str, str]], List[int]]:
    rng = random.Random(seed)
    positives: List[Tuple[str, str]] = []
    for row in rows:
        label = str(row.get("label") or "good").strip().lower()
        if label and label != "good":
            continue
        text = str(row.get("output") or "").strip()
        positives.extend(_extract_pairs(text))
    positives = [(h, w) for h, w in positives if h and w]
    if not positives:
        return [], []

    negative_bank = [
        "미국 금리와 달러가 같이 오를 때 원화가 약해지는 건 금리차 때문입니다.",
        "제목보다 후속 확인이 중요합니다.",
        "881원, 9원.",
        "추가 근거 확인 필요.",
        "핵심 사실 확인 중입니다.",
    ]

    negatives: List[Tuple[str, str]] = []
    why_pool = [w for _, w in positives]
    for head, _ in positives:
        sampled = rng.sample(why_pool, k=min(3, len(why_pool)))
        for why in sampled:
            negatives.append((head, why))
        negatives.append((head, rng.choice(negative_bank)))

    x: List[Tuple[str, str]] = []
    y: List[int] = []
    for pair in positives:
        x.append(pair)
        y.append(1)
    for pair in negatives:
        x.append(pair)
        y.append(0)
    return x, y


def _train_linear_classifier(
    x: List[Tuple[str, str]],
    y: List[int],
    *,
    epochs: int = 220,
    lr: float = 0.12,
) -> Dict[str, Any]:
    vocab: Dict[str, int] = {}
    feat_rows: List[List[int]] = []
    for head, why in x:
        feats = []
        for key in _feat_keys(head, why):
            if key not in vocab:
                vocab[key] = len(vocab)
            feats.append(vocab[key])
        feat_rows.append(sorted(set(feats)))

    w = np.zeros(len(vocab), dtype=np.float64)
    b = 0.0
    y_arr = np.array(y, dtype=np.float64)
    n = len(x)
    order = np.arange(n)
    rng = np.random.default_rng(7)

    for _ in range(max(1, epochs)):
        rng.shuffle(order)
        for idx in order:
            feat_idx = feat_rows[idx]
            z = b + float(w[feat_idx].sum()) if feat_idx else b
            p = 1.0 / (1.0 + math.exp(-max(-25.0, min(25.0, z))))
            err = p - y_arr[idx]
            if feat_idx:
                w[feat_idx] -= lr * err
            b -= lr * err

    inv_vocab = {i: k for k, i in vocab.items()}
    weights = {inv_vocab[i]: float(v) for i, v in enumerate(w) if abs(float(v)) >= 0.02}
    return {
        "version": "why_quality_linear_v1",
        "bias": float(b),
        "weights": weights,
        "train_size": int(n),
        "positive_size": int(sum(y)),
        "negative_size": int(n - sum(y)),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Train a lightweight why-alignment linear model.")
    parser.add_argument("--golden", default=DEFAULT_GOLDEN, help="Golden JSONL path.")
    parser.add_argument("--output", default=DEFAULT_OUTPUT, help="Output model JSON path.")
    parser.add_argument("--epochs", type=int, default=220, help="Training epochs.")
    parser.add_argument("--lr", type=float, default=0.12, help="Learning rate.")
    args = parser.parse_args()

    rows = _read_jsonl(PROJECT_ROOT / args.golden)
    x, y = _build_dataset(rows)
    if not x:
        raise RuntimeError("No training pairs found in golden dataset.")
    model = _train_linear_classifier(x, y, epochs=args.epochs, lr=args.lr)
    out_path = PROJECT_ROOT / args.output
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(model, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] trained linear model -> {out_path}")
    print(
        f"[STATS] train={model['train_size']} pos={model['positive_size']} "
        f"neg={model['negative_size']} weights={len(model['weights'])}"
    )


if __name__ == "__main__":
    main()
