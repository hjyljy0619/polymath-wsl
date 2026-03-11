import json, sys
from pathlib import Path
BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))
from polymath.vault_db import vault
v = vault.get_latest_v34_snapshot() or {}
top = v.get('top_picks') or []
print('file', v.get('file'))
print('generated_ts', v.get('generated_ts'))
print('top_count', len(top))
if top:
    print('keys', list(top[0].keys()))
print('top_sample', json.dumps(top[:7], ensure_ascii=False))
