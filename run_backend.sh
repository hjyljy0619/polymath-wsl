#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT/backend"

PYEXE=""
for cand in \
  "$PWD/.venv/bin/python" \
  "$ROOT/venv_wsl/bin/python" \
  "$PWD/.venv_build/bin/python"
do
  if [[ -x "$cand" ]]; then
    PYEXE="$cand"
    break
  fi
done

if [[ -z "$PYEXE" ]]; then
  if command -v python3 >/dev/null 2>&1; then
    PYEXE="$(command -v python3)"
  else
    echo "Python not found. Create backend/.venv or install python3 first." >&2
    exit 1
  fi
fi

echo "Using Python: $PYEXE"
export POLYMATH_HOST="${POLYMATH_HOST:-0.0.0.0}"
echo "Backend bind host: $POLYMATH_HOST"
exec "$PYEXE" sidecar_entry.py
