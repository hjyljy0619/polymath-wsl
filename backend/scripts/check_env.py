#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


CORE_MODULES = ["fastapi", "uvicorn", "dotenv", "pydantic", "httpx", "optuna"]
AUTOML_MODULES = ["autogluon", "tpot"]
PYCARET_MODULES = ["pycaret"]
AGENT_STACK_MODULES = ["langgraph", "langfuse", "ragas", "qdrant_client", "pymilvus"]

MODEL_PATH_ENV_KEYS = [
    "POLYMATH_AUTOML_MODEL_PATH",
    "POLYMATH_AUTOML_IDEA_MODEL_PATH",
    "POLYMATH_AUTOML_AUTOGLOON_MODEL_PATH",
    "POLYMATH_AUTOML_PYCARET_MODEL_PATH",
    "POLYMATH_AUTOML_TPOT_MODEL_PATH",
    "POLYMATH_AUTOML_IDEA_AUTOGLOON_MODEL_PATH",
    "POLYMATH_AUTOML_IDEA_PYCARET_MODEL_PATH",
    "POLYMATH_AUTOML_IDEA_TPOT_MODEL_PATH",
]


def _project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _probe_imports(modules: List[str]) -> List[str]:
    missing: List[str] = []
    for mod in modules:
        try:
            __import__(mod)
        except Exception:
            missing.append(mod)
    return missing


def _run_probe_local(python_exe: Path, modules: List[str]) -> Tuple[bool, str, List[str]]:
    try:
        exists = python_exe.exists()
    except OSError as e:
        return False, f"path error: {e}", modules[:]
    if not exists:
        return False, f"python not found: {python_exe}", modules[:]
    cmd = [str(python_exe), str(Path(__file__).resolve()), "--probe-imports", *modules]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True)
    except OSError as e:
        return False, f"probe failed: {e}", modules[:]
    out = (p.stdout or "").strip().splitlines()
    last = out[-1] if out else ""
    missing = [m for m in last.split(",") if m]
    if p.returncode != 0:
        err = (p.stderr or "").strip()
        msg = f"probe failed: {err}" if err else "probe failed"
        return False, msg, modules[:]
    return True, "ok", missing


def _to_windows_path(path: Path) -> Optional[str]:
    s = str(path)
    if s.startswith("/mnt/") and len(s) > 6:
        drive = s[5]
        if s[6:7] == "/":
            rest = s[7:].replace("/", "\\")
            return f"{drive.upper()}:\\{rest}"
    return None


def _run_probe_windows(project_root: Path, win_python_rel: str, modules: List[str]) -> Tuple[bool, str, List[str]]:
    if os.name == "nt":
        local_python = project_root / Path(win_python_rel.replace("\\", "/"))
        return _run_probe_local(local_python, modules)

    if not shutil.which("cmd.exe"):
        return False, "cmd.exe not available", modules[:]
    win_root = _to_windows_path(project_root)
    win_script = _to_windows_path(Path(__file__).resolve())
    if not win_root or not win_script:
        return False, "failed to convert paths to windows format", modules[:]

    args = " ".join(modules)
    cmdline = f"cd /d {win_root} && {win_python_rel} {win_script} --probe-imports {args}"
    try:
        p = subprocess.run(["cmd.exe", "/c", cmdline], capture_output=True, text=True)
    except PermissionError:
        return False, "cmd.exe permission denied", modules[:]
    except OSError as e:
        return False, f"cmd.exe execution failed: {e}", modules[:]
    out = (p.stdout or "").strip().splitlines()
    last = out[-1] if out else ""
    missing = [m for m in last.split(",") if m]
    if p.returncode != 0:
        err = (p.stderr or "").strip()
        msg = f"probe failed: {err}" if err else "probe failed"
        return False, msg, modules[:]
    return True, "ok", missing


def _win_to_posix_path(s: str) -> Optional[Path]:
    m = re.match(r"^([A-Za-z]):[\\/](.*)$", s.strip())
    if not m:
        return None
    drive = m.group(1).lower()
    rest = m.group(2).replace("\\", "/")
    return Path(f"/mnt/{drive}/{rest}")


def _parse_env_file(path: Path) -> Dict[str, str]:
    out: Dict[str, str] = {}
    if not path.exists():
        return out
    for raw in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.strip()] = v.strip()
    return out


def _check_model_paths(project_root: Path, env_map: Dict[str, str]) -> Dict[str, Any]:
    details: List[Dict[str, Any]] = []
    all_ok = True
    for key in MODEL_PATH_ENV_KEYS:
        val = env_map.get(key, "").strip()
        if not val:
            details.append({"key": key, "status": "warn", "message": "not set"})
            continue
        if os.name == "nt":
            p = Path(val)
            if not p.is_absolute():
                p = project_root / p
        else:
            p = _win_to_posix_path(val)
            if p is None:
                p = Path(val)
                if not p.is_absolute():
                    p = project_root / p
        ok = p.exists()
        resolved_path = str(p)
        # PyCaret load_model() commonly stores model as "<base>.pkl" while env keeps "<base>".
        if (not ok) and p.suffix == "":
            alt = p.with_suffix(".pkl")
            if alt.exists():
                ok = True
                resolved_path = str(alt)

        details.append({"key": key, "status": "ok" if ok else "fail", "path": resolved_path, "raw": val})
        all_ok = all_ok and ok
    return {"ok": all_ok, "details": details}


def _check_threshold_profile(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {"ok": False, "message": f"missing: {path}"}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        return {"ok": False, "message": f"invalid json: {e}"}
    thresholds = payload.get("thresholds")
    if not isinstance(thresholds, dict):
        return {"ok": False, "message": "missing 'thresholds' object"}
    required = {"risk_off_score_min", "risk_on_score_max", "neutral_accel_min", "risk_on_accel_min"}
    missing = sorted([k for k in required if k not in thresholds])
    if missing:
        return {"ok": False, "message": f"missing keys: {', '.join(missing)}"}
    return {"ok": True, "message": "ok"}


def _check_wsl_cmd_interop() -> Dict[str, Any]:
    if os.name == "nt":
        return {"ok": True, "message": "native windows runtime"}
    if not os.getenv("WSL_DISTRO_NAME"):
        return {"ok": True, "message": "not_wsl"}
    cmd = shutil.which("cmd.exe") or "/mnt/c/Windows/system32/cmd.exe"
    try:
        p = subprocess.run(
            [cmd, "/d", "/c", "echo", "ok"],
            capture_output=True,
            text=False,
            timeout=3,
            check=False,
        )
        if p.returncode == 0:
            return {"ok": True, "message": "ok", "cmd": cmd}
        stderr_txt = (p.stderr or b"").decode("utf-8", errors="replace").strip()
        stdout_txt = (p.stdout or b"").decode("utf-8", errors="replace").strip()
        err = stderr_txt or stdout_txt or f"exit={p.returncode}"
        return {"ok": False, "message": err[:240], "cmd": cmd}
    except Exception as e:
        return {"ok": False, "message": f"{type(e).__name__}: {e}", "cmd": cmd}


def _check_dns_resolution(hosts: List[str]) -> Dict[str, Any]:
    rows: List[Dict[str, Any]] = []
    all_ok = True
    for host in hosts:
        try:
            addrs = socket.getaddrinfo(host, None)
            uniq = sorted({r[4][0] for r in addrs if r and len(r) >= 5 and r[4]})
            rows.append({"host": host, "ok": True, "resolved": uniq[:4]})
        except Exception as e:
            all_ok = False
            rows.append({"host": host, "ok": False, "error": f"{type(e).__name__}: {e}"})
    return {"ok": all_ok, "details": rows}


def _format_probe_line(name: str, ok: bool, missing: List[str], note: str = "") -> str:
    if not ok:
        return f"[FAIL] {name}: {note or 'probe failed'}"
    if missing:
        return f"[FAIL] {name}: missing {', '.join(missing)}"
    return f"[OK] {name}"


def run_checks() -> Tuple[int, Dict[str, Any]]:
    project_root = _project_root()
    is_windows = os.name == "nt"
    results: Dict[str, Any] = {"project_root": str(project_root), "checks": {}}

    if is_windows:
        system_python = Path(sys.executable)
    else:
        system_python = Path("/usr/bin/python3")
        if not system_python.exists():
            system_python = Path(shutil.which("python3") or sys.executable)

    wsl_sys_ok, wsl_sys_note, wsl_sys_missing = _run_probe_local(system_python, CORE_MODULES)
    results["checks"]["wsl_python3_core"] = {
        "ok": bool(wsl_sys_ok and not wsl_sys_missing),
        "missing": wsl_sys_missing,
        "note": wsl_sys_note,
        "python": str(system_python),
        "required": False,
    }

    wsl_venv = project_root / "venv_wsl" / "bin" / "python"
    wsl_venv_ok, wsl_venv_note, wsl_venv_missing = _run_probe_local(wsl_venv, CORE_MODULES)
    results["checks"]["wsl_venv_wsl_core"] = {
        "ok": bool(wsl_venv_ok and not wsl_venv_missing),
        "missing": wsl_venv_missing,
        "note": wsl_venv_note,
        "python": str(wsl_venv),
        "required": (not is_windows),
    }

    win_venv_ok, win_venv_note, win_venv_missing = _run_probe_windows(
        project_root,
        r"venv\Scripts\python.exe",
        CORE_MODULES + AUTOML_MODULES,
    )
    results["checks"]["win_venv_core_automl"] = {
        "ok": bool(win_venv_ok and not win_venv_missing),
        "missing": win_venv_missing,
        "note": win_venv_note,
        "required": is_windows,
    }

    win_pycaret_ok, win_pycaret_note, win_pycaret_missing = _run_probe_windows(
        project_root,
        r"venv_pycaret\Scripts\python.exe",
        PYCARET_MODULES,
    )
    results["checks"]["win_venv_pycaret"] = {
        "ok": bool(win_pycaret_ok and not win_pycaret_missing),
        "missing": win_pycaret_missing,
        "note": win_pycaret_note,
        "required": is_windows,
    }

    if is_windows:
        agent_ok, agent_note, agent_missing = _run_probe_windows(
            project_root,
            r"venv\Scripts\python.exe",
            AGENT_STACK_MODULES,
        )
        install_hint = "venv\\Scripts\\python.exe -m pip install langgraph langfuse ragas qdrant-client pymilvus"
    else:
        agent_ok, agent_note, agent_missing = _run_probe_local(
            project_root / "venv_wsl" / "bin" / "python",
            AGENT_STACK_MODULES,
        )
        install_hint = "./venv_wsl/bin/python -m pip install langgraph langfuse ragas qdrant-client pymilvus"
    results["checks"]["agent_stack_optional"] = {
        "ok": bool(agent_ok and not agent_missing),
        "missing": agent_missing,
        "note": agent_note,
        "required": False,
        "install_hint": install_hint,
    }

    threshold_check = _check_threshold_profile(project_root / "backend" / "data" / "investment_thresholds.json")
    threshold_check["required"] = True
    results["checks"]["threshold_profile"] = threshold_check

    env_map = _parse_env_file(project_root / "backend" / ".env")
    model_paths = _check_model_paths(project_root, env_map)
    model_paths["required"] = True
    results["checks"]["automl_model_paths"] = model_paths

    script_paths = [
        project_root / "backend" / "scripts" / "check_env.py",
        project_root / "backend" / "scripts" / "install_env.py",
        project_root / "backend" / "scripts" / "check_agent_stack.py",
        project_root / "backend" / "scripts" / "tune_investment_thresholds.py",
        project_root / "skills" / "polymath-investment-ops" / "scripts" / "run_investment_regression_suite.sh",
        project_root / "skills" / "polymath-investment-ops" / "scripts" / "replay_fallback_stock_pack.py",
    ]
    missing_scripts = [str(p) for p in script_paths if not p.exists()]
    results["checks"]["required_scripts"] = {"ok": not missing_scripts, "missing": missing_scripts, "required": True}

    wsl_cmd = _check_wsl_cmd_interop()
    wsl_cmd["required"] = False
    results["checks"]["wsl_cmd_interop"] = wsl_cmd

    dns_check = _check_dns_resolution(["news.google.com", "query1.finance.yahoo.com"])
    dns_check["required"] = False
    results["checks"]["dns_resolution"] = dns_check

    has_fail = False
    for key, item in results["checks"].items():
        if bool(item.get("required", True)) and not bool(item.get("ok")):
            has_fail = True

    return (1 if has_fail else 0), results


def _print_human(results: Dict[str, Any]) -> None:
    checks = results.get("checks", {})
    print(f"[INFO] project_root={results.get('project_root')}")
    wsl_sys = checks.get("wsl_python3_core", {})
    if wsl_sys.get("ok", False):
        print(_format_probe_line("wsl python3(core)", True, [], ""))
    elif not bool(wsl_sys.get("required", True)):
        print(f"[WARN] wsl python3(core): missing {', '.join(wsl_sys.get('missing', []))}")
    else:
        print(_format_probe_line("wsl python3(core)", False, wsl_sys.get("missing", []), wsl_sys.get("note", "")))

    wsl_venv = checks.get("wsl_venv_wsl_core", {})
    if wsl_venv.get("ok", False):
        print(_format_probe_line("wsl venv_wsl(core)", True, [], ""))
    elif not bool(wsl_venv.get("required", True)):
        print(f"[WARN] wsl venv_wsl(core): {wsl_venv.get('note', 'skipped')}")
    else:
        print(_format_probe_line("wsl venv_wsl(core)", False, wsl_venv.get("missing", []), wsl_venv.get("note", "")))

    win_venv = checks.get("win_venv_core_automl", {})
    if win_venv.get("ok", False):
        print(_format_probe_line("win venv(core+automl)", True, [], ""))
    elif not bool(win_venv.get("required", True)):
        print(f"[WARN] win venv(core+automl): {win_venv.get('note', 'skipped')}")
    else:
        print(_format_probe_line("win venv(core+automl)", False, win_venv.get("missing", []), win_venv.get("note", "")))

    win_pc = checks.get("win venv_pycaret", checks.get("win_venv_pycaret", {}))
    if win_pc.get("ok", False):
        print(_format_probe_line("win venv_pycaret(pycaret)", True, [], ""))
    elif not bool(win_pc.get("required", True)):
        print(f"[WARN] win venv_pycaret(pycaret): {win_pc.get('note', 'skipped')}")
    else:
        print(_format_probe_line("win venv_pycaret(pycaret)", False, win_pc.get("missing", []), win_pc.get("note", "")))

    ag = checks.get("agent_stack_optional", {})
    if ag.get("ok", False):
        print("[OK] agent stack optional (langgraph/langfuse/ragas/qdrant/milvus)")
    else:
        msg = ag.get("note", "")
        missing = ", ".join(ag.get("missing", []) or [])
        hint = ag.get("install_hint", "")
        print(f"[WARN] agent stack optional: missing {missing}" + (f" / {msg}" if msg else ""))
        if hint:
            print(f" - install hint: {hint}")

    th = checks.get("threshold_profile", {})
    print(f"[{'OK' if th.get('ok') else 'FAIL'}] threshold_profile: {th.get('message', '')}")

    rs = checks.get("required_scripts", {})
    if rs.get("ok"):
        print("[OK] required scripts")
    else:
        print(f"[FAIL] required scripts: missing {', '.join(rs.get('missing', []))}")

    mp = checks.get("automl_model_paths", {})
    if mp.get("ok"):
        print("[OK] automl model paths")
    else:
        print("[FAIL] automl model paths")
        for row in mp.get("details", []):
            status = str(row.get("status", "fail")).upper()
            key = row.get("key", "")
            if row.get("status") == "warn":
                print(f" - [WARN] {key}: {row.get('message', 'not set')}")
            else:
                print(f" - [{status}] {key}: {row.get('path', row.get('raw', ''))}")

    wi = checks.get("wsl_cmd_interop", {})
    if wi:
        if wi.get("ok"):
            print("[OK] wsl cmd interop")
        else:
            print(f"[WARN] wsl cmd interop: {wi.get('message', 'failed')}")

    dns = checks.get("dns_resolution", {})
    if dns:
        if dns.get("ok"):
            print("[OK] dns resolution (news/yahoo)")
        else:
            failed = [row.get("host", "") for row in dns.get("details", []) if not row.get("ok")]
            print(f"[WARN] dns resolution: failed {', '.join([h for h in failed if h])}")


def main() -> int:
    parser = argparse.ArgumentParser(description="One-click environment checks for Polymath runtimes.")
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON output.")
    parser.add_argument("--probe-imports", nargs="*", default=None, help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.probe_imports is not None:
        missing = _probe_imports(list(args.probe_imports))
        print(",".join(missing))
        return 0

    code, results = run_checks()
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        _print_human(results)
        print(f"[{'PASS' if code == 0 else 'FAIL'}] check_env")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
