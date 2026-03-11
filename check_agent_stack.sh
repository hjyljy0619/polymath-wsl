#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WSL_PY="$ROOT/venv_wsl/bin/python"

if [[ -x "$WSL_PY" ]]; then
  exec "$WSL_PY" "$ROOT/backend/scripts/check_agent_stack.py" "$@"
fi

exec python3 "$ROOT/backend/scripts/check_agent_stack.py" "$@"
