#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict


BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from api.agent_stack import get_agent_stack_status  # noqa: E402


def _print_human(payload: Dict[str, Any]) -> None:
    print("[INFO] Agent Stack Status")
    modules = payload.get("modules", []) or []
    for row in modules:
        name = row.get("package", row.get("module", "unknown"))
        if row.get("installed"):
            print(f"[OK] {name}")
        else:
            print(f"[MISSING] {name}")

    vector_probe = payload.get("vector_probe", {}) or {}
    qdrant = vector_probe.get("qdrant", {}) or {}
    milvus = vector_probe.get("milvus", {}) or {}
    print(f"[INFO] qdrant: {'OK' if qdrant.get('ok') else 'NOT_READY'}")
    print(f"[INFO] milvus: {'OK' if milvus.get('ok') else 'NOT_READY'}")
    print(f"[HINT] {payload.get('install_command', '')}")
    if payload.get("missing_modules"):
        print("[FAIL] agent stack incomplete")
    else:
        print("[PASS] agent stack complete")


def main() -> int:
    parser = argparse.ArgumentParser(description="Check LangGraph/Langfuse/Ragas/Qdrant/Milvus stack.")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    payload = get_agent_stack_status(include_probes=True)
    missing = payload.get("missing_modules", []) or []
    code = 0 if not missing else 1

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        _print_human(payload)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
