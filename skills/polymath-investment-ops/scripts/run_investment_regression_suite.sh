#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
SKILL_DIR="$ROOT/skills/polymath-investment-ops"

echo "[1/3] deterministic target checks"
bash "$SKILL_DIR/scripts/verify_investment_targets.sh"

echo "[2/3] fixture replay checks"
python3 "$SKILL_DIR/scripts/replay_fallback_stock_pack.py"

echo "[3/3] runtime api snapshot checks (optional if backend is up)"
if curl -sS -m 2 "http://127.0.0.1:8000/health" >/dev/null; then
  GOLDEN="$SKILL_DIR/fixtures/api_snapshot.golden.json"
  CANDIDATE="$SKILL_DIR/tmp/api_snapshot.current.json"
  if [[ ! -f "$GOLDEN" ]]; then
    python3 "$SKILL_DIR/scripts/api_snapshot_regression.py" capture-compare \
      --base-url "http://127.0.0.1:8000" \
      --golden "$GOLDEN" \
      --candidate "$CANDIDATE" \
      --bootstrap-golden
  else
    python3 "$SKILL_DIR/scripts/api_snapshot_regression.py" capture-compare \
      --base-url "http://127.0.0.1:8000" \
      --golden "$GOLDEN" \
      --candidate "$CANDIDATE"
  fi
else
  echo "[SKIP] backend is not reachable at 127.0.0.1:8000"
fi

echo "[DONE] investment regression suite finished"
