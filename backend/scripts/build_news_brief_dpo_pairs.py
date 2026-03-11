from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_GOLDEN = "backend/data/learning/news_brief/golden/news_brief_goldens.jsonl"
DEFAULT_REJECTED = "backend/data/learning/news_brief/golden/news_brief_rejected.jsonl"
DEFAULT_OUTPUT = "backend/training/datasets/news_brief_dpo_pairs.jsonl"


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


def _write_jsonl(path: Path, rows: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fp:
        for row in rows:
            fp.write(json.dumps(row, ensure_ascii=False) + "\n")


def _synthetic_rejected(chosen: str) -> str:
    text = str(chosen or "").strip()
    if not text:
        return "## 오늘 3줄 요약\n\n1) 핵심 사실 확인 중입니다.\n\n## 핵심 뉴스 4건\n\n1) [국제] 추가 근거 확인 필요"
    text = text.replace("## 핵심 뉴스 3건", "## 핵심 뉴스 4건")
    text = text.replace("## 핵심 뉴스 4건", "## 핵심 뉴스 4건")
    if "추가 근거 확인 필요" not in text:
        text += "\n\n1) [국제] 추가 근거 확인 필요\n- 핵심 사실: 핵심 사실 확인 중입니다."
    return text


def main() -> None:
    parser = argparse.ArgumentParser(description="Build DPO preference pairs for news brief style.")
    parser.add_argument("--golden", default=DEFAULT_GOLDEN, help="Golden JSONL path.")
    parser.add_argument("--rejected", default=DEFAULT_REJECTED, help="Rejected JSONL path (optional).")
    parser.add_argument("--output", default=DEFAULT_OUTPUT, help="DPO pair JSONL output path.")
    parser.add_argument("--limit", type=int, default=2000, help="Max pair count.")
    args = parser.parse_args()

    golden_rows = _read_jsonl(PROJECT_ROOT / args.golden)
    rejected_rows = _read_jsonl(PROJECT_ROOT / args.rejected)
    rejected_pool = [str(x.get("output") or "").strip() for x in rejected_rows if str(x.get("output") or "").strip()]
    out_rows: List[Dict[str, Any]] = []
    ridx = 0
    for row in golden_rows:
        if len(out_rows) >= max(1, args.limit):
            break
        if str(row.get("label") or "good").strip().lower() != "good":
            continue
        chosen = str(row.get("output") or "").strip()
        if not chosen:
            continue
        prompt = str(row.get("prompt") or "오늘의 뉴스 요약해줘").strip()
        if rejected_pool:
            rejected = rejected_pool[ridx % len(rejected_pool)]
            ridx += 1
        else:
            rejected = _synthetic_rejected(chosen)
        if not rejected:
            continue
        out_rows.append(
            {
                "prompt": prompt,
                "chosen": chosen,
                "rejected": rejected,
                "meta": {
                    "golden_id": str(row.get("id") or ""),
                    "source_path": str(row.get("source_path") or ""),
                    "rejected_source": "file" if rejected_pool else "synthetic",
                },
            }
        )

    out_path = PROJECT_ROOT / args.output
    _write_jsonl(out_path, out_rows)
    print(f"[OK] wrote {len(out_rows)} records -> {out_path}")


if __name__ == "__main__":
    main()
