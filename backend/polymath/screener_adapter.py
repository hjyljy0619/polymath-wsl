from __future__ import annotations

import os
from pathlib import Path
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import pandas as pd

# NOTE:
# - This adapter is intentionally tolerant: V34 export columns vary across versions.
# - get_snapshot() supports optional max_rows for backward compatibility.

class ScreenerAdapter:
    def __init__(self, project_root: str | Path):
        self.project_root = Path(project_root)
        # common output locations
        self.search_dirs = [
            self.project_root / "polymath" / "screen_output",
            self.project_root / "screen_output",
            self.project_root / "outputs",
            self.project_root / "data",
        ]

    def get_latest_screener_file(self) -> Optional[Path]:
        candidates: List[Path] = []
        for d in self.search_dirs:
            if not d.exists():
                continue
            candidates += list(d.glob("SuperScreener_v34_ProAI_*.xlsx"))
            candidates += list(d.glob("super_screener_v34_pro*.xlsx"))
            candidates += list(d.glob("super_screener_v34*.xlsx"))
        if not candidates:
            return None
        candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        return candidates[0]

    def _is_today(self, ts: float) -> bool:
        # local time 기준
        dt = datetime.fromtimestamp(ts)
        now = datetime.now()
        return (dt.date() == now.date())

    def get_snapshot(self, max_rows: int = 25) -> Dict[str, Any]:
        """V34 Snapshot Data Contract (tolerant)

        Returns:
            {
              "file": "...",
              "generated_ts": "...(best effort)",
              "mtime": 1700000000.0,
              "age_hours": 12.3,
              "is_today": true/false,
              "top_picks": [ {raw row dict} ... ],
              "tickers": ["000660.KS", "NVDA", ...]   # extracted best-effort
            }
        """
        target_file = self.get_latest_screener_file()
        if not target_file:
            return {}

        try:
            mtime = target_file.stat().st_mtime
            age_hours = max(0.0, (datetime.now().timestamp() - mtime) / 3600.0)

            ts_str = os.path.basename(str(target_file))
            ts_str = ts_str.replace("SuperScreener_v34_ProAI_", "").replace(".xlsx", "")

            # sheet names vary; try common ones
            sheet_candidates = ["Top_Picks", "TOP_PICKS", "top_picks", "top", "추천", "추천종목"]
            sheet = None
            xls = pd.ExcelFile(target_file)
            for s in sheet_candidates:
                if s in xls.sheet_names:
                    sheet = s
                    break
            if sheet is None:
                # fallback to first sheet
                sheet = xls.sheet_names[0]

            df = pd.read_excel(target_file, sheet_name=sheet)
            records = df.head(max_rows).to_dict("records")

            clean_records = []
            for r in records:
                clean_r = {k: v for k, v in r.items() if pd.notna(v)}
                clean_records.append(clean_r)

            tickers = self._extract_tickers(clean_records)

            return {
                "file": str(target_file),
                "generated_ts": ts_str,
                "mtime": float(mtime),
                "age_hours": float(age_hours),
                "is_today": bool(self._is_today(mtime)),
                "sheet": sheet,
                "top_picks": clean_records,
                "tickers": tickers,
            }
        except Exception as e:
            print(f"[Adapter] Snapshot error: {e}")
            return {}

    def _extract_tickers(self, rows: List[Dict[str, Any]]) -> List[str]:
        # Try various column names
        key_candidates = [
            "Ticker", "ticker", "Symbol", "symbol", "Code", "code",
            "종목코드", "티커", "심볼", "종목", "종목코드(티커)"
        ]

        tickers: List[str] = []
        for r in rows:
            val = None
            for k in key_candidates:
                if k in r:
                    val = r.get(k)
                    break
            if val is None:
                continue

            s = str(val).strip()
            if not s:
                continue

            # Normalize: allow "000660" or "000660.KS" or "AAPL"
            s = s.replace(" ", "").upper()
            tickers.append(s)

        # de-dupe preserving order
        out: List[str] = []
        seen = set()
        for t in tickers:
            if t in seen:
                continue
            seen.add(t)
            out.append(t)
        return out
