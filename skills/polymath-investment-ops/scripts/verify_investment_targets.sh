#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"

FILES=(
  "backend/polymath/emergence/investment_pipeline.py"
  "backend/polymath/maestro.py"
  "backend/main.py"
)

for f in "${FILES[@]}"; do
  if [[ ! -f "$ROOT/$f" ]]; then
    echo "[FAIL] missing file: $f"
    exit 1
  fi
done

echo "[CHECK] python compile targets"
python3 -m py_compile \
  "$ROOT/backend/polymath/emergence/investment_pipeline.py" \
  "$ROOT/backend/polymath/maestro.py" \
  "$ROOT/backend/main.py"
echo "[OK] py_compile passed"

echo "[CHECK] key markers in investment pipeline"
rg -n "market_gate|risk_off|top_pick_overall|fallback_stock_pack|acceleration_score" \
  "$ROOT/backend/polymath/emergence/investment_pipeline.py" >/dev/null
echo "[OK] investment pipeline markers found"

echo "[CHECK] key markers in maestro report"
rg -n "KR/US 7종|Top Pick|fallback_stock_pack|accel" \
  "$ROOT/backend/polymath/maestro.py" >/dev/null
echo "[OK] maestro markers found"

echo "[CHECK] key markers in main endpoints"
rg -n "/v34/run|/v34/run/latest|/results/latest|/results/open" \
  "$ROOT/backend/main.py" >/dev/null
echo "[OK] endpoint markers found"

echo "[DONE] deterministic checks passed"
