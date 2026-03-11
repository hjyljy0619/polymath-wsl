from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SOURCE_GLOB = "tmp/chat_verify_snapshots/chat_verify_*.txt"
DEFAULT_OUTPUT = "backend/data/learning/news_brief/golden/news_brief_goldens.jsonl"


def _load_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore").strip()
    except Exception:
        return ""


def _is_valid_summary(text: str) -> bool:
    if not text:
        return False
    must_have = ["## 오늘 3줄 요약", "## 핵심 뉴스", "## 오늘 액션 3개"]
    return all(token in text for token in must_have)


def _to_record(path: Path, text: str, prompt: str, label: str) -> Dict[str, str]:
    digest = hashlib.sha1(text.encode("utf-8", errors="ignore")).hexdigest()
    return {
        "id": digest,
        "prompt": prompt,
        "output": text,
        "label": label,
        "source_path": str(path),
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
    }


def _write_jsonl(path: Path, rows: List[Dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fp:
        for row in rows:
            fp.write(json.dumps(row, ensure_ascii=False) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build golden dataset for news brief style training.")
    parser.add_argument("--source-glob", default=DEFAULT_SOURCE_GLOB, help="Glob pattern for source txt files.")
    parser.add_argument("--output", default=DEFAULT_OUTPUT, help="Output JSONL path.")
    parser.add_argument("--prompt", default="오늘의 뉴스 요약해줘", help="Prompt label stored in each sample.")
    parser.add_argument("--label", default="good", choices=["good", "bad"], help="Sample label.")
    parser.add_argument("--limit", type=int, default=500, help="Max records to export.")
    args = parser.parse_args()

    source_pattern = str(args.source_glob)
    source_paths = sorted(PROJECT_ROOT.glob(source_pattern), key=lambda p: p.stat().st_mtime if p.exists() else 0.0, reverse=True)
    seen = set()
    rows: List[Dict[str, str]] = []
    for path in source_paths:
        if len(rows) >= max(1, args.limit):
            break
        text = _load_text(path)
        if not _is_valid_summary(text):
            continue
        rec = _to_record(path, text, args.prompt, args.label)
        if rec["id"] in seen:
            continue
        seen.add(rec["id"])
        rows.append(rec)

    out_path = PROJECT_ROOT / args.output
    _write_jsonl(out_path, rows)
    print(f"[OK] wrote {len(rows)} records -> {out_path}")


if __name__ == "__main__":
    main()
