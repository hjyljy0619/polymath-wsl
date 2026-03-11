# -*- coding: utf-8 -*-
"""
V34Ingest v16
- v34 결과(xlsx)를 자동 흡수해 vault.save_v34_snapshot으로 저장
- 파일 업로드 없이도 동작하도록, data/ 또는 환경변수에서 최신 xlsx를 찾음
- 시트/헤더를 탐지해 '후보(candidates)' 구조화: 티커/점수/비중/코멘트 등 추출
"""
from __future__ import annotations

import os
import glob
import datetime
from pathlib import Path
from typing import Any, Dict, Optional, List, Tuple

from ..vault_db import vault


def _find_latest_xlsx() -> Optional[str]:
    # Priority 1: explicit env path
    p = os.getenv("V34_EXPORT_PATH")
    if p and Path(p).exists():
        pth = Path(p)
        if pth.is_file():
            return str(pth)
        files = sorted(glob.glob(str(pth / "*.xlsx")), key=os.path.getmtime, reverse=True)
        return files[0] if files else None

    # Priority 2: project data folders
    candidates: List[str] = []
    for base in ["data", "runs", "reports", "."]:
        candidates.extend(glob.glob(str(Path(base) / "*.xlsx")))
        candidates.extend(glob.glob(str(Path(base) / "**" / "*.xlsx"), recursive=True))

    def _is_v34(name: str) -> bool:
        bn = os.path.basename(name)
        return ("superscreener" in bn.lower()) or ("v34" in bn.lower())

    candidates = [c for c in candidates if _is_v34(c)]
    candidates = sorted(set(candidates), key=os.path.getmtime, reverse=True)
    return candidates[0] if candidates else None


def _norm(x: Any) -> str:
    if x is None:
        return ""
    return str(x).strip().lower()


def _find_header_row(ws) -> Optional[Tuple[int, List[str]]]:
    # Scan first 60 rows for a header containing ticker/symbol/종목
    for i, row in enumerate(ws.iter_rows(min_row=1, max_row=60, values_only=True), start=1):
        vals = [_norm(c) for c in row]
        if not any(vals):
            continue
        if ("ticker" in vals) or ("symbol" in vals) or ("종목" in vals) or ("티커" in vals):
            hdr = [str(c).strip() if c is not None else "" for c in row]
            return i, hdr
    return None


def _parse_sheet(ws) -> Optional[Dict[str, Any]]:
    found = _find_header_row(ws)
    if not found:
        return None
    header_row_idx, header = found
    # Determine effective width
    width = 0
    for j, h in enumerate(header, start=1):
        if str(h).strip() != "":
            width = j
    width = max(width, 1)
    header = header[:width]

    rows: List[List[Any]] = []
    for r in ws.iter_rows(min_row=header_row_idx + 1, max_row=min(ws.max_row, header_row_idx + 600), values_only=True):
        r = list(r[:width])
        if all(_norm(c) == "" for c in r):
            continue
        rows.append(r)
        if len(rows) >= 600:
            break
    return {"header_row": header_row_idx, "header": header, "rows": rows}


def _extract_candidates(parsed: Dict[str, Any], sheet_name: str) -> List[Dict[str, Any]]:
    header = [_norm(h) for h in parsed.get("header", [])]
    rows = parsed.get("rows", []) or []

    def idx_of(keys: List[str]) -> Optional[int]:
        for k in keys:
            if k in header:
                return header.index(k)
        return None

    i_ticker = idx_of(["ticker", "symbol", "종목", "티커"])
    if i_ticker is None:
        return []

    i_score = idx_of(["score", "점수"])
    i_weight = idx_of(["weight", "비중", "alloc", "allocation"])
    i_reason = idx_of(["reason", "투자논리", "comment", "코멘트", "investment_point", "investment point"])

    out: List[Dict[str, Any]] = []
    for r in rows:
        t = r[i_ticker] if i_ticker < len(r) else None
        if _norm(t) == "":
            continue
        item: Dict[str, Any] = {"ticker": str(t).strip(), "sheet": sheet_name}
        if i_score is not None and i_score < len(r):
            item["score"] = r[i_score]
        if i_weight is not None and i_weight < len(r):
            item["weight"] = r[i_weight]
        if i_reason is not None and i_reason < len(r):
            item["note"] = r[i_reason]
        out.append(item)
        if len(out) >= 200:
            break
    return out


def ingest_latest(run_id: str) -> Dict[str, Any]:
    path = _find_latest_xlsx()
    if not path:
        return {"ok": False, "error": "no xlsx found", "run_id": run_id}

    try:
        from openpyxl import load_workbook
    except Exception as e:
        return {"ok": False, "error": f"openpyxl not available: {e}", "path": path, "run_id": run_id}

    try:
        wb = load_workbook(path, data_only=True)
        sheets: Dict[str, Any] = {}
        candidates: List[Dict[str, Any]] = []

        for name in wb.sheetnames:
            ws = wb[name]
            parsed = _parse_sheet(ws)
            if not parsed:
                continue
            sheets[name] = {"header": parsed["header"], "rows_preview": parsed["rows"][:50]}
            candidates.extend(_extract_candidates(parsed, sheet_name=name))

        snapshot = {
            "generated_ts": datetime.datetime.now().isoformat(),
            "source_file": os.path.basename(path),
            "source_path": path,
            "ingested_at": datetime.datetime.now().isoformat(),
            "sheets": sheets,
            "candidates": candidates[:200],
            "candidates_count": len(candidates),
            "note": "parsed headers + structured candidates for downstream prompts"
        }
        vault.save_v34_snapshot(run_id=run_id, snapshot=snapshot)
        return {"ok": True, "path": path, "run_id": run_id, "candidates_count": len(candidates)}
    except Exception as e:
        return {"ok": False, "error": str(e), "path": path, "run_id": run_id}


def maybe_load_v34_from_disk(run_id: str) -> Optional[Dict[str, Any]]:
    """
    Convenience wrapper: attempt to ingest latest v34 xlsx from disk.
    Returns a snapshot dict if successful, else None.
    Used by evidence_bundle when vault has no cached v34.
    """
    path = _find_latest_xlsx()
    if not path:
        return None

    try:
        from openpyxl import load_workbook
    except Exception:
        return None

    try:
        wb = load_workbook(path, data_only=True)
        sheets: Dict[str, Any] = {}
        candidates: List[Dict[str, Any]] = []

        for name in wb.sheetnames:
            ws = wb[name]
            parsed = _parse_sheet(ws)
            if not parsed:
                continue
            sheets[name] = {"header": parsed["header"], "rows_preview": parsed["rows"][:50]}
            candidates.extend(_extract_candidates(parsed, sheet_name=name))

        snapshot = {
            "generated_ts": datetime.datetime.now().isoformat(),
            "source_file": os.path.basename(path),
            "source_path": path,
            "ingested_at": datetime.datetime.now().isoformat(),
            "sheets": sheets,
            "candidates": candidates[:200],
            "candidates_count": len(candidates),
            "note": "parsed headers + structured candidates for downstream prompts"
        }
        return snapshot
    except Exception:
        return None
