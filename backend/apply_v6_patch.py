import re, sys, shutil, zipfile
import os
from pathlib import Path

def backup(p: Path):
    b = p.with_suffix(p.suffix + ".bak")
    if not b.exists():
        b.write_bytes(p.read_bytes())

def find_backend_root() -> Path:
    here = Path.cwd()
    if (here / "main.py").exists():
        return here
    raise SystemExit("ERROR: main.py가 있는 backend 폴더에서 실행하세요.")

def find_polymath_dir(root: Path) -> Path:
    cand = root / "polymath"
    if (cand / "maestro.py").exists() or (cand / "sentinel.py").exists():
        return cand
    for p in root.rglob("maestro.py"):
        if p.parent.name == "polymath":
            return p.parent
    raise SystemExit("ERROR: polymath 폴더를 찾지 못했습니다. maestro.py가 있는 경로를 확인하세요.")

def insert_after_app_fastapi(main_text: str) -> str:
    if "snapshot_router" in main_text and "include_router" in main_text:
        return main_text
    m = re.search(r"^app\s*=\s*FastAPI\([^\\n]*\)\s*$", main_text, re.M)
    if not m:
        m = re.search(r"app\s*=\s*FastAPI\(", main_text)
        if not m:
            raise SystemExit("ERROR: main.py에서 app = FastAPI(...)를 찾지 못했습니다.")
        end = main_text.find("\n", m.start())
        if end == -1: end = len(main_text)
        insert_at = end + 1
    else:
        insert_at = m.end() + 1

    snippet = (
        "\n# --- v6 Market Snapshot router ---\n"
        "from polymath.api_snapshot import router as snapshot_router\n"
        "app.include_router(snapshot_router)\n"
        "# --- end v6 ---\n\n"
    )
    return main_text[:insert_at] + snippet + main_text[insert_at:]

def insert_before_return_result(sentinel_text: str) -> str:
    if "enforce_freshness_gate" in sentinel_text:
        return sentinel_text
    idx = sentinel_text.rfind("return result")
    if idx == -1:
        raise SystemExit("ERROR: sentinel.py에서 'return result'를 찾지 못했습니다.")
    snippet = (
        "\n        # --- v6 Freshness Gate ---\n"
        "        from polymath.freshness_gate import enforce_freshness_gate\n"
        "        enforce_freshness_gate(result, response=response, user_query=user_query, context=context)\n"
        "        # --- end v6 ---\n\n"
    )
    return sentinel_text[:idx] + snippet + sentinel_text[idx:]

def insert_snapshot_into_maestro(maestro_text: str) -> str:
    if "create_market_snapshot" in maestro_text and "market_snapshot_text" in maestro_text:
        return maestro_text

    m = re.search(r"ctx\s*=\s*\{", maestro_text)
    if not m:
        m = re.search(r"^\s*prompt\s*=\s*.*$", maestro_text, re.M)
        if not m:
             return maestro_text # Or raise error
        insert_at = m.end() + 1
    else:
        insert_at = maestro_text.find("\n", m.start()) + 1

    snippet = (
        "\n        # --- v6 Market Snapshot injection ---\n"
        "        from polymath.market_snapshot import build_market_snapshot_text, create_market_snapshot\n"
        "        v34_snap = ctx.get('v34') or ctx.get('v34_snapshot')\n"
        "        snap = create_market_snapshot(include_v34=v34_snap)\n"
        "        ctx['market_snapshot_id'] = snap['snapshot_id']\n"
        "        ctx['market_snapshot_text'] = build_market_snapshot_text(snap)\n"
        "        try:\n"
        "            if 'prompt' in locals():\n"
        "                prompt += \"\\n\\n\" + ctx['market_snapshot_text']\n"
        "        except Exception:\n"
        "            pass\n"
        "        # --- end v6 ---\n\n"
    )
    return maestro_text[:insert_at] + snippet + maestro_text[insert_at:]

def main():
    root = find_backend_root()
    poly = find_polymath_dir(root)

    print(f"OK: Target directory -> {poly}")

    # 1) main.py patch
    main_py = root / "main.py"
    backup(main_py)
    txt = main_py.read_text(encoding="utf-8")
    txt2 = insert_after_app_fastapi(txt)
    main_py.write_text(txt2, encoding="utf-8")
    print("OK: main.py router 삽입 완료")

    # 2) sentinel.py patch
    sentinel_py = poly / "sentinel.py"
    backup(sentinel_py)
    st = sentinel_py.read_text(encoding="utf-8")
    st2 = insert_before_return_result(st)
    sentinel_py.write_text(st2, encoding="utf-8")
    print("OK: sentinel.py freshness gate 삽입 완료")

    # 3) maestro.py patch
    maestro_py = poly / "maestro.py"
    backup(maestro_py)
    mt = maestro_py.read_text(encoding="utf-8")
    mt2 = insert_snapshot_into_maestro(mt)
    maestro_py.write_text(mt2, encoding="utf-8")
    print("OK: maestro.py market snapshot 주입 완료")

    print("\nDONE: 적용 완료.")

if __name__ == "__main__":
    main()
