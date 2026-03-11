import json
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from polymath.adapters.screener_adapter import ScreenerAdapter

a = ScreenerAdapter()
s = a.get_snapshot() or {}
top = s.get('top_picks') or []
print('file=', s.get('file'))
print('generated_ts=', s.get('generated_ts'))
print('count=', len(top))
if top:
    print('keys=', list(top[0].keys()))
print('sample=', json.dumps(top[:5], ensure_ascii=False))
