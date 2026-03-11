#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT/frontend"

NPM_BIN="$(command -v npm || true)"
if [[ "$NPM_BIN" == /mnt/* || "$NPM_BIN" == *.cmd || "$NPM_BIN" == *.exe ]]; then
  NPM_BIN=""
fi

if [[ -z "$NPM_BIN" ]]; then
  for cand in \
    "$HOME"/.nvm/versions/node/*/bin/npm \
    /usr/bin/npm \
    /usr/local/bin/npm
  do
    if [[ "$cand" == /mnt/* || "$cand" == *.cmd || "$cand" == *.exe ]]; then
      continue
    fi
    if [[ -x "$cand" ]]; then
      NPM_BIN="$cand"
      break
    fi
  done
fi

if [[ -z "$NPM_BIN" ]]; then
  echo "npm not found in Linux/WSL PATH. Install Node.js in WSL/Linux first." >&2
  exit 1
fi

export PATH="$(dirname "$NPM_BIN"):$PATH"

if [[ ! -d node_modules ]]; then
  "$NPM_BIN" install
else
  echo "[INFO] Using existing frontend/node_modules."
  echo "[INFO] If this copy came from Windows and Next.js fails, remove frontend/node_modules and run npm install again in WSL/Linux."
fi

exec "$NPM_BIN" run dev -- -p 3000
