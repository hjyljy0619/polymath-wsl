from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_GOLDEN = "backend/data/learning/news_brief/golden/news_brief_goldens.jsonl"
DEFAULT_OUTPUT = "backend/training/datasets/news_brief_sft_train.jsonl"

SFT_INSTRUCTION = (
    "초보자 뉴스 브리핑 계약을 반드시 지켜 한국어로 요약하라. "
    "출력 형식은 `오늘 3줄 요약 -> 핵심 뉴스 3~4건 -> 오늘 액션 3개` 순서로 고정하고, "
    "각 뉴스는 `핵심 사실/왜 중요/오늘 볼 지표/한줄 결론`을 포함하라. "
    "근거가 약하면 관찰로 표시하고, 금지 문구(추가 근거 확인 필요/핵심 사실 확인 중입니다)는 출력하지 말라."
)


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


def main() -> None:
    parser = argparse.ArgumentParser(description="Build SFT dataset for news brief style.")
    parser.add_argument("--golden", default=DEFAULT_GOLDEN, help="Golden JSONL path.")
    parser.add_argument("--output", default=DEFAULT_OUTPUT, help="SFT JSONL output path.")
    args = parser.parse_args()

    golden_path = PROJECT_ROOT / args.golden
    out_path = PROJECT_ROOT / args.output
    rows = _read_jsonl(golden_path)
    sft_rows: List[Dict[str, Any]] = []
    for row in rows:
        label = str(row.get("label") or "").strip().lower()
        if label and label != "good":
            continue
        output = str(row.get("output") or "").strip()
        if not output:
            continue
        prompt = str(row.get("prompt") or "오늘의 뉴스 요약해줘").strip()
        sft_rows.append(
            {
                "instruction": SFT_INSTRUCTION,
                "input": prompt,
                "output": output,
                "meta": {
                    "golden_id": str(row.get("id") or ""),
                    "source_path": str(row.get("source_path") or ""),
                },
            }
        )

    _write_jsonl(out_path, sft_rows)
    print(f"[OK] wrote {len(sft_rows)} records -> {out_path}")


if __name__ == "__main__":
    main()
