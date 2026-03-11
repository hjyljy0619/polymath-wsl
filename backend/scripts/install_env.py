#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple


CORE_MODULES = ["fastapi", "uvicorn", "dotenv", "pydantic", "httpx", "optuna"]
AUTOML_MODULES = ["autogluon", "tpot"]
PYCARET_MODULES = ["pycaret"]
AGENT_STACK_MODULES = ["langgraph", "langfuse", "ragas", "qdrant_client", "pymilvus"]
MODULE_TO_PACKAGE = {"dotenv": "python-dotenv"}
MODULE_TO_PACKAGE.update(
    {
        "qdrant_client": "qdrant-client",
    }
)


@dataclass
class Target:
    name: str
    python_exe: Path
    modules: List[str]
    required: bool
    allow_create_venv: bool = False
    use_user_install: bool = False


def _project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _check_env_script() -> Path:
    return Path(__file__).resolve().parent / "check_env.py"


def _probe_imports(python_exe: Path, modules: List[str]) -> Tuple[bool, str, List[str]]:
    if not python_exe.exists():
        return False, f"python not found: {python_exe}", modules[:]
    cmd = [str(python_exe), str(_check_env_script()), "--probe-imports", *modules]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True)
    except OSError as e:
        return False, f"probe failed: {e}", modules[:]
    if p.returncode != 0:
        err = (p.stderr or "").strip() or (p.stdout or "").strip()
        return False, f"probe failed: {err or 'unknown error'}", modules[:]
    lines = (p.stdout or "").strip().splitlines()
    last = lines[-1].strip() if lines else ""
    missing = [m for m in last.split(",") if m]
    return True, "ok", missing


def _install_packages(python_exe: Path, packages: List[str], use_user_install: bool) -> Tuple[bool, str]:
    if not packages:
        return True, "nothing to install"
    cmd = [str(python_exe), "-m", "pip", "install"]
    if use_user_install:
        cmd.append("--user")
    cmd.extend(packages)
    try:
        p = subprocess.run(cmd, capture_output=True, text=True)
    except OSError as e:
        return False, f"pip failed: {e}"
    if p.returncode != 0:
        err = (p.stderr or "").strip()
        out = (p.stdout or "").strip()
        snippet_src = err or out or "unknown error"
        lines = [ln.strip() for ln in snippet_src.splitlines() if ln.strip()]
        snippet = " | ".join(lines[-3:]) if lines else "unknown error"
        return False, snippet[:700]
    return True, "ok"


def _module_to_package(modules: List[str]) -> List[str]:
    out: List[str] = []
    for mod in modules:
        pkg = MODULE_TO_PACKAGE.get(mod, mod)
        if pkg not in out:
            out.append(pkg)
    return out


def _create_venv_if_missing(target: Target) -> Tuple[bool, str]:
    if target.python_exe.exists():
        return True, "exists"
    if not target.allow_create_venv:
        return False, f"python not found: {target.python_exe}"
    venv_dir = target.python_exe.parent.parent
    base_python = shutil.which("python3") or shutil.which("python")
    if not base_python:
        return False, "python3 not found for venv creation"
    cmd = [base_python, "-m", "venv", str(venv_dir)]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True)
    except OSError as e:
        return False, f"venv create failed: {e}"
    if p.returncode != 0:
        err = (p.stderr or "").strip() or (p.stdout or "").strip()
        return False, f"venv create failed: {err or 'unknown error'}"
    if not target.python_exe.exists():
        return False, f"venv created but python missing: {target.python_exe}"
    return True, "created"


def _build_targets(project_root: Path, include_system_python: bool, with_agent_stack: bool) -> List[Target]:
    def _mods(base: List[str]) -> List[str]:
        out = list(base)
        if with_agent_stack:
            out.extend(AGENT_STACK_MODULES)
        return out

    if os.name == "nt":
        return [
            Target(
                name="win_venv_core_automl",
                python_exe=project_root / "venv" / "Scripts" / "python.exe",
                modules=_mods(CORE_MODULES + AUTOML_MODULES),
                required=True,
            ),
            Target(
                name="win_venv_pycaret",
                python_exe=project_root / "venv_pycaret" / "Scripts" / "python.exe",
                modules=_mods(PYCARET_MODULES),
                required=True,
            ),
        ]

    targets: List[Target] = [
        Target(
            name="wsl_venv_wsl_core",
            python_exe=project_root / "venv_wsl" / "bin" / "python",
            modules=_mods(CORE_MODULES),
            required=True,
            allow_create_venv=True,
        )
    ]
    if include_system_python:
        sys_py = Path(shutil.which("python3") or "/usr/bin/python3")
        targets.append(
            Target(
                name="wsl_system_python3_core",
                python_exe=sys_py,
                modules=_mods(CORE_MODULES),
                required=False,
                use_user_install=True,
            )
        )
    return targets


def run_install(include_system_python: bool = False, with_agent_stack: bool = False) -> Tuple[int, Dict[str, object]]:
    project_root = _project_root()
    targets = _build_targets(
        project_root=project_root,
        include_system_python=include_system_python,
        with_agent_stack=with_agent_stack,
    )

    result: Dict[str, object] = {
        "project_root": str(project_root),
        "os_name": os.name,
        "include_system_python": include_system_python,
        "with_agent_stack": with_agent_stack,
        "targets": [],
    }
    target_results: List[Dict[str, object]] = []

    has_required_fail = False
    for target in targets:
        row: Dict[str, object] = {
            "name": target.name,
            "python": str(target.python_exe),
            "required": target.required,
            "ok": False,
            "created_venv": False,
            "install_attempted": False,
            "install_packages": [],
            "initial_missing": [],
            "final_missing": [],
            "note": "",
        }

        created_ok, created_note = _create_venv_if_missing(target)
        if not created_ok:
            row["note"] = created_note
            if target.required:
                has_required_fail = True
            target_results.append(row)
            continue
        row["created_venv"] = created_note == "created"

        probe_ok, probe_note, initial_missing = _probe_imports(target.python_exe, target.modules)
        row["initial_missing"] = initial_missing
        if not probe_ok:
            row["note"] = probe_note
            if target.required:
                has_required_fail = True
            target_results.append(row)
            continue

        packages = _module_to_package(initial_missing)
        row["install_packages"] = packages
        if packages:
            row["install_attempted"] = True
            install_ok, install_note = _install_packages(
                python_exe=target.python_exe,
                packages=packages,
                use_user_install=target.use_user_install,
            )
            row["note"] = install_note
            if not install_ok:
                row["final_missing"] = initial_missing
                if target.required:
                    has_required_fail = True
                target_results.append(row)
                continue

        final_probe_ok, final_probe_note, final_missing = _probe_imports(target.python_exe, target.modules)
        row["final_missing"] = final_missing
        if not final_probe_ok:
            row["note"] = final_probe_note
            if target.required:
                has_required_fail = True
            target_results.append(row)
            continue

        row["ok"] = len(final_missing) == 0
        if not row["ok"] and target.required:
            has_required_fail = True
        if not row["note"]:
            row["note"] = "ok"
        target_results.append(row)

    result["targets"] = target_results
    result["overall_ok"] = not has_required_fail
    return (0 if not has_required_fail else 1), result


def _print_human(result: Dict[str, object], code: int) -> None:
    print(f"[INFO] project_root={result.get('project_root')}")
    print(f"[INFO] os={result.get('os_name')} include_system_python={result.get('include_system_python')}")
    for row in result.get("targets", []):
        if not isinstance(row, dict):
            continue
        status = "OK" if row.get("ok") else ("WARN" if not row.get("required", True) else "FAIL")
        print(
            f"[{status}] {row.get('name')}: missing_before={row.get('initial_missing')} "
            f"missing_after={row.get('final_missing')} note={row.get('note')}"
        )
    print(f"[{'PASS' if code == 0 else 'FAIL'}] install_env")


def main() -> int:
    parser = argparse.ArgumentParser(description="Install missing Polymath runtime dependencies.")
    parser.add_argument("--json", action="store_true", help="Print JSON output")
    parser.add_argument(
        "--include-system-python",
        action="store_true",
        help="Also attempt user-site installs for WSL system python3",
    )
    parser.add_argument(
        "--with-agent-stack",
        action="store_true",
        help="Also install LangGraph/Langfuse/Ragas/Qdrant/Milvus client modules.",
    )
    args = parser.parse_args()

    code, result = run_install(
        include_system_python=bool(args.include_system_python),
        with_agent_stack=bool(args.with_agent_stack),
    )
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        _print_human(result, code)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
