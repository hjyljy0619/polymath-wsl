from __future__ import annotations
import glob
import asyncio
import importlib.util
import os
import re
import shutil
import time
import subprocess
import urllib.request
import urllib.error
from urllib.parse import urlsplit, urlunsplit

# Load environment variables from backend/.env (not process CWD)
try:
    from dotenv import load_dotenv
    _ENV_PATH = os.path.join(os.path.dirname(__file__), ".env")
    load_dotenv(dotenv_path=_ENV_PATH, override=False)
    print(f"[OK] .env loaded: {_ENV_PATH}")
except ImportError:
    print("[WARN] python-dotenv not installed")

# Configure stdout/stderr for UTF-8 on Windows with Line Buffering
import sys
import io
if sys.platform.startswith("win"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace', line_buffering=True)
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace', line_buffering=True)

import json, uuid
import threading
from pathlib import Path
from typing import Optional, Dict, Any, List
from datetime import datetime, timedelta

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel

# Polymath core
from polymath.maestro import Maestro

# --- Runtime patches (safe no-op if unavailable) ---
try:
    from polymath.patches.v22_runtime import apply_patch as _apply_patch  # type: ignore
    _apply_patch()
except Exception:
    pass

from polymath.outcome_engine import outcome_engine # [V5]
from polymath.api_snapshot import router as snapshot_router # [V6]
from api.agent_stack import get_agent_stack_status
from polymath.ops_monitor import get_latest_metrics as get_ops_latest_metrics
print("[DEBUG] Main: Imported Maestro")
try:
    from polymath.schemas_v35 import (
        RunEnvelopeV1, RunInputV1, RunOutputV1, RunRoutingV1, 
        IdeaPackageV1, EvidenceBundleV1, GateReportV1, GateStatus
    )
    V35_ENABLED = True
except ImportError:
    V35_ENABLED = False
    print("[WARN] V35 Schemas not found, falling back to legacy mode")

POLYMATH_HOME = os.getenv("POLYMATH_HOME")
BASE_DIR = Path(POLYMATH_HOME).resolve() if POLYMATH_HOME else Path(__file__).resolve().parent
RUNS_DIR = BASE_DIR / "data" / "runs"
DATASETS_DIR = BASE_DIR / "data" / "datasets"
OUTPUTS_DIR = BASE_DIR / "outputs"
SCREEN_OUTPUT_DIR = BASE_DIR / "polymath" / "screen_output"
AUTOML_DIR = BASE_DIR / "models" / "automl_rankers"
V34_RUN_STATE_FILE = BASE_DIR / "data" / "v34_run_jobs.json"
STARTUP_ADVISOR_STATE_FILE = BASE_DIR / "data" / "startup_advisor_state.json"
AGENT_STACK_DIR = BASE_DIR / "data" / "agent_stack"
TRACE_EVENTS_FILE = AGENT_STACK_DIR / "trace_events.jsonl"
RAGAS_SAMPLES_FILE = AGENT_STACK_DIR / "ragas_samples.jsonl"
BACKTEST_REPORT_DIR = BASE_DIR / "data" / "backtests"
OPS_MONITOR_DIR = BASE_DIR / "data" / "ops_monitor"
EVAL_REPORT_DIR = BASE_DIR / "data" / "evals"
DEVASSIST_DIR = BASE_DIR / "data" / "devassist"
DEVASSIST_PROPOSALS_DIR = DEVASSIST_DIR / "proposals"
DEVASSIST_TX_DIR = DEVASSIST_DIR / "tx"
DEVASSIST_BACKUP_DIR = DEVASSIST_DIR / "backups"
DEVASSIST_HISTORY_FILE = DEVASSIST_DIR / "history.jsonl"
INVESTMENT_CANDIDATE_BOARD_FILE = DEVASSIST_DIR / "investment_candidate_board.json"
INVESTMENT_CANDIDATE_METRICS_HISTORY_FILE = DEVASSIST_DIR / "investment_candidate_metrics_history.jsonl"
INVESTMENT_AUTO_JUDGE_RULES_FILE = DEVASSIST_DIR / "investment_auto_judge_rules.json"
DEVASSIST_ALLOWED_ENV_KEYS = {
    "POLYMATH_V34_LINKED_NEWS_CAP",
    "POLYMATH_V34_LINKED_QUERY_LIMIT",
    "POLYMATH_V34_LINKED_PER_QUERY",
    "POLYMATH_V34_LINKED_EXTRACTIVE_MAP",
    "REASONER_MAX_HYPOTHESES",
    "REASONER_TARGET_OUTPUT_CHARS",
    "REASONER_MAX_OUTPUT_CHARS",
}


def _append_jsonl(path: Path, row: Dict[str, Any]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except Exception:
        return
DEVASSIST_ALLOWED_CODE_FILES = {
    "frontend/app/chat/page.tsx",
    "backend/main.py",
    "backend/api/polymathpro_router.py",
}
DEVASSIST_BLOCKED_CORE_FILES = {
    "backend/polymath/emergence/investment_pipeline.py",
    "backend/polymath/maestro.py",
}
DEVASSIST_LM_LOAD_COOLDOWN_SEC = int(os.getenv("POLYMATH_DEVASSIST_LM_LOAD_COOLDOWN_SEC", "90"))
DEVASSIST_LM_LOAD_MAX_MODELS = int(os.getenv("POLYMATH_DEVASSIST_LM_LOAD_MAX_MODELS", "2"))
POLYMATH_DEVASSIST_CODEX_LOCAL_ONLY = str(os.getenv("POLYMATH_DEVASSIST_CODEX_LOCAL_ONLY", "0")).lower() in {"1", "true", "yes", "on"}
POLYMATH_DEVASSIST_CODEX_LOCAL_PROVIDER = str(os.getenv("POLYMATH_DEVASSIST_CODEX_LOCAL_PROVIDER", "lmstudio")).strip() or "lmstudio"
POLYMATH_LMSTUDIO_AUTO_START = str(os.getenv("POLYMATH_LMSTUDIO_AUTO_START", "1")).lower() in {"1", "true", "yes", "on"}
POLYMATH_STARTUP_LMSTUDIO_AUTOCHECK = str(os.getenv("POLYMATH_STARTUP_LMSTUDIO_AUTOCHECK", "1")).lower() in {"1", "true", "yes", "on"}
POLYMATH_STARTUP_LMSTUDIO_AUTOLOAD = str(os.getenv("POLYMATH_STARTUP_LMSTUDIO_AUTOLOAD", "1")).lower() in {"1", "true", "yes", "on"}
RUNS_DIR.mkdir(parents=True, exist_ok=True)
DATASETS_DIR.mkdir(parents=True, exist_ok=True)

V34_RUN_JOBS: Dict[str, Dict[str, Any]] = {}
V34_RUN_LOCK = threading.Lock()
V34_RUN_HISTORY_LIMIT = 200
DEVASSIST_LM_LOAD_LOCK = threading.Lock()
DEVASSIST_LM_LOAD_STATE: Dict[str, Any] = {"last_attempt_ts": 0.0, "last_models": []}

app = FastAPI(title="Polymath Pro API", version="0.3.5") # Bumped for V35

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost",
        "http://localhost:3000",
        "http://127.0.0.1",
        "http://127.0.0.1:3000",
        "tauri://localhost",
        "https://tauri.localhost",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
async def startup_event():
    _load_v34_run_jobs()
    print("[INFO] Backend server starting")
    print(f"[INFO] Frontend origin allowed: http://localhost:3000")
    if POLYMATH_STARTUP_LMSTUDIO_AUTOCHECK:
        try:
            probe_before = _devassist_probe_lmstudio(timeout_sec=3)
            print(
                "[LMSTUDIO][startup] reachable="
                f"{bool(probe_before.get('reachable'))}, "
                f"loaded={len(probe_before.get('loaded_models', []) or [])}, "
                f"missing={len(probe_before.get('missing_configured', []) or [])}"
            )

            if not bool(probe_before.get("reachable")):
                if POLYMATH_LMSTUDIO_AUTO_START:
                    launch_res = _devassist_try_launch_lmstudio()
                    print(f"[LMSTUDIO][startup] launch attempted={bool(launch_res.get('attempted'))}, ok={bool(launch_res.get('ok'))}")
                    probe_before = _devassist_probe_lmstudio(timeout_sec=3)
                    print(
                        "[LMSTUDIO][startup] re-probe reachable="
                        f"{bool(probe_before.get('reachable'))}, "
                        f"loaded={len(probe_before.get('loaded_models', []) or [])}"
                    )
                else:
                    print("[LMSTUDIO][startup] auto-start disabled by POLYMATH_LMSTUDIO_AUTO_START=0")

            if POLYMATH_STARTUP_LMSTUDIO_AUTOLOAD and bool(probe_before.get("reachable")):
                missing_cfg = list(probe_before.get("missing_configured", []) or [])
                if missing_cfg:
                    load_res = _devassist_try_load_missing_lmstudio_models(dry_run=False)
                    probe_after = load_res.get("probe_after", {}) if isinstance(load_res, dict) else {}
                    print(
                        "[LMSTUDIO][startup] autoload attempted, "
                        f"ok={bool(load_res.get('ok')) if isinstance(load_res, dict) else False}, "
                        f"load_ok={int(load_res.get('load_ok_count') or 0) if isinstance(load_res, dict) else 0}, "
                        f"remaining_missing={len(probe_after.get('missing_configured', []) or []) if isinstance(probe_after, dict) else -1}"
                    )
        except Exception as e:
            print(f"[LMSTUDIO][startup] auto-check skipped: {e}")

app.include_router(snapshot_router) # [V6]

# [V7] New Modular API Router (RAG/Gates/Chat)
# [New] Investment-Grade Emergence Routers
from api.polymathpro_router import router as polymathpro_router
from api.vision_router import router as vision_router
app.include_router(polymathpro_router)
app.include_router(vision_router)

# [Legacy] Keep a single Maestro instance to preserve memory/proposals across requests
print("[DEBUG] Main: Initializing Maestro Instance...")
try:
    maestro = Maestro(project_root=BASE_DIR)
    print("[DEBUG] Main: Maestro Instance Ready!")
except Exception as e:
    print(f"[ERROR] Main: Maestro Init Failed: {e}")
    raise e

# [MVP] Initialize Daily Scheduler
scheduler = None
try:
    from polymath.daily_scheduler import init_scheduler
    scheduler = init_scheduler(maestro)
except ImportError:
    print("[WARN] Scheduler module missing")

# [MVP] Import VaultDB
try:
    from polymath.vault_db import vault
except ImportError:
    vault = None

class ChatReq(BaseModel):
    message: str
    pinned: Optional[str] = None

# [V5] Outcome Models
class OutcomeResolveReq(BaseModel):
    outcome_id: int
    result: str
    reason: str
    metrics: Optional[Dict[str, Any]] = None


class V34RunReq(BaseModel):
    slot: str = "manual"  # am / pm / manual


class EnvInstallReq(BaseModel):
    include_system_python: bool = False
    with_agent_stack: bool = False


class StartupAdvisorActionReq(BaseModel):
    action: str
    tool: Optional[str] = None


class DevAssistRecoverReq(BaseModel):
    action: str = "auto_safe"
    dry_run: bool = False
    stale_minutes: int = 20


class DevAssistSuggestReq(BaseModel):
    mode: str = "proposal_only"


class DevAssistApplyPreviewReq(BaseModel):
    proposal_id: str


class DevAssistApplyReq(BaseModel):
    proposal_id: str
    confirm: bool = False


class DevAssistRollbackReq(BaseModel):
    tx_id: Optional[str] = "last"


class DevAssistFrontendVerifyReq(BaseModel):
    mode: Optional[str] = "quick"  # quick | typecheck | build | lint
    timeout_sec: Optional[int] = 480


class DevAssistFrontendCodexFixReq(BaseModel):
    verify_mode: Optional[str] = "quick"
    timeout_sec: Optional[int] = 900
    auto_verify_after: bool = True
    issue_count: Optional[int] = None
    issues: List[Dict[str, Any]] = []
    prompt_override: Optional[str] = None
    force_local_only: Optional[bool] = None
    local_provider: Optional[str] = None


class DevAssistRunErrorCodexFixReq(BaseModel):
    timeout_sec: Optional[int] = 900
    source_label: Optional[str] = None
    failed_command: Optional[str] = None
    run_status: Optional[str] = None
    run_intent: Optional[str] = None
    error_text: Optional[str] = None
    reasoner_error: Optional[str] = None
    builder_error: Optional[str] = None


class DevAssistInvestmentCandidateBoardSaveReq(BaseModel):
    items: List[Dict[str, Any]] = []


class DevAssistInvestmentAutoJudgeRulesSaveReq(BaseModel):
    rules: Dict[str, Any] = {}
    applied_history: List[Dict[str, Any]] = []


def _safe_mtime(path: Path) -> float:
    try:
        return path.stat().st_mtime
    except Exception:
        return 0.0


def _latest_file(pattern: str) -> Optional[Path]:
    files = [Path(p) for p in glob.glob(pattern)]
    if not files:
        return None
    files.sort(key=_safe_mtime, reverse=True)
    return files[0]


def _build_latest_results_payload() -> Dict[str, Any]:
    latest_v34 = _latest_file(str(SCREEN_OUTPUT_DIR / "SuperScreener_v34_ProAI_*.xlsx"))
    latest_dd_json = _latest_file(str(SCREEN_OUTPUT_DIR / "AI_DeepDive_*.json"))
    latest_dd_html = _latest_file(str(SCREEN_OUTPUT_DIR / "AI_DeepDive_*.html"))
    latest_dd_xlsx = _latest_file(str(SCREEN_OUTPUT_DIR / "AI_DeepDive_*.xlsx"))
    latest_e2e = _latest_file(str(OUTPUTS_DIR / "e2e" / "e2e_report_*.md"))

    automl_latest = AUTOML_DIR / "latest_report.json"
    latest_automl_archived = _latest_file(str(AUTOML_DIR / "reports" / "*.json"))

    files: Dict[str, Optional[Path]] = {
        "v34_xlsx": latest_v34,
        "deepdive_json": latest_dd_json,
        "deepdive_html": latest_dd_html,
        "deepdive_xlsx": latest_dd_xlsx,
        "automl_latest": automl_latest if automl_latest.exists() else None,
        "automl_archived": latest_automl_archived,
        "e2e_report": latest_e2e,
    }

    out: Dict[str, Any] = {}
    for key, p in files.items():
        if p and p.exists():
            out[key] = {
                "name": p.name,
                "path": str(p),
                "mtime": datetime.fromtimestamp(_safe_mtime(p)).isoformat(timespec="seconds"),
            }
        else:
            out[key] = None
    return out


def _utcnow() -> datetime:
    return datetime.utcnow()


def _parse_iso_dt(value: Any) -> Optional[datetime]:
    s = str(value or "").strip()
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).replace(tzinfo=None)
    except Exception:
        return None


def _jsonl_rows(path: Path, limit: int = 2000) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    rows: List[Dict[str, Any]] = []
    try:
        with path.open("r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                if isinstance(obj, dict):
                    rows.append(obj)
    except Exception:
        return []
    return rows[-limit:]


def _module_installed(module_name: str) -> bool:
    try:
        return importlib.util.find_spec(module_name) is not None
    except Exception:
        return False


def _safe_ops_latest_metrics(days: int = 7) -> Dict[str, Any]:
    try:
        data = get_ops_latest_metrics(window_days=days, limit=3000)
        return data if isinstance(data, dict) else {"ok": False}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def _load_startup_advisor_state() -> Dict[str, Any]:
    if not STARTUP_ADVISOR_STATE_FILE.exists():
        return {"tools": {}, "actions": []}
    try:
        raw = json.loads(STARTUP_ADVISOR_STATE_FILE.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            raw.setdefault("tools", {})
            raw.setdefault("actions", [])
            return raw
    except Exception:
        pass
    return {"tools": {}, "actions": []}


def _save_startup_advisor_state(state: Dict[str, Any]) -> None:
    try:
        STARTUP_ADVISOR_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = STARTUP_ADVISOR_STATE_FILE.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(STARTUP_ADVISOR_STATE_FILE)
    except Exception as e:
        print(f"[WARN] failed to save startup advisor state: {e}")


def _startup_advisor_tool_suppressed(tool: str, state: Dict[str, Any]) -> bool:
    tools = state.get("tools", {}) if isinstance(state, dict) else {}
    row = tools.get(tool, {}) if isinstance(tools, dict) else {}
    if not isinstance(row, dict):
        return False
    if bool(row.get("muted")):
        return True
    snooze_until = _parse_iso_dt(row.get("snooze_until"))
    if snooze_until and snooze_until > _utcnow():
        return True
    return False


def _record_startup_advisor_action(action: str, tool: str, extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    state = _load_startup_advisor_state()
    tools = state.setdefault("tools", {})
    row = tools.setdefault(tool, {})
    now = _utcnow()
    if action == "snooze_today":
        row["snooze_until"] = (now + timedelta(hours=20)).isoformat(timespec="seconds")
    elif action == "snooze_7d":
        row["snooze_until"] = (now + timedelta(days=7)).isoformat(timespec="seconds")
    elif action == "mute_tool":
        row["muted"] = True
    elif action == "unmute_tool":
        row["muted"] = False
        row["snooze_until"] = None
    elif action == "dismiss_once":
        row["snooze_until"] = (now + timedelta(hours=6)).isoformat(timespec="seconds")
    state.setdefault("actions", [])
    action_row = {
        "ts": now.isoformat(timespec="seconds"),
        "tool": tool,
        "action": action,
        "extra": extra or {},
    }
    actions = state.get("actions", [])
    if isinstance(actions, list):
        actions.append(action_row)
        state["actions"] = actions[-200:]
    _save_startup_advisor_state(state)
    return state


def _collect_startup_advisor_metrics(days: int = 7) -> Dict[str, Any]:
    now = _utcnow()
    since = now - timedelta(days=days)

    with V34_RUN_LOCK:
        v34_jobs = list(V34_RUN_JOBS.values())
    v34_recent = []
    v34_failed = 0
    for j in v34_jobs:
        created = _parse_iso_dt(j.get("created_at"))
        if created and created >= since:
            v34_recent.append(j)
            if str(j.get("status") or "").lower() == "failed":
                v34_failed += 1

    trace_rows = _jsonl_rows(TRACE_EVENTS_FILE, limit=3000)
    trace_recent = []
    emergence_runs = 0
    emergence_fails = 0
    for r in trace_rows:
        ts = _parse_iso_dt(r.get("finished_at") or r.get("created_at") or r.get("ts"))
        if ts and ts >= since:
            trace_recent.append(r)
            if str(r.get("intent") or "") == "emergence":
                emergence_runs += 1
                if not bool(r.get("ok", False)):
                    emergence_fails += 1

    ragas_rows = _jsonl_rows(RAGAS_SAMPLES_FILE, limit=3000)
    ragas_recent = []
    keyword_counts = {
        "backtest": 0,
        "optimize": 0,
        "portfolio": 0,
        "drift": 0,
        "experiment": 0,
        "eval": 0,
    }
    for r in ragas_rows:
        ts = _parse_iso_dt(r.get("ts"))
        if not ts or ts < since:
            continue
        ragas_recent.append(r)
        q = str(r.get("question") or "").lower()
        if any(k in q for k in ["백테스트", "backtest", "성과검증"]):
            keyword_counts["backtest"] += 1
        if any(k in q for k in ["최적화", "optuna", "튜닝", "optimiz"]):
            keyword_counts["optimize"] += 1
        if any(k in q for k in ["리밸런싱", "비중", "포트폴리오", "allocator", "hrp", "risk parity"]):
            keyword_counts["portfolio"] += 1
        if any(k in q for k in ["드리프트", "drift", "지연", "timeout", "타임아웃"]):
            keyword_counts["drift"] += 1
        if any(k in q for k in ["실험", "experiment", "비교", "리더보드"]):
            keyword_counts["experiment"] += 1
        if any(k in q for k in ["평가", "eval", "회귀", "검증"]):
            keyword_counts["eval"] += 1

    agent_status = get_agent_stack_status(include_probes=False)
    agent_missing = list(agent_status.get("missing_modules", []) or [])
    ops_latest = _safe_ops_latest_metrics(days=days)
    ops_em = ops_latest.get("emergence", {}) if isinstance(ops_latest.get("emergence"), dict) else {}
    ops_news_stats = ops_em.get("news_count_stats", {}) if isinstance(ops_em.get("news_count_stats"), dict) else {}
    pkg_status = {
        "optuna": _module_installed("optuna"),
        "pycaret": _module_installed("pycaret"),
        "autogluon": _module_installed("autogluon"),
        "tpot": _module_installed("tpot"),
        "qdrant_client": _module_installed("qdrant_client"),
        "langgraph": _module_installed("langgraph"),
        "langfuse": _module_installed("langfuse"),
        "ragas": _module_installed("ragas"),
    }
    devassist_rows = _jsonl_rows(DEVASSIST_HISTORY_FILE, limit=3000)
    devassist_recent = []
    devassist_recover_runs = 0
    devassist_recover_action_counts: Dict[str, int] = {}
    devassist_lm_load_cooldown_blocks = 0
    devassist_lm_load_fail_events = 0
    devassist_lm_soft_recover_runs = 0
    for r in devassist_rows:
        ts = _parse_iso_dt(r.get("ts"))
        if not ts or ts < since:
            continue
        devassist_recent.append(r)
        if str(r.get("event_type") or "") != "recover":
            continue
        payload = r.get("payload") if isinstance(r.get("payload"), dict) else {}
        devassist_recover_runs += 1
        for a in (payload.get("actions") if isinstance(payload.get("actions"), list) else []):
            ak = str(a or "")
            if not ak:
                continue
            devassist_recover_action_counts[ak] = devassist_recover_action_counts.get(ak, 0) + 1
        if bool(payload.get("lm_load_cooldown_blocked")):
            devassist_lm_load_cooldown_blocks += 1
        if int(payload.get("lm_load_fail_count") or 0) > 0:
            devassist_lm_load_fail_events += 1
        if str(payload.get("action") or "") == "recover_lmstudio_soft":
            devassist_lm_soft_recover_runs += 1

    metrics = {
        "window_days": days,
        "generated_at": now.isoformat(timespec="seconds"),
        "v34_runs": len(v34_recent),
        "v34_failed_runs": v34_failed,
        "emergence_runs": emergence_runs,
        "emergence_failed_runs": emergence_fails,
        "trace_rows": len(trace_recent),
        "ragas_rows": len(ragas_recent),
        "keyword_counts": keyword_counts,
        "agent_stack_missing_modules": agent_missing,
        "agent_stack_ok": len(agent_missing) == 0,
        "backtest_reports_exist": BACKTEST_REPORT_DIR.exists() and any(BACKTEST_REPORT_DIR.glob("*.json")),
        "ops_monitor_exists": OPS_MONITOR_DIR.exists() and any(OPS_MONITOR_DIR.glob("*")),
        "eval_reports_exist": EVAL_REPORT_DIR.exists() and any(EVAL_REPORT_DIR.glob("*")),
        "experiment_ledger_exists": (BASE_DIR / "data" / "experiments").exists(),
        "portfolio_allocator_exists": (BASE_DIR / "backend" / "polymath" / "portfolio_allocator.py").exists(),
        "backtest_engine_exists": any(
            p.exists()
            for p in [
                BASE_DIR / "backend" / "polymath" / "backtest_engine.py",
                BASE_DIR / "backend" / "polymath" / "emergence" / "backtest_engine.py",
                BASE_DIR / "backend" / "scripts" / "backtest_v34.py",
            ]
        ),
        "data_quality_gate_exists": (BASE_DIR / "backend" / "polymath" / "data_quality_gate.py").exists(),
        "data_quality_gate_enabled": os.getenv("POLYMATH_DQG_ENABLE", "1").strip().lower() in {"1", "true", "yes", "on"},
        "ops_monitor_enabled": os.getenv("POLYMATH_OPS_MONITOR_ENABLE", "1").strip().lower() in {"1", "true", "yes", "on"},
        "package_status": pkg_status,
        "ops_metrics_available": bool(ops_latest.get("ok")),
        "ops_metrics": ops_latest if isinstance(ops_latest, dict) else {},
        "ops_p95_total_ms": (ops_em.get("p95_ms", {}) or {}).get("total") if isinstance(ops_em.get("p95_ms"), dict) else None,
        "ops_p95_reasoner_ms": (ops_em.get("p95_ms", {}) or {}).get("reasoner") if isinstance(ops_em.get("p95_ms"), dict) else None,
        "ops_timeout_rate": float(ops_em.get("timeout_rate") or 0.0) if isinstance(ops_em, dict) else 0.0,
        "ops_fail_rate": float(ops_em.get("fail_rate") or 0.0) if isinstance(ops_em, dict) else 0.0,
        "ops_audit_skipped_rate": float(ops_em.get("audit_skipped_rate") or 0.0) if isinstance(ops_em, dict) else 0.0,
        "ops_dqg_warning_total": int(ops_em.get("dqg_warning_total") or 0) if isinstance(ops_em, dict) else 0,
        "ops_news_drift_ratio": float(ops_news_stats.get("drift_ratio") or 0.0) if isinstance(ops_news_stats, dict) else 0.0,
        "devassist_events": len(devassist_recent),
        "devassist_recover_runs": devassist_recover_runs,
        "devassist_recover_action_counts": devassist_recover_action_counts,
        "devassist_lm_load_cooldown_blocks": devassist_lm_load_cooldown_blocks,
        "devassist_lm_load_fail_events": devassist_lm_load_fail_events,
        "devassist_lm_soft_recover_runs": devassist_lm_soft_recover_runs,
    }
    return metrics


def _startup_recommendation_candidates(metrics: Dict[str, Any]) -> List[Dict[str, Any]]:
    kw = metrics.get("keyword_counts", {}) if isinstance(metrics.get("keyword_counts"), dict) else {}
    v34_runs = int(metrics.get("v34_runs") or 0)
    emergence_runs = int(metrics.get("emergence_runs") or 0)
    emergence_failed = int(metrics.get("emergence_failed_runs") or 0)
    v34_failed = int(metrics.get("v34_failed_runs") or 0)
    agent_missing = list(metrics.get("agent_stack_missing_modules", []) or [])
    package_status = metrics.get("package_status", {}) if isinstance(metrics.get("package_status"), dict) else {}
    ops_timeout_rate = float(metrics.get("ops_timeout_rate") or 0.0)
    ops_fail_rate = float(metrics.get("ops_fail_rate") or 0.0)
    ops_p95_total_ms = metrics.get("ops_p95_total_ms")
    ops_p95_reasoner_ms = metrics.get("ops_p95_reasoner_ms")
    ops_dqg_warning_total = int(metrics.get("ops_dqg_warning_total") or 0)
    ops_news_drift_ratio = float(metrics.get("ops_news_drift_ratio") or 0.0)
    devassist_recover_runs = int(metrics.get("devassist_recover_runs") or 0)
    devassist_recover_action_counts = metrics.get("devassist_recover_action_counts", {}) if isinstance(metrics.get("devassist_recover_action_counts"), dict) else {}
    devassist_lm_load_cooldown_blocks = int(metrics.get("devassist_lm_load_cooldown_blocks") or 0)
    devassist_lm_load_fail_events = int(metrics.get("devassist_lm_load_fail_events") or 0)
    devassist_lm_soft_recover_runs = int(metrics.get("devassist_lm_soft_recover_runs") or 0)

    out: List[Dict[str, Any]] = []

    if not bool(metrics.get("data_quality_gate_enabled")):
        out.append(
            {
                "tool": "DataQualityGate",
                "priority": 97,
                "title": "오늘은 DataQualityGate를 다시 켜는 것을 권장합니다",
                "reason": "v34/창발 입력 품질 경고를 놓치면 튜닝/추론 품질 저하 원인을 추적하기 어려워집니다.",
                "evidence": [
                    f"POLYMATH_DQG_ENABLE={0}",
                    f"최근 {metrics.get('window_days', 7)}일 v34 실행 {v34_runs}회",
                    f"최근 {metrics.get('window_days', 7)}일 창발 실행 {emergence_runs}회",
                ],
                "expected_impact": "뉴스/컨텍스트 품질 경고를 debug/로그로 확인해 이상 결과 원인을 빠르게 찾을 수 있습니다.",
                "action_type": "enable_flag",
                "install_command": "backend/.env 에 `POLYMATH_DQG_ENABLE=1` 설정 후 백엔드 재시작",
            }
        )

    if (emergence_runs >= 4 and (emergence_failed >= 1 or int(kw.get("drift", 0)) >= 2)) and not bool(metrics.get("ops_monitor_enabled")):
        out.append(
            {
                "tool": "OpsMonitor",
                "priority": 96,
                "title": "오늘은 OpsMonitor를 다시 켜는 것을 권장합니다",
                "reason": "창발 지연/실패 패턴이 보이는데 운영 계측이 꺼져 있습니다.",
                "evidence": [
                    "POLYMATH_OPS_MONITOR_ENABLE=0",
                    f"최근 {metrics.get('window_days', 7)}일 창발 실행 {emergence_runs}회",
                    f"드리프트/지연 관련 요청 {int(kw.get('drift', 0))}회",
                ],
                "expected_impact": "p95 지연, timeout율, DQG 경고량을 누적 집계해 병목 원인을 구조적으로 추적할 수 있습니다.",
                "action_type": "enable_flag",
                "install_command": "backend/.env 에 `POLYMATH_OPS_MONITOR_ENABLE=1` 설정 후 백엔드 재시작",
            }
        )

    if (
        bool(metrics.get("ops_monitor_enabled"))
        and (emergence_runs >= 6 and (emergence_failed >= 1 or int(kw.get("drift", 0)) >= 2))
        and not bool(metrics.get("ops_monitor_exists"))
    ):
        out.append(
            {
                "tool": "OpsMonitor",
                "priority": 95,
                "title": "오늘은 OpsMonitor 도입을 권장합니다",
                "reason": "창발 실행/실패 패턴이 누적되어 운영 지표 수집이 먼저 필요합니다.",
                "evidence": [
                    f"최근 {metrics.get('window_days', 7)}일 창발 실행 {emergence_runs}회",
                    f"최근 {metrics.get('window_days', 7)}일 창발 실패 {emergence_failed}회",
                    f"지연/타임아웃 관련 요청 {int(kw.get('drift', 0))}회",
                ],
                "expected_impact": "타임아웃/지연 원인을 숫자로 확인하고 개선 우선순위를 빠르게 결정할 수 있습니다.",
                "action_type": "build_feature",
                "install_command": "",
            }
        )

    if (
        devassist_recover_runs >= 2
        and (
            devassist_lm_soft_recover_runs >= 1
            or int(devassist_recover_action_counts.get("load_lmstudio_models", 0)) >= 2
            or devassist_lm_load_cooldown_blocks >= 1
            or devassist_lm_load_fail_events >= 1
        )
    ):
        evidence = [
            f"최근 {metrics.get('window_days', 7)}일 Dev Assist 복구 {devassist_recover_runs}회",
            f"LM Studio 소프트 복구 {devassist_lm_soft_recover_runs}회",
            f"설정 모델 로드 시도 {int(devassist_recover_action_counts.get('load_lmstudio_models', 0))}회",
        ]
        if devassist_lm_load_cooldown_blocks:
            evidence.append(f"모델 로드 쿨다운 발생 {devassist_lm_load_cooldown_blocks}회")
        if devassist_lm_load_fail_events:
            evidence.append(f"모델 로드 실패 이벤트 {devassist_lm_load_fail_events}회")
        out.append(
            {
                "tool": "LMStudioLoadPolicy",
                "priority": 89,
                "title": "오늘은 LM Studio 모델 로드 운영을 정리하는 것이 좋습니다",
                "reason": "Dev Assist 복구에서 LM Studio 모델 로드/복구 시도가 반복되고 있습니다.",
                "evidence": evidence[:4],
                "expected_impact": "반복 복구 클릭을 줄이고 창발 실행 안정성을 높일 수 있습니다.",
                "action_type": "ops_tuning",
                "install_command": (
                    "권장 순서: 1) Dev Assist > L2 LM Studio 상태 점검 2) L2 설정 모델 로드 시도 "
                    "3) 필요시 LM Studio에서 builder/reasoner/auditor 모델 사전 로드 또는 autoload 설정 점검"
                ),
            }
        )

    if (
        v34_runs >= 6
        and (int(kw.get("backtest", 0)) + int(kw.get("optimize", 0)) >= 2)
        and not bool(metrics.get("backtest_reports_exist"))
        and not bool(metrics.get("backtest_engine_exists"))
    ):
        out.append(
            {
                "tool": "BacktestEngine",
                "priority": 90,
                "title": "오늘은 BacktestEngine 준비를 권장합니다",
                "reason": "v34 로직 사용/튜닝 흔적이 누적됐는데 성능 검증 흔적이 부족합니다.",
                "evidence": [
                    f"최근 {metrics.get('window_days', 7)}일 v34 실행 {v34_runs}회",
                    f"백테스트/최적화 관련 요청 {int(kw.get('backtest', 0)) + int(kw.get('optimize', 0))}회",
                    "백테스트 리포트 파일 없음",
                ],
                "expected_impact": "감(체감) 튜닝을 줄이고 임계값/가중치 변경 효과를 검증할 수 있습니다.",
                "action_type": "build_feature",
                "install_command": "MVP 구현 대상 (오프라인/배치): `backend/polymath/backtest_engine.py` + 리포트 저장(`backend/data/backtests/*.json`)",
            }
        )

    if emergence_runs >= 8 and not bool(metrics.get("eval_reports_exist")):
        out.append(
            {
                "tool": "AgentTrace+Eval",
                "priority": 80,
                "title": "오늘은 AgentTrace+Eval 정비를 권장합니다",
                "reason": "창발/일반 응답 품질 회귀를 추적할 데이터가 쌓이고 있습니다.",
                "evidence": [
                    f"최근 {metrics.get('window_days', 7)}일 trace rows {metrics.get('trace_rows', 0)}건",
                    f"최근 {metrics.get('window_days', 7)}일 창발 실행 {emergence_runs}회",
                    "Eval 리포트/루브릭 결과 파일 없음",
                ],
                "expected_impact": "프롬프트/로직 변경 후 품질 저하를 조기에 감지할 수 있습니다.",
                "action_type": "install_or_enable",
                "install_command": "환경 점검 > 누락 패키지 자동 설치 (자기진화 스택 ON) 후 Eval 루브릭 구성",
            }
        )

    if (
        bool(metrics.get("backtest_reports_exist"))
        and (int(kw.get("optimize", 0)) >= 2 or v34_runs >= 12)
        and not bool(package_status.get("optuna"))
    ):
        out.append(
            {
                "tool": "ModelingExperts-Optuna",
                "priority": 78,
                "title": "오늘은 Optuna 설치/준비를 권장합니다",
                "reason": "백테스트 기반이 생겼고 v34 임계값/가중치 튜닝 수요가 보입니다.",
                "evidence": [
                    f"백테스트 리포트 존재: {bool(metrics.get('backtest_reports_exist'))}",
                    f"최적화 관련 요청 {int(kw.get('optimize', 0))}회",
                    f"optuna 설치 여부: {bool(package_status.get('optuna'))}",
                ],
                "expected_impact": "v34 임계값/가중치 탐색을 수동 반복 대신 자동 실험으로 바꿀 수 있습니다.",
                "action_type": "install_package",
                "install_command": "backend Python 환경에서 `python -m pip install optuna`",
            }
        )

    if agent_missing:
        out.append(
            {
                "tool": "AgentStackOptional",
                "priority": 70,
                "title": "오늘은 자기진화 스택(옵션) 설치를 권장합니다",
                "reason": "Trace/Eval/실험 확장을 위한 옵션 모듈이 일부 누락되어 있습니다.",
                "evidence": [
                    f"누락 모듈: {', '.join(agent_missing[:5])}",
                    "환경 관리(초보자용)에서 원클릭 설치 가능",
                ],
                "expected_impact": "trace/eval/외부 관측 도구 확장 준비가 쉬워집니다.",
                "action_type": "install_package",
                "install_command": "PolymathPro > 환경 관리 > 누락 패키지 자동 설치 (자기진화 스택 ON)",
            }
        )

    if (
        v34_runs >= 10
        and (int(kw.get("experiment", 0)) >= 2 or int(kw.get("optimize", 0)) >= 3)
        and not bool(metrics.get("experiment_ledger_exists"))
        and (bool(metrics.get("backtest_reports_exist")) or bool(metrics.get("eval_reports_exist")) or bool(metrics.get("ops_monitor_exists")))
    ):
        out.append(
            {
                "tool": "ExperimentManager",
                "priority": 60,
                "title": "오늘은 ExperimentManager 준비를 권장합니다",
                "reason": "비교 실험/튜닝이 누적되고 있어 수기 비교 비용이 커질 수 있습니다.",
                "evidence": [
                    f"최근 {metrics.get('window_days', 7)}일 v34 실행 {v34_runs}회",
                    f"실험/최적화 관련 요청 {int(kw.get('experiment', 0)) + int(kw.get('optimize', 0))}회",
                    f"기반 지표 존재(backtest/eval/ops): {bool(metrics.get('backtest_reports_exist') or metrics.get('eval_reports_exist') or metrics.get('ops_monitor_exists'))}",
                ],
                "expected_impact": "실험 결과/파라미터/지표를 한 곳에서 비교할 수 있습니다.",
                "action_type": "build_feature",
                "install_command": "Shadow mode 권장: `backend/data/experiments/`에 run_id + params + metrics 메타데이터부터 저장",
            }
        )

    if (
        v34_runs >= 12
        and int(kw.get("portfolio", 0)) >= 2
        and not bool(metrics.get("portfolio_allocator_exists"))
        and bool(metrics.get("backtest_reports_exist"))
    ):
        out.append(
            {
                "tool": "PortfolioAllocator",
                "priority": 50,
                "title": "오늘은 PortfolioAllocator 검토를 권장합니다",
                "reason": "비중/리밸런싱 관심이 증가해 신호 이후 배분 레이어 필요성이 생겼습니다.",
                "evidence": [
                    f"최근 {metrics.get('window_days', 7)}일 v34 실행 {v34_runs}회",
                    f"포트폴리오/비중 관련 요청 {int(kw.get('portfolio', 0))}회",
                    f"백테스트 리포트 존재: {bool(metrics.get('backtest_reports_exist'))}",
                ],
                "expected_impact": "신호를 실제 포트폴리오 비중으로 전환할 때 제약/분산을 반영할 수 있습니다.",
                "action_type": "build_feature",
                "install_command": "신호 안정화 후 Shadow mode 도입: `fallback_stock_pack`/v34 후보 입력 -> 비중 계산 제안만 출력",
            }
        )

    if bool(metrics.get("ops_metrics_available")) and emergence_runs >= 4:
        signals = []
        if ops_timeout_rate >= 0.2:
            signals.append(f"timeout율 {round(ops_timeout_rate * 100, 1)}%")
        if ops_fail_rate >= 0.2:
            signals.append(f"실패율 {round(ops_fail_rate * 100, 1)}%")
        if isinstance(ops_p95_total_ms, (int, float)) and int(ops_p95_total_ms) >= 420000:
            signals.append(f"총 p95 {int(ops_p95_total_ms)}ms")
        if isinstance(ops_p95_reasoner_ms, (int, float)) and int(ops_p95_reasoner_ms) >= 180000:
            signals.append(f"reasoner p95 {int(ops_p95_reasoner_ms)}ms")
        if ops_dqg_warning_total >= 5:
            signals.append(f"DQG 경고 누적 {ops_dqg_warning_total}")
        if ops_news_drift_ratio >= 0.7:
            signals.append(f"뉴스 수집량 드리프트 {round(ops_news_drift_ratio, 2)}")

        if signals:
            out.append(
                {
                    "tool": "OpsReview",
                    "priority": 88,
                    "title": "오늘은 운영 안정성 점검(Ops Review)을 권장합니다",
                    "reason": "최근 실측 지표에서 병목/변동 신호가 감지되었습니다.",
                    "evidence": signals[:4],
                    "expected_impact": "무작정 모델/프롬프트를 바꾸기 전에 병목 단계와 데이터 변동을 먼저 좁힐 수 있습니다.",
                    "action_type": "open_metrics",
                    "install_command": "PolymathPro > INSPECTOR Last Run Timing + `/api/ops/metrics/latest` 확인",
                }
            )

    out.sort(key=lambda x: int(x.get("priority", 0)), reverse=True)
    return out


def _build_startup_advisor_payload() -> Dict[str, Any]:
    metrics = _collect_startup_advisor_metrics(days=7)
    state = _load_startup_advisor_state()
    candidates = _startup_recommendation_candidates(metrics)
    visible = [c for c in candidates if not _startup_advisor_tool_suppressed(str(c.get("tool", "")), state)]
    top = visible[0] if visible else None
    return {
        "ok": True,
        "generated_at": _utcnow().isoformat(timespec="seconds"),
        "recommendation": top,
        "candidates": visible[:5],
        "candidates_count": len(candidates),
        "visible_count": len(visible),
        "metrics": metrics,
        "state": {"tools": (state.get("tools", {}) if isinstance(state.get("tools"), dict) else {})},
    }


def _recent_trace_failures(days: int = 7, limit: int = 12) -> List[Dict[str, Any]]:
    since = _utcnow() - timedelta(days=days)
    rows = _jsonl_rows(TRACE_EVENTS_FILE, limit=3000)
    out: List[Dict[str, Any]] = []
    for r in reversed(rows):
        ts = _parse_iso_dt(r.get("finished_at") or r.get("created_at") or r.get("ts"))
        if ts and ts < since:
            continue
        if bool(r.get("ok", True)):
            continue
        msg = str(r.get("error") or r.get("error_message") or r.get("result_error") or "")
        intent = str(r.get("intent") or "")
        out.append(
            {
                "ts": (ts.isoformat(timespec="seconds") if ts else ""),
                "intent": intent,
                "error": msg[:500],
            }
        )
        if len(out) >= limit:
            break
    return out


def _classify_error_text(text: str) -> str:
    s = str(text or "").lower()
    if not s:
        return "unknown"
    if any(k in s for k in ["timeout", "timed out", "time out", "요청 시간 초과", "타임아웃"]):
        return "timeout"
    if any(k in s for k in ["llm", "lmstudio", "model", "connection refused", "failed to fetch", "api key"]):
        return "llm_or_model"
    if any(k in s for k in ["parse", "json", "schema", "decode", "serialization"]):
        return "parsing"
    if any(k in s for k in ["file not found", "no such file", "permission", "module not found", "importerror"]):
        return "environment"
    return "runtime"


def _recent_v34_job_incidents(days: int = 7, limit: int = 12) -> List[Dict[str, Any]]:
    since = _utcnow() - timedelta(days=days)
    with V34_RUN_LOCK:
        rows = list(V34_RUN_JOBS.values())
    rows.sort(key=lambda j: str(j.get("created_at") or ""), reverse=True)
    out: List[Dict[str, Any]] = []
    for j in rows:
        created = _parse_iso_dt(j.get("created_at"))
        if created and created < since:
            continue
        st = str(j.get("status") or "").lower()
        if st not in {"failed", "queued", "running"}:
            continue
        out.append(
            {
                "job_id": str(j.get("job_id") or ""),
                "slot": str(j.get("slot") or ""),
                "status": st,
                "created_at": str(j.get("created_at") or ""),
                "started_at": str(j.get("started_at") or ""),
                "finished_at": str(j.get("finished_at") or ""),
                "error": str(j.get("error") or "")[:500],
            }
        )
        if len(out) >= limit:
            break
    return out


def _dev_assist_levels(metrics: Dict[str, Any], ops: Dict[str, Any]) -> Dict[str, Any]:
    ops_em = ops.get("emergence", {}) if isinstance(ops.get("emergence"), dict) else {}
    pkg = metrics.get("package_status", {}) if isinstance(metrics.get("package_status"), dict) else {}
    return {
        "L1": {
            "name": "자가진단",
            "status": "on" if bool(metrics.get("ops_monitor_enabled")) and bool(metrics.get("data_quality_gate_enabled")) else "partial",
            "items": {
                "ops_monitor_enabled": bool(metrics.get("ops_monitor_enabled")),
                "dqg_enabled": bool(metrics.get("data_quality_gate_enabled")),
                "startup_advisor": True,
                "ops_metrics_available": bool(metrics.get("ops_metrics_available")),
            },
        },
        "L2": {
            "name": "제한 자가복구",
            "status": "on",
            "items": {
                "fallback_retry": True,
                "partial_result_guard": True,
                "duplicate_request_guard": True,
                "extractive_v34_linked": True,
                "stuck_v34_cleanup_endpoint": True,
            },
        },
        "L3": {
            "name": "승인형 수정제안",
            "status": "partial",
            "items": {
                "patch_suggestion_api": True,
                "auto_apply": "limited",
                "rollback": True,
                "compile_check_gate": True,
            },
        },
        "L4": {
            "name": "에스컬레이션",
            "status": "manual",
            "items": {
                "escalation_packet": True,
                "external_agent_required": True,
                "core_investment_logic_auto_change": False,
            },
        },
        "signals": {
            "timeout_rate": float(ops_em.get("timeout_rate") or 0.0),
            "fail_rate": float(ops_em.get("fail_rate") or 0.0),
            "p95_ms": (ops_em.get("p95_ms") if isinstance(ops_em.get("p95_ms"), dict) else {}),
            "optuna_installed": bool(pkg.get("optuna")),
        },
    }


def _dev_assist_findings(metrics: Dict[str, Any], ops: Dict[str, Any], advisor: Dict[str, Any], lmstudio_probe: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    ops_em = ops.get("emergence", {}) if isinstance(ops.get("emergence"), dict) else {}
    p95 = ops_em.get("p95_ms", {}) if isinstance(ops_em.get("p95_ms"), dict) else {}
    timeout_rate = float(ops_em.get("timeout_rate") or 0.0)
    fail_rate = float(ops_em.get("fail_rate") or 0.0)
    dqg_warn_total = int(ops_em.get("dqg_warning_total") or 0)
    news_stats = ops_em.get("news_count_stats", {}) if isinstance(ops_em.get("news_count_stats"), dict) else {}
    news_drift_ratio = float(news_stats.get("drift_ratio") or 0.0)

    if timeout_rate >= 0.2:
        out.append({"severity": "warn", "kind": "timeout_rate", "message": f"최근 창발 timeout율이 {round(timeout_rate*100,1)}% 입니다."})
    if fail_rate >= 0.2:
        out.append({"severity": "warn", "kind": "fail_rate", "message": f"최근 창발 실패율이 {round(fail_rate*100,1)}% 입니다."})
    if isinstance(p95.get("total"), (int, float)) and int(p95["total"]) >= 420000:
        out.append({"severity": "warn", "kind": "p95_total", "message": f"창발 total p95가 {int(p95['total'])}ms 로 높습니다."})
    if isinstance(p95.get("reasoner"), (int, float)) and int(p95["reasoner"]) >= 180000:
        out.append({"severity": "warn", "kind": "p95_reasoner", "message": f"reasoner p95가 {int(p95['reasoner'])}ms 로 높습니다."})
    if dqg_warn_total >= 5:
        out.append({"severity": "info", "kind": "dqg_warning", "message": f"DQG 경고 누적 {dqg_warn_total}건 (최근 창발 런 기준)."})
    if news_drift_ratio >= 0.7:
        out.append({"severity": "info", "kind": "news_drift", "message": f"뉴스 수집량 변동성이 큽니다 (drift_ratio={round(news_drift_ratio, 2)})."})

    probe = lmstudio_probe if isinstance(lmstudio_probe, dict) else {}
    if probe:
        if not bool(probe.get("reachable")):
            out.append({"severity": "warn", "kind": "lmstudio_unreachable", "message": "LM Studio /models endpoint가 응답하지 않습니다."})
        else:
            missing_cfg = list(probe.get("missing_configured", []) or [])
            if missing_cfg:
                out.append({"severity": "info", "kind": "lmstudio_models_missing", "message": f"LM Studio 로드 모델에 설정 모델 일부가 없습니다 ({len(missing_cfg)}개)." })

    rec = advisor.get("recommendation") if isinstance(advisor.get("recommendation"), dict) else None
    if rec and rec.get("tool"):
        out.append(
            {
                "severity": "tip",
                "kind": "startup_advisor",
                "message": f"Startup Advisor 추천: {rec.get('tool')} - {str(rec.get('reason') or '')[:120]}",
            }
        )

    if not out:
        out.append({"severity": "ok", "kind": "stable", "message": "최근 지표 기준으로 즉시 조치가 필요한 신호는 크지 않습니다."})
    return out[:8]


def _http_json_get(url: str, timeout_sec: int = 3) -> Dict[str, Any]:
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
        raw = resp.read()
        ctype = str(resp.headers.get("content-type") or "").lower()
    try:
        text = raw.decode("utf-8", errors="ignore")
    except Exception:
        text = ""
    if "json" in ctype or text.strip().startswith(("{", "[")):
        try:
            obj = json.loads(text)
            if isinstance(obj, dict):
                return obj
            return {"data": obj}
        except Exception:
            return {"raw": text[:2000]}
    return {"raw": text[:2000]}


def _swap_host_url(url: str, host: str) -> str:
    try:
        parts = urlsplit(url)
        if not parts.netloc:
            return url
        if ":" in parts.netloc:
            _, port = parts.netloc.rsplit(":", 1)
            netloc = f"{host}:{port}"
        else:
            netloc = host
        return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))
    except Exception:
        return url


def _lmstudio_models_url_candidates(base: str) -> List[str]:
    b = (base or "").rstrip("/")
    base_candidates: List[str] = []
    if not b:
        base_candidates = ["http://127.0.0.1:1234/v1", "http://localhost:1234/v1"]
    else:
        base_candidates.append(b)
        if "localhost" in b:
            base_candidates.append(_swap_host_url(b, "127.0.0.1"))
        if "127.0.0.1" in b:
            base_candidates.append(_swap_host_url(b, "localhost"))
    out: List[str] = []
    for cand in base_candidates:
        if cand.endswith("/v1"):
            out.append(f"{cand}/models")
        elif cand.endswith("/v1/"):
            out.append(f"{cand}models")
        else:
            out.append(f"{cand}/models")
            out.append(f"{cand}/v1/models")
    return list(dict.fromkeys(out))


def _devassist_try_launch_lmstudio() -> Dict[str, Any]:
    if not POLYMATH_LMSTUDIO_AUTO_START:
        return {"ok": False, "attempted": False, "message": "disabled by POLYMATH_LMSTUDIO_AUTO_START"}
    try:
        from api import polymathpro_router as _ppr  # local import to avoid hard dependency at module import time
        fn = getattr(_ppr, "_launch_lmstudio_process", None)
        if not callable(fn):
            return {"ok": False, "attempted": False, "message": "launcher function unavailable"}
        ok = bool(fn())
        return {"ok": ok, "attempted": True, "message": "launch invoked" if ok else "launch failed"}
    except Exception as e:
        return {"ok": False, "attempted": True, "message": f"launch exception: {e}"}


def _devassist_async_run(coro: Any) -> Any:
    try:
        return asyncio.run(coro)
    except RuntimeError:
        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(coro)
        finally:
            loop.close()


def _devassist_probe_lmstudio(timeout_sec: int = 3) -> Dict[str, Any]:
    try:
        s = status()
    except Exception:
        s = {}
    maestro_info = s.get("maestro", {}) if isinstance(s.get("maestro"), dict) else {}
    lm_base = str(maestro_info.get("lmstudio_base") or os.getenv("LMSTUDIO_BASE_URL", "http://127.0.0.1:1234/v1")).rstrip("/")
    configured_models = maestro_info.get("models") if isinstance(maestro_info.get("models"), dict) else {}
    out: Dict[str, Any] = {
        "ok": False,
        "lmstudio_base": lm_base,
        "models_url_tried": [],
        "loaded_models": [],
        "configured_models": configured_models,
        "reachable": False,
        "matched_configured": [],
        "missing_configured": [],
    }
    errs: List[str] = []
    for url in _lmstudio_models_url_candidates(lm_base):
        out["models_url_tried"].append(url)
        try:
            payload = _http_json_get(url, timeout_sec=timeout_sec)
            data = payload.get("data") if isinstance(payload.get("data"), list) else []
            loaded = []
            for row in data:
                if isinstance(row, dict):
                    mid = str(row.get("id") or "").strip()
                    if mid:
                        loaded.append(mid)
            out["loaded_models"] = loaded
            out["reachable"] = True
            out["ok"] = True
            break
        except urllib.error.URLError as e:
            errs.append(str(e))
        except Exception as e:
            errs.append(str(e))
    out["errors"] = errs[-3:]
    cfg_vals = [str(v) for v in configured_models.values()] if isinstance(configured_models, dict) else []
    loaded_set = set(str(x) for x in out.get("loaded_models", []))
    matched = [m for m in cfg_vals if m and m in loaded_set]
    missing = [m for m in cfg_vals if m and m not in loaded_set]
    out["matched_configured"] = matched
    out["missing_configured"] = missing
    out["configured_match_rate"] = round(len(matched) / max(1, len([m for m in cfg_vals if m])), 4) if cfg_vals else 0.0
    return out


def _devassist_try_load_missing_lmstudio_models(dry_run: bool = False) -> Dict[str, Any]:
    probe_before = _devassist_probe_lmstudio(timeout_sec=3)
    missing = [str(x) for x in (probe_before.get("missing_configured") or []) if str(x).strip()]
    targets = missing[: max(1, DEVASSIST_LM_LOAD_MAX_MODELS)]
    now_ts = time.time()
    with DEVASSIST_LM_LOAD_LOCK:
        last_ts = float(DEVASSIST_LM_LOAD_STATE.get("last_attempt_ts") or 0.0)
        last_models = [str(x) for x in (DEVASSIST_LM_LOAD_STATE.get("last_models") or [])]
        remaining = int(max(0.0, DEVASSIST_LM_LOAD_COOLDOWN_SEC - (now_ts - last_ts)))
        if targets and remaining > 0 and set(targets) == set(last_models):
            return {
                "ok": False,
                "attempted": False,
                "cooldown_blocked": True,
                "cooldown_remaining_sec": remaining,
                "targets": targets,
                "probe_before": probe_before,
                "message": "cooldown active for same target models",
            }
        if targets and not dry_run:
            DEVASSIST_LM_LOAD_STATE["last_attempt_ts"] = now_ts
            DEVASSIST_LM_LOAD_STATE["last_models"] = list(targets)

    if not targets:
        return {
            "ok": True,
            "attempted": False,
            "cooldown_blocked": False,
            "targets": [],
            "probe_before": probe_before,
            "message": "no missing configured models",
        }
    if dry_run:
        return {
            "ok": True,
            "attempted": False,
            "dry_run": True,
            "cooldown_blocked": False,
            "targets": targets,
            "probe_before": probe_before,
            "message": "dry-run: would attempt load",
        }

    try:
        from api import polymathpro_router as _ppr
    except Exception as e:
        return {
            "ok": False,
            "attempted": False,
            "targets": targets,
            "probe_before": probe_before,
            "message": f"router import failed: {e}",
        }

    ensure_fn = getattr(_ppr, "_ensure_lmstudio_available", None)
    load_fn = getattr(_ppr, "_lmstudio_load_model", None)
    list_fn = getattr(_ppr, "_lmstudio_list_loaded_models", None)
    if not callable(load_fn):
        return {
            "ok": False,
            "attempted": False,
            "targets": targets,
            "probe_before": probe_before,
            "message": "lmstudio load function unavailable",
        }

    async def _run_loads() -> Dict[str, Any]:
        ready = True
        ready_error = ""
        if callable(ensure_fn):
            try:
                ready = bool(await asyncio.wait_for(ensure_fn(), timeout=10))
            except Exception as e:
                ready = False
                ready_error = str(e)
        loads: List[Dict[str, Any]] = []
        if ready:
            for mid in targets:
                row = {"model": mid, "ok": False}
                try:
                    resp = await asyncio.wait_for(load_fn(mid), timeout=90)  # type: ignore[misc]
                    row["ok"] = True
                    if isinstance(resp, dict):
                        row["response_keys"] = list(resp.keys())[:8]
                except Exception as e:
                    row["error"] = str(e)
                loads.append(row)
        loaded_after: List[str] = []
        if callable(list_fn):
            try:
                loaded_after = list(await asyncio.wait_for(list_fn(), timeout=10))  # type: ignore[misc]
            except Exception:
                loaded_after = []
        return {"ready": ready, "ready_error": ready_error, "loads": loads, "loaded_after": loaded_after}

    try:
        run_res = _devassist_async_run(_run_loads())
    except Exception as e:
        return {
            "ok": False,
            "attempted": True,
            "targets": targets,
            "probe_before": probe_before,
            "message": f"load attempt failed: {e}",
        }

    probe_after = _devassist_probe_lmstudio(timeout_sec=3)
    loads = list(run_res.get("loads", []) or []) if isinstance(run_res, dict) else []
    ok_count = sum(1 for x in loads if isinstance(x, dict) and bool(x.get("ok")))
    return {
        "ok": bool(probe_after.get("reachable")),
        "attempted": True,
        "cooldown_blocked": False,
        "targets": targets,
        "probe_before": probe_before,
        "run": run_res,
        "probe_after": probe_after,
        "load_ok_count": ok_count,
        "load_fail_count": max(0, len(loads) - ok_count),
        "message": "load attempt finished",
    }


def _devassist_ensure_dirs() -> None:
    for p in [DEVASSIST_DIR, DEVASSIST_PROPOSALS_DIR, DEVASSIST_TX_DIR, DEVASSIST_BACKUP_DIR]:
        p.mkdir(parents=True, exist_ok=True)


def _devassist_proposal_path(proposal_id: str) -> Path:
    safe = re.sub(r"[^a-zA-Z0-9_.-]", "_", str(proposal_id or "").strip())
    return DEVASSIST_PROPOSALS_DIR / f"{safe}.json"


def _devassist_tx_path(tx_id: str) -> Path:
    safe = re.sub(r"[^a-zA-Z0-9_.-]", "_", str(tx_id or "").strip())
    return DEVASSIST_TX_DIR / f"{safe}.json"


def _devassist_append_history(event_type: str, payload: Dict[str, Any]) -> None:
    _devassist_ensure_dirs()
    _append_jsonl(
        DEVASSIST_HISTORY_FILE,
        {
            "ts": _utcnow().isoformat(timespec="seconds"),
            "event_type": str(event_type or "unknown"),
            "payload": payload if isinstance(payload, dict) else {},
        },
    )


def _devassist_save_proposal(proposal: Dict[str, Any]) -> Dict[str, Any]:
    _devassist_ensure_dirs()
    pid = str(proposal.get("proposal_id") or "").strip()
    if not pid:
        pid = f"dvp_{int(time.time()*1000)}"
        proposal["proposal_id"] = pid
    proposal.setdefault("created_at", _utcnow().isoformat(timespec="seconds"))
    p = _devassist_proposal_path(pid)
    p.write_text(json.dumps(proposal, ensure_ascii=False, indent=2), encoding="utf-8")
    _devassist_append_history("proposal_saved", {"proposal_id": pid, "title": proposal.get("title"), "scope": proposal.get("scope")})
    return proposal


def _devassist_load_proposal(proposal_id: str) -> Dict[str, Any]:
    p = _devassist_proposal_path(proposal_id)
    if not p.exists():
        raise HTTPException(status_code=404, detail=f"proposal not found: {proposal_id}")
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        raise HTTPException(status_code=500, detail=f"proposal parse failed: {proposal_id}")
    if not isinstance(obj, dict):
        raise HTTPException(status_code=500, detail=f"proposal invalid: {proposal_id}")
    return obj


def _devassist_path_from_repo_rel(repo_rel: str) -> Path:
    rel = str(repo_rel or "").replace("\\", "/").lstrip("/")
    if rel.startswith("backend/"):
        return BASE_DIR.parent / rel
    return BASE_DIR.parent / rel


def _devassist_validate_env_updates(updates: Dict[str, Any]) -> List[str]:
    errs: List[str] = []
    if not isinstance(updates, dict) or not updates:
        return ["env updates missing"]
    for k, v in updates.items():
        key = str(k or "").strip()
        if key not in DEVASSIST_ALLOWED_ENV_KEYS:
            errs.append(f"env key not allowed: {key}")
            continue
        sval = str(v).strip()
        if key == "POLYMATH_V34_LINKED_EXTRACTIVE_MAP":
            if sval not in {"0", "1"}:
                errs.append(f"{key} must be 0 or 1")
            continue
        try:
            iv = int(sval)
        except Exception:
            errs.append(f"{key} must be integer")
            continue
        if key == "POLYMATH_V34_LINKED_NEWS_CAP" and not (10 <= iv <= 120):
            errs.append(f"{key} out of range (10..120)")
        if key == "POLYMATH_V34_LINKED_QUERY_LIMIT" and not (2 <= iv <= 30):
            errs.append(f"{key} out of range (2..30)")
        if key == "POLYMATH_V34_LINKED_PER_QUERY" and not (1 <= iv <= 20):
            errs.append(f"{key} out of range (1..20)")
        if key == "REASONER_MAX_HYPOTHESES" and not (1 <= iv <= 5):
            errs.append(f"{key} out of range (1..5)")
        if key == "REASONER_TARGET_OUTPUT_CHARS" and not (800 <= iv <= 5000):
            errs.append(f"{key} out of range (800..5000)")
        if key == "REASONER_MAX_OUTPUT_CHARS" and not (1000 <= iv <= 7000):
            errs.append(f"{key} out of range (1000..7000)")
    return errs


def _devassist_apply_env_updates(target_file: Path, updates: Dict[str, Any]) -> Dict[str, Any]:
    target_file.parent.mkdir(parents=True, exist_ok=True)
    original = target_file.read_text(encoding="utf-8") if target_file.exists() else ""
    lines = original.splitlines()
    used: Dict[str, bool] = {str(k): False for k in updates.keys()}
    out_lines: List[str] = []
    for line in lines:
        replaced = False
        for key, raw_val in updates.items():
            if re.match(rf"^\s*{re.escape(str(key))}\s*=", line):
                out_lines.append(f"{key}={str(raw_val)}")
                used[str(key)] = True
                replaced = True
                break
        if not replaced:
            out_lines.append(line)
    for key, raw_val in updates.items():
        if not used.get(str(key)):
            out_lines.append(f"{key}={str(raw_val)}")
    target_file.write_text("\n".join(out_lines).rstrip() + "\n", encoding="utf-8")
    return {
        "updated_keys": [str(k) for k in updates.keys()],
        "line_count_before": len(lines),
        "line_count_after": len(out_lines),
    }


def _devassist_validate_code_patch_spec(patch_spec: Dict[str, Any]) -> List[str]:
    errs: List[str] = []
    ptype = str(patch_spec.get("type") or "")
    if ptype != "insert_after_anchor":
        return [f"code patch type not supported: {ptype}"]
    target = str(patch_spec.get("target") or "")
    if target not in DEVASSIST_ALLOWED_CODE_FILES:
        errs.append(f"code target not allowed: {target}")
    anchor = str(patch_spec.get("anchor") or "")
    insert_text = str(patch_spec.get("insert_text") or "")
    if not anchor:
        errs.append("anchor missing")
    if not insert_text:
        errs.append("insert_text missing")
    if len(insert_text) > 800:
        errs.append("insert_text too long (>800)")
    if insert_text.count("\n") > 8:
        errs.append("insert_text too many lines (>8)")
    blocked_patterns = ["os.system", "subprocess.", "eval(", "exec(", "rm -", "git reset"]
    lower = insert_text.lower()
    for pat in blocked_patterns:
        if pat.lower() in lower:
            errs.append(f"insert_text contains blocked pattern: {pat}")
    target_path = _devassist_path_from_repo_rel(target)
    if target_path.exists() and anchor:
        try:
            text = target_path.read_text(encoding="utf-8", errors="ignore")
            cnt = text.count(anchor)
            if cnt == 0:
                errs.append("anchor not found in target")
            elif cnt > 1:
                errs.append(f"anchor must be unique (found {cnt})")
            if insert_text and insert_text in text:
                errs.append("insert_text already present in target")
        except Exception as e:
            errs.append(f"target read failed: {e}")
    return errs


def _devassist_apply_insert_after_anchor(target_file: Path, anchor: str, insert_text: str) -> Dict[str, Any]:
    text = target_file.read_text(encoding="utf-8")
    idx = text.find(anchor)
    if idx < 0:
        raise ValueError("anchor not found")
    end = idx + len(anchor)
    insert_chunk = "\n" + insert_text.rstrip("\n")
    new_text = text[:end] + insert_chunk + text[end:]
    target_file.write_text(new_text, encoding="utf-8")
    return {"anchor_found": True, "inserted_chars": len(insert_text), "target": str(target_file)}


def _devassist_post_apply_validation(touched_files: List[str], env_updates: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    errors: List[str] = []
    checks: List[Dict[str, Any]] = []

    if env_updates is not None:
        env_errs = _devassist_validate_env_updates(env_updates)
        checks.append({"check": "env_updates", "ok": len(env_errs) == 0, "errors": env_errs})
        errors.extend(env_errs)

    py_files = [f for f in touched_files if str(f).endswith(".py")]
    if py_files:
        paths = [str(_devassist_path_from_repo_rel(f)) for f in py_files]
        cmd = [sys.executable, "-m", "py_compile", *paths]
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, cwd=str(BASE_DIR.parent), timeout=60)
            ok = p.returncode == 0
            checks.append({"check": "py_compile", "ok": ok, "files": py_files, "stderr": (p.stderr or "").strip()[-2000:]})
            if not ok:
                errors.append(f"py_compile failed: {(p.stderr or '').strip()[-300:]}")
        except Exception as e:
            checks.append({"check": "py_compile", "ok": False, "files": py_files, "stderr": str(e)})
            errors.append(f"py_compile exception: {e}")

    tsx_files = [f for f in touched_files if str(f).endswith((".tsx", ".ts"))]
    for rel in tsx_files:
        path = _devassist_path_from_repo_rel(rel)
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
            marker_ok = ('"use client";' in text) and ("export default function Page()" in text if rel.endswith("page.tsx") else True)
            checks.append({"check": "tsx_marker", "ok": marker_ok, "file": rel})
            if not marker_ok:
                errors.append(f"tsx marker check failed: {rel}")
        except Exception as e:
            checks.append({"check": "tsx_marker", "ok": False, "file": rel, "stderr": str(e)})
            errors.append(f"tsx read failed: {rel}: {e}")

    # Minimal runtime smoke checks for backend entrypoint changes.
    if "backend/main.py" in touched_files:
        try:
            h = health()
            ok = isinstance(h, dict) and bool(h.get("ok"))
            checks.append({"check": "runtime_health", "ok": ok})
            if not ok:
                errors.append("runtime health() failed")
        except Exception as e:
            checks.append({"check": "runtime_health", "ok": False, "stderr": str(e)})
            errors.append(f"runtime health() exception: {e}")

        try:
            st = status()
            ok = isinstance(st, dict) and bool((st.get("api") or {}).get("ok"))
            checks.append({"check": "runtime_status", "ok": ok})
            if not ok:
                errors.append("runtime status() failed")
        except Exception as e:
            checks.append({"check": "runtime_status", "ok": False, "stderr": str(e)})
            errors.append(f"runtime status() exception: {e}")

        try:
            dd = _build_dev_assist_payload(days=1)
            ok = isinstance(dd, dict) and bool(dd.get("ok"))
            checks.append({"check": "runtime_devassist_diagnose", "ok": ok})
            if not ok:
                errors.append("runtime devassist diagnose failed")
        except Exception as e:
            checks.append({"check": "runtime_devassist_diagnose", "ok": False, "stderr": str(e)})
            errors.append(f"runtime devassist diagnose exception: {e}")

    return {"ok": len(errors) == 0, "errors": errors, "checks": checks}


def _devassist_validate_proposal_for_apply(proposal: Dict[str, Any]) -> Dict[str, Any]:
    reasons: List[str] = []
    allowed = False
    scope = str(proposal.get("scope") or "")
    risk = str(proposal.get("risk") or "")
    patch_spec = proposal.get("patch_spec") if isinstance(proposal.get("patch_spec"), dict) else None
    touched = list(proposal.get("targets", []) or []) if isinstance(proposal.get("targets"), list) else []
    touched = [str(x) for x in touched]

    for t in touched:
        if t in DEVASSIST_BLOCKED_CORE_FILES:
            reasons.append(f"blocked core file: {t}")

    if scope not in {"config_env", "ui_or_logging"}:
        reasons.append(f"scope not auto-applicable in MVP: {scope}")
    if risk not in {"low", "none"}:
        reasons.append(f"risk not allowed in MVP: {risk}")
    if not patch_spec:
        reasons.append("patch_spec missing")
    elif str(patch_spec.get("type") or "") == "env_set":
        target = str(patch_spec.get("target") or "")
        if target != "backend/.env":
            reasons.append(f"env target not allowed: {target}")
        errs = _devassist_validate_env_updates(patch_spec.get("updates") if isinstance(patch_spec.get("updates"), dict) else {})
        reasons.extend(errs)
    elif str(patch_spec.get("type") or "") == "insert_after_anchor":
        reasons.extend(_devassist_validate_code_patch_spec(patch_spec))
    else:
        reasons.append(f"patch_spec.type not supported: {patch_spec.get('type')}")

    if not reasons:
        allowed = True
    return {
        "allowed": allowed,
        "reasons": reasons,
        "touched_files": touched,
        "scope": scope,
        "risk": risk,
        "proposal_id": str(proposal.get("proposal_id") or ""),
        "title": str(proposal.get("title") or ""),
    }


def _devassist_apply_proposal(proposal: Dict[str, Any]) -> Dict[str, Any]:
    preview = _devassist_validate_proposal_for_apply(proposal)
    if not preview.get("allowed"):
        raise HTTPException(status_code=400, detail={"message": "proposal blocked", "preview": preview})

    patch_spec = proposal.get("patch_spec") if isinstance(proposal.get("patch_spec"), dict) else {}
    ptype = str(patch_spec.get("type") or "")
    target_rel = str(patch_spec.get("target") or "")
    target_path = _devassist_path_from_repo_rel(target_rel)
    updates = patch_spec.get("updates") if isinstance(patch_spec.get("updates"), dict) else {}

    tx_id = f"dvatx_{int(time.time()*1000)}"
    _devassist_ensure_dirs()
    tx_backup_dir = DEVASSIST_BACKUP_DIR / tx_id
    tx_backup_dir.mkdir(parents=True, exist_ok=True)
    backup_file = tx_backup_dir / target_path.name
    pre_exists = target_path.exists()
    if pre_exists:
        backup_file.write_bytes(target_path.read_bytes())
    else:
        backup_file.write_bytes(b"")

    if ptype == "env_set":
        apply_meta = _devassist_apply_env_updates(target_path, updates)
        validation = _devassist_post_apply_validation([target_rel], env_updates=updates)
    elif ptype == "insert_after_anchor":
        apply_meta = _devassist_apply_insert_after_anchor(
            target_path,
            anchor=str(patch_spec.get("anchor") or ""),
            insert_text=str(patch_spec.get("insert_text") or ""),
        )
        validation = _devassist_post_apply_validation([target_rel], env_updates=None)
    else:
        raise HTTPException(status_code=400, detail=f"unsupported patch_spec.type: {ptype}")
    rolled_back = False

    if not validation["ok"]:
        if pre_exists:
            target_path.write_bytes(backup_file.read_bytes())
        else:
            try:
                target_path.unlink(missing_ok=True)  # type: ignore[arg-type]
            except Exception:
                pass
        rolled_back = True

    tx_row = {
        "tx_id": tx_id,
        "proposal_id": str(proposal.get("proposal_id") or ""),
        "created_at": _utcnow().isoformat(timespec="seconds"),
        "status": "rolled_back" if rolled_back else "applied",
        "scope": preview.get("scope"),
        "risk": preview.get("risk"),
        "patch_type": ptype,
        "touched_files": [target_rel],
        "backup": {
            "dir": str(tx_backup_dir),
            "files": [{"path": target_rel, "backup_name": backup_file.name, "pre_exists": pre_exists}],
        },
        "validation": validation,
        "apply_meta": apply_meta,
        "rolled_back": rolled_back,
    }
    _devassist_tx_path(tx_id).write_text(json.dumps(tx_row, ensure_ascii=False, indent=2), encoding="utf-8")
    _devassist_append_history("apply", {"tx_id": tx_id, "proposal_id": proposal.get("proposal_id"), "status": tx_row["status"]})
    return tx_row


def _devassist_load_tx(tx_id: str) -> Dict[str, Any]:
    p = _devassist_tx_path(tx_id)
    if not p.exists():
        raise HTTPException(status_code=404, detail=f"tx not found: {tx_id}")
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        raise HTTPException(status_code=500, detail=f"tx parse failed: {tx_id}")
    if not isinstance(obj, dict):
        raise HTTPException(status_code=500, detail=f"tx invalid: {tx_id}")
    return obj


def _devassist_find_last_apply_tx() -> Optional[str]:
    rows = _jsonl_rows(DEVASSIST_HISTORY_FILE, limit=500)
    for row in reversed(rows):
        if str(row.get("event_type") or "") != "apply":
            continue
        payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
        tx_id = str(payload.get("tx_id") or "")
        if tx_id:
            return tx_id
    return None


def _devassist_rollback_tx(tx_id: str) -> Dict[str, Any]:
    tx = _devassist_load_tx(tx_id)
    backup = tx.get("backup") if isinstance(tx.get("backup"), dict) else {}
    files = backup.get("files") if isinstance(backup.get("files"), list) else []
    backup_dir = Path(str(backup.get("dir") or ""))
    restored: List[Dict[str, Any]] = []
    for row in files:
        if not isinstance(row, dict):
            continue
        rel = str(row.get("path") or "")
        backup_name = str(row.get("backup_name") or "")
        pre_exists = bool(row.get("pre_exists"))
        target = _devassist_path_from_repo_rel(rel)
        src = backup_dir / backup_name
        if not src.exists():
            continue
        if pre_exists:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(src.read_bytes())
        else:
            try:
                target.unlink(missing_ok=True)  # type: ignore[arg-type]
            except Exception:
                pass
        restored.append({"path": rel, "pre_exists": pre_exists})

    tx["rolled_back"] = True
    tx["status"] = "rolled_back_manual"
    tx["rolled_back_at"] = _utcnow().isoformat(timespec="seconds")
    _devassist_tx_path(tx_id).write_text(json.dumps(tx, ensure_ascii=False, indent=2), encoding="utf-8")
    _devassist_append_history("rollback", {"tx_id": tx_id, "restored_count": len(restored)})
    return {"ok": True, "tx_id": tx_id, "restored": restored}


def _devassist_history(limit: int = 30) -> Dict[str, Any]:
    rows = _jsonl_rows(DEVASSIST_HISTORY_FILE, limit=max(10, min(200, int(limit))))
    proposal_rows = [r for r in rows if str(r.get("event_type") or "") == "proposal_saved"]
    apply_rows = [r for r in rows if str(r.get("event_type") or "") in {"apply", "rollback"}]
    return {
        "ok": True,
        "events": rows[-limit:],
        "proposal_events": proposal_rows[-10:],
        "apply_events": apply_rows[-20:],
    }


def _dev_assist_patch_suggestions(metrics: Dict[str, Any], ops: Dict[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    ops_em = ops.get("emergence", {}) if isinstance(ops.get("emergence"), dict) else {}
    p95 = ops_em.get("p95_ms", {}) if isinstance(ops_em.get("p95_ms"), dict) else {}
    timeout_rate = float(ops_em.get("timeout_rate") or 0.0)
    fail_rate = float(ops_em.get("fail_rate") or 0.0)
    dqg_warn_total = int(ops_em.get("dqg_warning_total") or 0)
    window_days = int(metrics.get("window_days") or 7)

    if (isinstance(p95.get("total"), (int, float)) and int(p95["total"]) >= 420000) or timeout_rate >= 0.2:
        out.append(
            {
                "id": "env.v34_linked.timeout_guard",
                "level": "L3",
                "title": "v34_linked 타임아웃 안전범위 재조정 (제안)",
                "why": f"최근 {window_days}일 창발 지표에서 total p95/timeout율이 높습니다.",
                "scope": "config_env",
                "risk": "low",
                "auto_apply_allowed": False,
                "targets": ["backend/.env"],
                "patch_spec": {
                    "type": "env_set",
                    "target": "backend/.env",
                    "updates": {
                        "POLYMATH_V34_LINKED_NEWS_CAP": "48",
                        "POLYMATH_V34_LINKED_QUERY_LIMIT": "10",
                        "POLYMATH_V34_LINKED_PER_QUERY": "5",
                        "POLYMATH_V34_LINKED_EXTRACTIVE_MAP": "1",
                    },
                },
                "diff_preview": (
                    "--- backend/.env (proposal)\n"
                    "+++ backend/.env (proposal)\n"
                    "+ POLYMATH_V34_LINKED_NEWS_CAP=48\n"
                    "+ POLYMATH_V34_LINKED_QUERY_LIMIT=10\n"
                    "+ POLYMATH_V34_LINKED_PER_QUERY=5\n"
                    "# keep extractive map ON for v34_linked\n"
                    "+ POLYMATH_V34_LINKED_EXTRACTIVE_MAP=1\n"
                ),
                "notes": [
                    "투자 핵심 로직이 아니라 수집량/시간예산만 조정합니다.",
                    "백엔드 재시작 후 효과를 `/api/ops/metrics/latest`로 확인하세요.",
                ],
            }
        )

    if isinstance(p95.get("reasoner"), (int, float)) and int(p95["reasoner"]) >= 180000:
        out.append(
            {
                "id": "env.reasoner.output_budget",
                "level": "L3",
                "title": "reasoner 출력 예산 축소 제안 (구조화 품질 유지)",
                "why": f"reasoner p95={int(p95['reasoner'])}ms 로 높습니다.",
                "scope": "config_env",
                "risk": "low",
                "auto_apply_allowed": False,
                "targets": ["backend/.env"],
                "patch_spec": {
                    "type": "env_set",
                    "target": "backend/.env",
                    "updates": {
                        "REASONER_MAX_HYPOTHESES": "2",
                        "REASONER_TARGET_OUTPUT_CHARS": "2200",
                        "REASONER_MAX_OUTPUT_CHARS": "3200",
                    },
                },
                "diff_preview": (
                    "--- backend/.env (proposal)\n"
                    "+++ backend/.env (proposal)\n"
                    "+ REASONER_MAX_HYPOTHESES=2\n"
                    "+ REASONER_TARGET_OUTPUT_CHARS=2200\n"
                    "+ REASONER_MAX_OUTPUT_CHARS=3200\n"
                ),
                "notes": [
                    "모델을 약하게 바꾸지 않고 출력 길이/형식만 제한하는 방향입니다.",
                ],
            }
        )

    if dqg_warn_total >= 5:
        out.append(
            {
                "id": "code.dqg.log_surface",
                "level": "L3",
                "title": "DQG 경고 가시성 강화 패치 제안 (제안형)",
                "why": f"DQG 경고 누적 {dqg_warn_total}건으로 원인 추적 비용이 커질 수 있습니다.",
                "scope": "ui_or_logging",
                "risk": "low",
                "auto_apply_allowed": False,
                "targets": ["frontend/app/chat/page.tsx", "backend/api/polymathpro_router.py"],
                "patch_spec": None,
                "diff_preview": (
                    "--- proposal\n"
                    "+++ proposal\n"
                    "+ UI INSPECTOR에 `data_quality_gate.warning_count/error_count` 표시\n"
                    "+ emergence 실패 시 log 라인에 DQG 요약 추가\n"
                ),
                "notes": [
                    "실제 코드 패치 자동적용은 아직 미구현(L3 proposal only).",
                ],
            }
        )

    if dqg_warn_total >= 1:
        out.append(
            {
                "id": "ui.dqg.warning_counts",
                "level": "L3",
                "title": "INSPECTOR에 DQG 경고/오류 카운트 표시 추가",
                "why": f"최근 DQG 경고가 감지되어({dqg_warn_total}건) UI에서 바로 보이는 편이 운영 판단에 유리합니다.",
                "scope": "ui_or_logging",
                "risk": "low",
                "auto_apply_allowed": True,
                "targets": ["frontend/app/chat/page.tsx"],
                "patch_spec": {
                    "type": "insert_after_anchor",
                    "target": "frontend/app/chat/page.tsx",
                    "anchor": '                  <div>audit skipped: {runDebug?.audit_skipped ? "YES" : "NO"}</div>',
                    "insert_text": '                  <div>dqg: warn {runDebug?.data_quality_gate?.warning_count ?? 0} / err {runDebug?.data_quality_gate?.error_count ?? 0}</div>',
                },
                "diff_preview": (
                    "--- frontend/app/chat/page.tsx (proposal)\n"
                    "+++ frontend/app/chat/page.tsx (proposal)\n"
                    "                   <div>audit skipped: {runDebug?.audit_skipped ? \"YES\" : \"NO\"}</div>\n"
                    "+                  <div>dqg: warn {runDebug?.data_quality_gate?.warning_count ?? 0} / err {runDebug?.data_quality_gate?.error_count ?? 0}</div>\n"
                ),
                "notes": [
                    "UI/로깅 계열 단일 라인 삽입 패치입니다.",
                    "MVP L3에서 anchor 기반 삽입 + marker 검증으로 승인 적용 가능",
                ],
            }
        )

    if timeout_rate >= 0.1 or fail_rate >= 0.1:
        out.append(
            {
                "id": "py.devassist.l2_recovery_summary",
                "level": "L3",
                "title": "Dev Assist L2 복구 응답에 요약 필드 추가 (Python 저위험 패치)",
                "why": "L2 복구 실행 결과를 프론트/로그에서 더 쉽게 재사용할 수 있게 응답 요약을 추가합니다.",
                "scope": "ui_or_logging",
                "risk": "low",
                "auto_apply_allowed": True,
                "targets": ["backend/main.py"],
                "patch_spec": {
                    "type": "insert_after_anchor",
                    "target": "backend/main.py",
                    "anchor": '        "diagnose": _build_dev_assist_payload(days=7),',
                    "insert_text": '        "l2_recovery_summary": {"actions": [str(x.get("action")) for x in actions_taken], "action_count": len(actions_taken)},',
                },
                "diff_preview": (
                    "--- backend/main.py (proposal)\n"
                    "+++ backend/main.py (proposal)\n"
                    '         "diagnose": _build_dev_assist_payload(days=7),\n'
                    '+        "l2_recovery_summary": {"actions": [str(x.get("action")) for x in actions_taken], "action_count": len(actions_taken)},\n'
                ),
                "notes": [
                    "백엔드 응답 필드 추가만 수행하며 기존 클라이언트 호환성을 깨지 않습니다.",
                    "승인 적용 시 `py_compile` 검증 후 실패하면 자동 롤백됩니다.",
                ],
            }
        )
        out.append(
            {
                "id": "py.devassist.apply_preview_summary",
                "level": "L3",
                "title": "Dev Assist apply_preview 응답에 요약 필드 추가 (Python 저위험 패치)",
                "why": "프론트/UI에서 preview 허용 여부와 reason 개수를 더 쉽게 재사용할 수 있게 합니다.",
                "scope": "ui_or_logging",
                "risk": "low",
                "auto_apply_allowed": True,
                "targets": ["backend/main.py"],
                "patch_spec": {
                    "type": "insert_after_anchor",
                    "target": "backend/main.py",
                    "anchor": '        "preview": preview,',
                    "insert_text": '        "preview_summary": {"allowed": bool(preview.get("allowed")), "reason_count": len(list(preview.get("reasons", []) or []))},',
                },
                "diff_preview": (
                    "--- backend/main.py (proposal)\n"
                    "+++ backend/main.py (proposal)\n"
                    '         "preview": preview,\n'
                    '+        "preview_summary": {"allowed": bool(preview.get("allowed")), "reason_count": len(list(preview.get("reasons", []) or []))},\n'
                ),
                "notes": [
                    "응답 확장만 수행하며 기존 필드는 유지됩니다.",
                    "승인 적용 시 `py_compile` + 런타임 스모크체크(backend/main.py 변경 시) 후 실패하면 자동 롤백됩니다.",
                ],
            }
        )
        out.append(
            {
                "id": "py.devassist.recover_action_log",
                "level": "L3",
                "title": "Dev Assist recover 액션 로그 추가 (Python 로깅 패치)",
                "why": "L2 복구 실행 이력을 서버 콘솔에서 빠르게 확인할 수 있게 로그 1줄을 추가합니다.",
                "scope": "ui_or_logging",
                "risk": "low",
                "auto_apply_allowed": True,
                "targets": ["backend/main.py"],
                "patch_spec": {
                    "type": "insert_after_anchor",
                    "target": "backend/main.py",
                    "anchor": '    else:\n        raise HTTPException(status_code=400, detail=f"invalid action: {action}")',
                    "insert_text": '    print(f"[DevAssist] recover action={action} dry_run={dry_run} steps={len(actions_taken)}", flush=True)',
                },
                "diff_preview": (
                    "--- backend/main.py (proposal)\n"
                    "+++ backend/main.py (proposal)\n"
                    '     else:\n'
                    '         raise HTTPException(status_code=400, detail=f"invalid action: {action}")\n'
                    '+    print(f"[DevAssist] recover action={action} dry_run={dry_run} steps={len(actions_taken)}", flush=True)\n'
                ),
                "notes": [
                    "기능 로직 변경 없이 서버 로그 가시성만 강화합니다.",
                    "중복 적용 시 preview에서 anchor/insert_text 검사로 차단됩니다.",
                ],
            }
        )

    if not out:
        out.append(
            {
                "id": "noop.stable",
                "level": "L3",
                "title": "즉시 적용할 저위험 패치 제안 없음",
                "why": "최근 지표 기준으로 수집량/시간예산 조정보다 운영 관찰이 우선입니다.",
                "scope": "none",
                "risk": "none",
                "auto_apply_allowed": False,
                "targets": [],
                "patch_spec": None,
                "diff_preview": "",
                "notes": ["다음 실패 발생 시 `Dev Assist > 진단 갱신` 후 다시 제안 생성하세요."],
            }
        )
    return out[:5]


def _cleanup_stale_v34_jobs(stale_minutes: int = 20, dry_run: bool = False) -> Dict[str, Any]:
    cutoff = _utcnow() - timedelta(minutes=max(1, int(stale_minutes or 20)))
    cleaned: List[Dict[str, Any]] = []
    with V34_RUN_LOCK:
        for job_id, job in list(V34_RUN_JOBS.items()):
            st = str(job.get("status") or "").lower()
            if st not in {"queued", "running"}:
                continue
            ts = _parse_iso_dt(job.get("started_at") or job.get("created_at"))
            if not ts or ts > cutoff:
                continue
            row = {
                "job_id": job_id,
                "status": st,
                "started_at": str(job.get("started_at") or ""),
                "created_at": str(job.get("created_at") or ""),
            }
            cleaned.append(row)
            if dry_run:
                continue
            job["status"] = "failed"
            job["finished_at"] = _utcnow().isoformat(timespec="seconds")
            job["interrupted"] = True
            job["error"] = f"devassist cleanup: stale {st} job (> {int(stale_minutes)}m)"
            V34_RUN_JOBS[job_id] = job
        if cleaned and not dry_run:
            _save_v34_run_jobs_unlocked()
    return {"count": len(cleaned), "jobs": cleaned, "dry_run": bool(dry_run), "stale_minutes": int(stale_minutes)}


def _build_dev_assist_payload(days: int = 7) -> Dict[str, Any]:
    metrics = _collect_startup_advisor_metrics(days=days)
    advisor = _build_startup_advisor_payload()
    ops = _safe_ops_latest_metrics(days=days)
    lmstudio_probe = _devassist_probe_lmstudio(timeout_sec=3)
    trace_fails = _recent_trace_failures(days=days, limit=8)
    v34_incidents = _recent_v34_job_incidents(days=days, limit=8)

    classified: Dict[str, int] = {}
    for row in trace_fails:
        k = _classify_error_text(str(row.get("error") or ""))
        classified[k] = classified.get(k, 0) + 1
    for row in v34_incidents:
        k = _classify_error_text(str(row.get("error") or ""))
        if row.get("status") in {"queued", "running"} and not row.get("error"):
            k = "stuck_job"
        classified[k] = classified.get(k, 0) + 1

    return {
        "ok": True,
        "generated_at": _utcnow().isoformat(timespec="seconds"),
        "levels": _dev_assist_levels(metrics, ops),
        "findings": _dev_assist_findings(metrics, ops, advisor, lmstudio_probe=lmstudio_probe),
        "error_class_counts": classified,
        "recent_trace_failures": trace_fails,
        "recent_v34_incidents": v34_incidents,
        "safe_actions": [
            {"action": "auto_safe", "label": "안전 복구(자동)", "description": "stale v34 job 정리 + 진단 재생성"},
            {"action": "cleanup_stale_v34", "label": "stuck v34 정리", "description": "오래된 queued/running v34 job만 실패로 정리"},
            {"action": "probe_lmstudio", "label": "LM Studio 상태 점검", "description": "LM Studio /models 응답 및 로드 모델 확인"},
            {"action": "recover_lmstudio_soft", "label": "LM Studio 소프트 재시도", "description": "실행 시도 후 /models 재확인 (강제 종료/재시작 아님)"},
            {"action": "load_lmstudio_models", "label": "설정 모델 로드 시도", "description": "누락된 configured 모델을 제한 개수만큼 로드 시도 (쿨다운 적용)"},
        ],
        "l3_suggestions": _dev_assist_patch_suggestions(metrics, ops),
        "startup_advisor": {
            "recommendation": advisor.get("recommendation"),
            "candidates": advisor.get("candidates", []),
        },
        "ops_metrics": ops,
        "lmstudio_probe": lmstudio_probe,
    }


def _normalize_dev_assist_escalation_mode(mode: Optional[str]) -> str:
    raw = str(mode or "").strip().lower()
    if raw in {"analyze", "analysis", "diagnose"}:
        return "analyze"
    if raw in {"propose_fix", "propose", "suggest_fix", "patch_plan"}:
        return "propose_fix"
    if raw in {"fix_and_verify", "apply_and_verify", "fix", "verify"}:
        return "fix_and_verify"
    return "analyze"


def _clean_escalation_ctx_text(value: Optional[str], max_len: int = 240) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    if len(text) <= max_len:
        return text
    return text[: max(1, max_len - 3)].rstrip() + "..."


def _build_dev_assist_escalation_request_context(
    failed_command: Optional[str] = None,
    source_label: Optional[str] = None,
    proposal_id: Optional[str] = None,
    preview_status: Optional[str] = None,
    apply_status: Optional[str] = None,
    repair_cycle_id: Optional[str] = None,
) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    fc = _clean_escalation_ctx_text(failed_command, 500)
    sl = _clean_escalation_ctx_text(source_label, 120)
    pid = _clean_escalation_ctx_text(proposal_id, 120)
    pstat = _clean_escalation_ctx_text(preview_status, 32).upper()
    astat = _clean_escalation_ctx_text(apply_status, 32).upper()
    cycle = _clean_escalation_ctx_text(repair_cycle_id, 64)
    if fc:
        out["failed_command"] = fc
    if sl:
        out["source_label"] = sl
    if pid:
        out["proposal_id"] = pid
    if pstat:
        out["preview_status"] = pstat
    if astat:
        out["apply_status"] = astat
    if cycle:
        out["repair_cycle_id"] = cycle
    return out


def _build_dev_assist_escalation_selected_proposal_context(proposal_id: Optional[str]) -> Dict[str, Any]:
    pid = str(proposal_id or "").strip()
    if not pid:
        return {}
    try:
        proposal = _devassist_load_proposal(pid)
    except HTTPException as e:
        return {
            "proposal_id": pid,
            "load_error": str(e.detail),
        }
    except Exception as e:
        return {
            "proposal_id": pid,
            "load_error": str(e),
        }

    preview = _devassist_validate_proposal_for_apply(proposal)
    diff_preview = str(proposal.get("diff_preview") or "")
    diff_lines = [line.rstrip("\n") for line in diff_preview.splitlines()[:24]]
    why = _clean_escalation_ctx_text(str(proposal.get("why") or ""), 280)
    out: Dict[str, Any] = {
        "proposal_id": str(proposal.get("proposal_id") or pid),
        "title": _clean_escalation_ctx_text(str(proposal.get("title") or ""), 180),
        "scope": str(proposal.get("scope") or ""),
        "risk": str(proposal.get("risk") or ""),
        "targets": [str(x) for x in list(proposal.get("targets", []) or [])][:8],
        "why": why,
        "preview": {
            "allowed": bool(preview.get("allowed")),
            "reasons": [str(x) for x in list(preview.get("reasons", []) or [])][:8],
            "touched_files": [str(x) for x in list(preview.get("touched_files", []) or [])][:8],
        },
        "diff_preview_excerpt": "\n".join(diff_lines).strip(),
        "diff_preview_line_count": len(diff_preview.splitlines()) if diff_preview else 0,
    }
    patch_spec = proposal.get("patch_spec") if isinstance(proposal.get("patch_spec"), dict) else None
    if patch_spec:
        out["patch_spec_summary"] = {
            "type": str(patch_spec.get("type") or ""),
            "target": str(patch_spec.get("target") or ""),
            "anchor": _clean_escalation_ctx_text(str(patch_spec.get("anchor") or ""), 160),
        }
    return out


def _build_dev_assist_escalation_failure_digest(diag: Dict[str, Any]) -> Dict[str, Any]:
    trace_rows = list(diag.get("recent_trace_failures", []) or []) if isinstance(diag.get("recent_trace_failures"), list) else []
    v34_rows = list(diag.get("recent_v34_incidents", []) or []) if isinstance(diag.get("recent_v34_incidents"), list) else []
    top_trace = trace_rows[0] if trace_rows and isinstance(trace_rows[0], dict) else {}
    top_v34 = v34_rows[0] if v34_rows and isinstance(v34_rows[0], dict) else {}
    return {
        "trace_count": len(trace_rows),
        "v34_incident_count": len(v34_rows),
        "top_trace": {
            "ts": str(top_trace.get("ts") or top_trace.get("created_at") or ""),
            "error": _clean_escalation_ctx_text(str(top_trace.get("error") or top_trace.get("message") or ""), 240),
            "route": _clean_escalation_ctx_text(str(top_trace.get("route") or top_trace.get("path") or ""), 120),
            "mode": _clean_escalation_ctx_text(str(top_trace.get("mode") or ""), 80),
        },
        "top_v34": {
            "job_id": _clean_escalation_ctx_text(str(top_v34.get("job_id") or ""), 120),
            "status": _clean_escalation_ctx_text(str(top_v34.get("status") or ""), 32),
            "error": _clean_escalation_ctx_text(str(top_v34.get("error") or ""), 240),
        },
    }


def _build_dev_assist_escalation_packet(
    days: int = 7,
    mode: Optional[str] = None,
    request_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    mode_norm = _normalize_dev_assist_escalation_mode(mode)
    diag = _build_dev_assist_payload(days=days)
    ops = diag.get("ops_metrics", {}) if isinstance(diag.get("ops_metrics"), dict) else {}
    ops_em = ops.get("emergence", {}) if isinstance(ops.get("emergence"), dict) else {}
    ctx = request_context if isinstance(request_context, dict) else {}
    selected_proposal = _build_dev_assist_escalation_selected_proposal_context(ctx.get("proposal_id"))
    failure_digest = _build_dev_assist_escalation_failure_digest(diag)
    mode_guidance = {
        "analyze": {
            "title": "원인 분석 전용",
            "goal": "재현 조건/직접 원인/우회 경로를 분리해 설명하고, 코드 수정 필요 여부를 판단",
            "expected_output": [
                "원인 가설 우선순위 (런타임/환경 vs 코드)",
                "근거 로그/지표/실패 패턴 요약",
                "권장 다음 단계 (수정 없이 가능한 조치 포함)",
            ],
            "verification": "수정은 하지 않고 재현/관측 확인 절차를 제시",
        },
        "propose_fix": {
            "title": "수정 제안 중심",
            "goal": "회귀 위험을 낮추는 수정안(패치 후보)을 제안하고 적용 전 검증 계획까지 작성",
            "expected_output": [
                "수정 후보 1~3개와 트레이드오프",
                "영향 파일/리스크/롤백 포인트",
                "적용 전후 검증 체크리스트",
            ],
            "verification": "코드 변경 전 제안/검증 계획 중심",
        },
        "fix_and_verify": {
            "title": "수정 + 검증",
            "goal": "필요 최소 수정을 적용하고 재현 시나리오 기준으로 검증 결과를 남김",
            "expected_output": [
                "적용한 수정 요약 (파일/핵심 변경점)",
                "검증 결과 PASS/FAIL 및 잔여 리스크",
                "추가 후속 조치 (필요 시)",
            ],
            "verification": "가능한 범위에서 로컬 검증 또는 대체 검증 결과 포함",
        },
    }.get(mode_norm, {})
    return {
        "ok": True,
        "generated_at": _utcnow().isoformat(timespec="seconds"),
        "purpose": "L4 escalation packet (manual / external high-capability agent)",
        "escalation_mode": mode_norm,
        "summary": {
            "findings": diag.get("findings", []),
            "error_class_counts": diag.get("error_class_counts", {}),
            "ops_emergence": {
                "runs": ops_em.get("runs"),
                "fail_rate": ops_em.get("fail_rate"),
                "timeout_rate": ops_em.get("timeout_rate"),
                "p95_ms": ops_em.get("p95_ms"),
            },
            "startup_recommendation": (diag.get("startup_advisor", {}) or {}).get("recommendation"),
        },
        "recent_failures": {
            "trace": diag.get("recent_trace_failures", []),
            "v34_jobs": diag.get("recent_v34_incidents", []),
        },
        "failure_digest": failure_digest,
        "latest_files": _build_latest_results_payload(),
        "request_context": ctx,
        "selected_proposal_context": selected_proposal,
        "notes": [
            "투자 핵심 로직(risk_on/off, BUY/WATCH/HEDGE, Top Pick 기준) 자동변경 금지",
            "먼저 L1/L2 조치 후에도 재현될 때만 구조 수정으로 escalate 권장",
        ],
        "codex_tasking": {
            "mode": mode_norm,
            "title": mode_guidance.get("title"),
            "goal": mode_guidance.get("goal"),
            "expected_output": mode_guidance.get("expected_output", []),
            "verification_expectation": mode_guidance.get("verification"),
            "constraints": [
                "투자 의사결정 핵심 로직 자동변경 금지 (risk regime / BUY-WATCH-HEDGE / Top Pick 기준)",
                "런타임/환경 문제(LM Studio, 모델 로드, 포트/연결)와 코드 결함을 먼저 분리",
                "회귀 위험이 큰 대규모 리팩터링보다 최소 수정 우선",
            ],
        },
    }


def _resolve_open_kind(kind: str) -> Optional[Path]:
    latest = _build_latest_results_payload()
    obj = latest.get(kind)
    if not isinstance(obj, dict):
        return None
    p = Path(obj.get("path", ""))
    if not p.exists():
        return None
    return p


def _v34_job_sort_key(job: Dict[str, Any]) -> str:
    return str(job.get("created_at") or "")


def _trim_v34_jobs_unlocked() -> None:
    if len(V34_RUN_JOBS) <= V34_RUN_HISTORY_LIMIT:
        return
    ordered = sorted(V34_RUN_JOBS.values(), key=_v34_job_sort_key, reverse=True)
    keep_ids = {str(j.get("job_id")) for j in ordered[:V34_RUN_HISTORY_LIMIT] if j.get("job_id")}
    for job_id in list(V34_RUN_JOBS.keys()):
        if job_id not in keep_ids:
            del V34_RUN_JOBS[job_id]


def _save_v34_run_jobs_unlocked() -> None:
    try:
        V34_RUN_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        _trim_v34_jobs_unlocked()
        ordered = sorted(V34_RUN_JOBS.values(), key=_v34_job_sort_key, reverse=True)
        payload = {
            "updated_at": datetime.now().isoformat(timespec="seconds"),
            "jobs": ordered,
        }
        tmp_path = V34_RUN_STATE_FILE.with_suffix(".json.tmp")
        tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp_path.replace(V34_RUN_STATE_FILE)
    except Exception as e:
        print(f"[WARN] failed to persist v34 run jobs: {e}")


def _load_v34_run_jobs() -> None:
    if not V34_RUN_STATE_FILE.exists():
        return
    try:
        raw = json.loads(V34_RUN_STATE_FILE.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"[WARN] failed to load v34 run jobs: {e}")
        return

    loaded: Dict[str, Dict[str, Any]] = {}
    jobs_obj = raw.get("jobs") if isinstance(raw, dict) else None
    if isinstance(jobs_obj, list):
        for row in jobs_obj:
            if not isinstance(row, dict):
                continue
            jid = str(row.get("job_id") or "").strip()
            if jid:
                loaded[jid] = row
    elif isinstance(raw, dict):
        # Backward compatibility: allow legacy dict payload.
        for jid, row in raw.items():
            if isinstance(row, dict):
                row = dict(row)
                row.setdefault("job_id", str(jid))
                loaded[str(jid)] = row

    recovered = 0
    now_ts = datetime.now().isoformat(timespec="seconds")
    for job in loaded.values():
        if str(job.get("status", "")).lower() in {"queued", "running"}:
            job["status"] = "failed"
            job["finished_at"] = now_ts
            job["interrupted"] = True
            job["error"] = "interrupted: backend restarted before completion"
            recovered += 1

    with V34_RUN_LOCK:
        V34_RUN_JOBS.clear()
        V34_RUN_JOBS.update(loaded)
        _save_v34_run_jobs_unlocked()

    print(f"[INFO] loaded persisted v34 jobs: {len(loaded)} (recovered={recovered})")


def _run_v34_job(job_id: str, slot: str) -> None:
    with V34_RUN_LOCK:
        job = V34_RUN_JOBS.get(job_id, {})
        job.update({"status": "running", "started_at": datetime.now().isoformat(timespec="seconds")})
        V34_RUN_JOBS[job_id] = job
        _save_v34_run_jobs_unlocked()

    try:
        from polymath.screener.engine import ScreenerEngine
        from polymath.research.v34_ingest import ingest_latest as v34_ingest_latest

        engine = ScreenerEngine()
        run_ok = bool(engine.run())
        run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        ingest_info = None
        try:
            ingest_info = v34_ingest_latest(run_id=run_id)
        except Exception as ingest_error:
            print(f"[WARN] v34 ingest failed: {ingest_error}")

        with V34_RUN_LOCK:
            V34_RUN_JOBS[job_id].update(
                {
                    "status": "completed" if run_ok else "failed",
                    "finished_at": datetime.now().isoformat(timespec="seconds"),
                    "slot": slot,
                    "run_ok": run_ok,
                    "ingest": ingest_info,
                    "latest_results": _build_latest_results_payload(),
                }
            )
            _save_v34_run_jobs_unlocked()
    except Exception as e:
        with V34_RUN_LOCK:
            V34_RUN_JOBS[job_id].update(
                {
                    "status": "failed",
                    "finished_at": datetime.now().isoformat(timespec="seconds"),
                    "slot": slot,
                    "error": str(e),
                }
            )
            _save_v34_run_jobs_unlocked()


def _compact_v34_job_summary(job: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not isinstance(job, dict):
        return None
    latest_results = job.get("latest_results") if isinstance(job.get("latest_results"), dict) else {}
    latest_v34 = latest_results.get("v34_xlsx") if isinstance(latest_results, dict) else None
    latest_v34_name = str((latest_v34 or {}).get("name") or "") if isinstance(latest_v34, dict) else ""
    latest_v34_mtime = str((latest_v34 or {}).get("mtime") or "") if isinstance(latest_v34, dict) else ""
    out: Dict[str, Any] = {
        "job_id": str(job.get("job_id") or ""),
        "status": str(job.get("status") or ""),
        "slot": str(job.get("slot") or ""),
        "created_at": str(job.get("created_at") or ""),
        "started_at": str(job.get("started_at") or ""),
        "finished_at": str(job.get("finished_at") or ""),
        "run_ok": bool(job.get("run_ok")) if "run_ok" in job else None,
        "interrupted": bool(job.get("interrupted")) if "interrupted" in job else False,
        "error": str(job.get("error") or "")[:500],
        "latest_v34_file": latest_v34_name,
        "latest_v34_mtime": latest_v34_mtime,
    }
    return out


def _build_v34_run_status_summary(jobs: List[Dict[str, Any]]) -> Dict[str, Any]:
    ordered = sorted(
        [j for j in jobs if isinstance(j, dict)],
        key=lambda x: str(x.get("created_at") or ""),
        reverse=True,
    )
    latest = ordered[0] if ordered else None
    active = next((j for j in ordered if str(j.get("status") or "").lower() in {"queued", "running"}), None)
    latest_terminal = next((j for j in ordered if str(j.get("status") or "").lower() in {"completed", "failed"}), None)
    latest_success = next((j for j in ordered if str(j.get("status") or "").lower() == "completed"), None)
    latest_failure = next((j for j in ordered if str(j.get("status") or "").lower() == "failed"), None)
    latest_results = _build_latest_results_payload()
    return {
        "latest": _compact_v34_job_summary(latest),
        "active": _compact_v34_job_summary(active),
        "latest_terminal": _compact_v34_job_summary(latest_terminal),
        "latest_success": _compact_v34_job_summary(latest_success),
        "latest_failure": _compact_v34_job_summary(latest_failure),
        "latest_result_file": latest_results.get("v34_xlsx") if isinstance(latest_results, dict) else None,
    }


def _build_knowledge_storage_audit() -> Dict[str, Any]:
    generated_at = datetime.utcnow().isoformat(timespec="seconds")
    warnings: List[str] = []
    checks: Dict[str, Any] = {}

    maestro_status: Dict[str, Any] = {}
    try:
        maestro_status = maestro.get_status() if hasattr(maestro, "get_status") else {}
    except Exception as e:
        warnings.append(f"maestro_status_error:{e}")
        maestro_status = {}

    prisms_path = BASE_DIR / "dna" / "prisms.json"
    prisms_exists = prisms_path.exists()
    prisms_parse_ok = False
    prisms_obj: Dict[str, Any] = {}
    if prisms_exists:
        try:
            raw = json.loads(prisms_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                prisms_obj = raw
                prisms_parse_ok = True
            else:
                warnings.append("prisms.json_not_object")
        except Exception as e:
            warnings.append(f"prisms.json_parse_error:{e}")
    else:
        warnings.append("prisms.json_missing")
    prism_lenses = prisms_obj.get("lenses") if isinstance(prisms_obj, dict) else None
    lens_count = len(prism_lenses) if isinstance(prism_lenses, list) else 0
    if lens_count <= 0:
        warnings.append("lenses_empty")
    checks["lenses"] = {
        "file_exists": prisms_exists,
        "parse_ok": prisms_parse_ok,
        "file_path": str(prisms_path),
        "configured_count": lens_count,
        "sample": [
            {
                "id": str(x.get("id") or ""),
                "name": str(x.get("name") or ""),
            }
            for x in (prism_lenses[:5] if isinstance(prism_lenses, list) else [])
            if isinstance(x, dict)
        ],
        "maestro_lenses_count": int(maestro_status.get("lenses_count") or 0),
    }

    memory_obj = getattr(maestro, "memory", None)
    memory_dir = (BASE_DIR / "vault" / "memory").resolve()
    long_term_file = memory_dir / "long_term_memory.json"
    facts_file = memory_dir / "extracted_facts.json"
    dataset_idx_file = memory_dir / "datasets_index.json"

    def _safe_json_read(path: Path) -> Any:
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None

    lt_obj = _safe_json_read(long_term_file)
    facts_obj = _safe_json_read(facts_file)
    ds_obj = _safe_json_read(dataset_idx_file)
    dialogue_count = len(lt_obj.get("dialogues", [])) if isinstance(lt_obj, dict) and isinstance(lt_obj.get("dialogues"), list) else 0
    facts_count = len(facts_obj) if isinstance(facts_obj, dict) else 0
    dataset_index_count = len(ds_obj) if isinstance(ds_obj, dict) else 0
    if dialogue_count <= 0:
        warnings.append("memory_dialogues_empty")
    if facts_file.exists() and facts_count == 0:
        warnings.append("memory_facts_file_empty")
    checks["memory_palace"] = {
        "available": bool(maestro_status.get("memory_available")),
        "storage_dir": str(memory_dir),
        "dialogues_file_exists": long_term_file.exists(),
        "dialogues_count": dialogue_count,
        "facts_file_exists": facts_file.exists(),
        "facts_count": facts_count,
        "dataset_index_file_exists": dataset_idx_file.exists(),
        "dataset_index_count": dataset_index_count,
        "sample_fact_keys": list(facts_obj.keys())[:8] if isinstance(facts_obj, dict) else [],
    }
    try:
        if memory_obj and hasattr(memory_obj, "get_relevant_context"):
            q = "반도체 금리 원자재 정책 리스크"
            hit = str(memory_obj.get_relevant_context(q) or "")
            checks["memory_retrieval_smoke"] = {
                "query": q,
                "hit_length": len(hit),
                "hit_excerpt": hit[:300],
            }
            # Empty hit on a single smoke query is not a reliable failure signal.
            # Surface the smoke payload for inspection, but don't mark storage as warning by itself.
    except Exception as e:
        checks["memory_retrieval_smoke"] = {"error": str(e)}
        warnings.append(f"memory_retrieval_error:{e}")

    vault_info: Dict[str, Any] = {
        "ready": bool(vault),
        "db_path": "",
        "db_exists": False,
        "table_counts": {},
        "latest_v34_snapshot_present": False,
        "recent_news_48h": 0,
        "recent_outcomes": 0,
        "memory_facts_rows": 0,
        "sample_memory_facts": [],
    }
    if vault:
        try:
            db_path = getattr(vault, "db_path", "")
            vault_info["db_path"] = str(db_path)
            vault_info["db_exists"] = bool(db_path and Path(db_path).exists())
            table_counts: Dict[str, int] = {}
            if hasattr(vault, "_get_conn"):
                with vault._get_conn() as conn:  # type: ignore[attr-defined]
                    for t in ["memory_facts", "chat_turns", "news_items", "v34_snapshots", "outcomes", "evidence_bundles"]:
                        try:
                            row = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()
                            table_counts[t] = int(row[0] if row else 0)
                        except Exception:
                            table_counts[t] = -1
            vault_info["table_counts"] = table_counts
            vault_info["memory_facts_rows"] = int(table_counts.get("memory_facts", 0)) if table_counts else 0
            try:
                mf = vault.list_memory_facts(limit=5) if hasattr(vault, "list_memory_facts") else []
                vault_info["sample_memory_facts"] = [
                    {"key": str(x.get("key") or ""), "updated_at": str(x.get("updated_at") or "")}
                    for x in (mf or [])
                    if isinstance(x, dict)
                ][:5]
            except Exception:
                pass
            try:
                rn = vault.get_recent_news(scopes=[], limit=20, max_age_hours=48) if hasattr(vault, "get_recent_news") else []
                vault_info["recent_news_48h"] = len(rn or [])
                vault_info["sample_news_titles"] = [str(x.get("title") or "") for x in (rn or []) if isinstance(x, dict)][:3]
            except Exception:
                pass
            try:
                ro = vault.get_recent_outcomes(limit=10) if hasattr(vault, "get_recent_outcomes") else []
                vault_info["recent_outcomes"] = len(ro or [])
            except Exception:
                pass
            try:
                latest_v34_snap = vault.get_latest_v34_snapshot() if hasattr(vault, "get_latest_v34_snapshot") else None
                vault_info["latest_v34_snapshot_present"] = isinstance(latest_v34_snap, dict) and len(latest_v34_snap) > 0
            except Exception:
                pass
            if not bool(vault_info.get("latest_v34_snapshot_present")):
                warnings.append("vault_latest_v34_snapshot_missing")
        except Exception as e:
            warnings.append(f"vault_audit_error:{e}")
            vault_info["error"] = str(e)
    else:
        warnings.append("vault_not_ready")
    checks["vault"] = vault_info

    severity = "ok"
    if any(w in {"lenses_empty", "prisms.json_missing"} for w in warnings):
        severity = "warn"
    if any("error" in w for w in warnings if isinstance(w, str)):
        severity = "warn" if severity == "ok" else severity

    return {
        "ok": True,
        "status": severity,
        "generated_at": generated_at,
        "summary": {
            "warning_count": len(warnings),
            "warnings": warnings[:30],
            "lenses_count": checks.get("lenses", {}).get("configured_count", 0),
            "memory_dialogues_count": checks.get("memory_palace", {}).get("dialogues_count", 0),
            "memory_facts_count": checks.get("memory_palace", {}).get("facts_count", 0),
            "dataset_index_count": checks.get("memory_palace", {}).get("dataset_index_count", 0),
            "vault_news_48h": checks.get("vault", {}).get("recent_news_48h", 0),
            "vault_v34_snapshots": (checks.get("vault", {}).get("table_counts", {}) or {}).get("v34_snapshots", 0),
            "vault_outcomes": (checks.get("vault", {}).get("table_counts", {}) or {}).get("outcomes", 0),
        },
        "checks": checks,
    }


def _normalize_investment_candidate_board_items(items: Any) -> List[Dict[str, Any]]:
    if not isinstance(items, list):
        return []
    allowed_market = {"KR", "US", "OTHER"}
    allowed_source = {"discovery", "execution", "verification", "manual"}
    allowed_status = {"discovered", "verifying", "verified", "execution_ready", "watch", "rejected"}
    out: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()

    def _safe_pos_float(v: Any, max_value: float = 1e15) -> Optional[float]:
        try:
            f = float(v)
        except Exception:
            return None
        if not (f == f):  # NaN
            return None
        if f <= 0 or f > max_value:
            return None
        return round(f, 8)

    def _safe_pos_int(v: Any, max_value: int = 10**15) -> Optional[int]:
        try:
            n = int(v)
        except Exception:
            return None
        if n <= 0 or n > max_value:
            return None
        return n

    for raw in items[:200]:
        if not isinstance(raw, dict):
            continue
        ticker = str(raw.get("ticker") or "").strip().upper()
        if not ticker:
            continue
        row_id = str(raw.get("id") or f"cand_{ticker}_{int(time.time()*1000)}").strip()[:120]
        if not row_id or row_id in seen_ids:
            continue
        seen_ids.add(row_id)
        market = str(raw.get("market") or "OTHER").strip().upper()
        if market not in allowed_market:
            market = "OTHER"
        source_mode = str(raw.get("sourceMode") or "manual").strip()
        if source_mode not in allowed_source:
            source_mode = "manual"
        status = str(raw.get("status") or "discovered").strip()
        if status not in allowed_status:
            status = "discovered"
        created_at = int(raw.get("createdAt") or int(time.time() * 1000))
        updated_at = int(raw.get("updatedAt") or created_at)
        row: Dict[str, Any] = {
            "id": row_id,
            "ticker": ticker[:32],
            "market": market,
            "thesis": str(raw.get("thesis") or "")[:1000],
            "sourceMode": source_mode,
            "status": status,
            "createdAt": created_at,
            "updatedAt": updated_at,
            "notes": str(raw.get("notes") or "")[:1000],
        }
        for field in ("entryPrice", "lastPrice", "peakPrice", "troughPrice"):
            val = _safe_pos_float(raw.get(field))
            if val is not None:
                row[field] = val
        perf_updated_at = _safe_pos_int(raw.get("performanceUpdatedAt"))
        if perf_updated_at is not None:
            row["performanceUpdatedAt"] = perf_updated_at
        out.append(row)
    return out


def _load_investment_candidate_board() -> Dict[str, Any]:
    if not INVESTMENT_CANDIDATE_BOARD_FILE.exists():
        return {
            "ok": True,
            "status": "empty",
            "generated_at": datetime.utcnow().isoformat(timespec="seconds"),
            "updated_at": "",
            "count": 0,
            "items": [],
        }
    try:
        raw = json.loads(INVESTMENT_CANDIDATE_BOARD_FILE.read_text(encoding="utf-8"))
        items = _normalize_investment_candidate_board_items((raw or {}).get("items") if isinstance(raw, dict) else raw)
        return {
            "ok": True,
            "status": "ok",
            "generated_at": datetime.utcnow().isoformat(timespec="seconds"),
            "updated_at": str((raw or {}).get("updated_at") or "") if isinstance(raw, dict) else "",
            "count": len(items),
            "items": items,
        }
    except Exception as e:
        return {
            "ok": False,
            "status": "fail",
            "generated_at": datetime.utcnow().isoformat(timespec="seconds"),
            "message": f"candidate board load failed: {e}",
            "count": 0,
            "items": [],
        }


def _investment_candidate_board_metrics(items: Any) -> Dict[str, Any]:
    rows = _normalize_investment_candidate_board_items(items)
    status_counts: Dict[str, int] = {
        "discovered": 0,
        "verifying": 0,
        "verified": 0,
        "execution_ready": 0,
        "watch": 0,
        "rejected": 0,
    }
    tracked_count = 0
    return_count = 0
    avg_return_sum = 0.0
    avg_mdd_sum = 0.0
    mdd_count = 0
    best_return: Optional[float] = None
    worst_return: Optional[float] = None
    worst_mdd: Optional[float] = None
    note_prefix_counts: Dict[str, int] = {"verify": 0, "exec": 0, "risk": 0, "invalid": 0, "check": 0, "auto": 0}

    def _note_prefixes(note_text: Any) -> set[str]:
        out: set[str] = set()
        text = str(note_text or "")
        for line in text.splitlines():
            m = re.match(r"^\s*([a-z_]+)\s*:", line.strip(), flags=re.IGNORECASE)
            if not m:
                continue
            out.add(str(m.group(1) or "").lower())
        return out

    for row in rows:
        status = str(row.get("status") or "discovered")
        if status in status_counts:
            status_counts[status] += 1

        entry = row.get("entryPrice")
        last = row.get("lastPrice")
        peak = row.get("peakPrice")
        trough = row.get("troughPrice")
        entry_f = float(entry) if isinstance(entry, (int, float)) else None
        last_f = float(last) if isinstance(last, (int, float)) else None
        peak_f = float(peak) if isinstance(peak, (int, float)) else None
        trough_f = float(trough) if isinstance(trough, (int, float)) else None
        if any(isinstance(v, (int, float)) for v in (entry, last, peak, trough)):
            tracked_count += 1
        if isinstance(entry_f, float) and entry_f > 0 and isinstance(last_f, float) and last_f > 0:
            ret = ((last_f - entry_f) / entry_f) * 100.0
            return_count += 1
            avg_return_sum += ret
            best_return = ret if best_return is None else max(best_return, ret)
            worst_return = ret if worst_return is None else min(worst_return, ret)
        if isinstance(peak_f, float) and peak_f > 0 and isinstance(trough_f, float) and trough_f > 0:
            mdd = ((trough_f - peak_f) / peak_f) * 100.0
            mdd_count += 1
            avg_mdd_sum += mdd
            worst_mdd = mdd if worst_mdd is None else min(worst_mdd, mdd)

        for prefix in _note_prefixes(row.get("notes")):
            if prefix in note_prefix_counts:
                note_prefix_counts[prefix] += 1

    return {
        "count": len(rows),
        "status_counts": status_counts,
        "performance": {
            "tracked_count": tracked_count,
            "return_count": return_count,
            "avg_return_pct": round(avg_return_sum / return_count, 4) if return_count > 0 else None,
            "best_return_pct": round(best_return, 4) if isinstance(best_return, (int, float)) else None,
            "worst_return_pct": round(worst_return, 4) if isinstance(worst_return, (int, float)) else None,
            "avg_mdd_pct": round(avg_mdd_sum / mdd_count, 4) if mdd_count > 0 else None,
            "worst_mdd_pct": round(worst_mdd, 4) if isinstance(worst_mdd, (int, float)) else None,
        },
        "note_prefix_counts": note_prefix_counts,
    }


def _append_investment_candidate_metrics_snapshot(items: Any, source: str = "ui") -> Dict[str, Any]:
    metrics = _investment_candidate_board_metrics(items)
    row = {
        "ts": datetime.utcnow().isoformat(timespec="seconds"),
        "source": str(source or "ui")[:80],
        "metrics": metrics,
    }
    _append_jsonl(INVESTMENT_CANDIDATE_METRICS_HISTORY_FILE, row)
    return row


def _load_investment_candidate_metrics_history(limit: int = 120) -> List[Dict[str, Any]]:
    if limit <= 0:
        return []
    if not INVESTMENT_CANDIDATE_METRICS_HISTORY_FILE.exists():
        return []
    rows: List[Dict[str, Any]] = []
    try:
        with INVESTMENT_CANDIDATE_METRICS_HISTORY_FILE.open("r", encoding="utf-8") as f:
            for line in f:
                s = line.strip()
                if not s:
                    continue
                try:
                    obj = json.loads(s)
                except Exception:
                    continue
                if isinstance(obj, dict):
                    rows.append(obj)
    except Exception:
        return []
    return rows[-max(1, min(int(limit), 500)) :]


def _build_investment_candidate_metrics_payload(limit: int = 120) -> Dict[str, Any]:
    board = _load_investment_candidate_board()
    items = list(board.get("items") or []) if isinstance(board, dict) else []
    current = _investment_candidate_board_metrics(items)
    history = _load_investment_candidate_metrics_history(limit=limit)
    return {
        "ok": True,
        "status": "ok",
        "generated_at": datetime.utcnow().isoformat(timespec="seconds"),
        "board_updated_at": str(board.get("updated_at") or "") if isinstance(board, dict) else "",
        "current": current,
        "history_count": len(history),
        "history": history,
    }


def _save_investment_candidate_board(items: Any, source: str = "ui") -> Dict[str, Any]:
    normalized = _normalize_investment_candidate_board_items(items)
    now_iso = datetime.utcnow().isoformat(timespec="seconds")
    payload = {
        "updated_at": now_iso,
        "source": str(source or "ui")[:80],
        "count": len(normalized),
        "items": normalized,
    }
    try:
        INVESTMENT_CANDIDATE_BOARD_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = INVESTMENT_CANDIDATE_BOARD_FILE.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(INVESTMENT_CANDIDATE_BOARD_FILE)
        _append_investment_candidate_metrics_snapshot(normalized, source=str(source or "ui"))
        return {
            "ok": True,
            "status": "pass",
            "generated_at": now_iso,
            "updated_at": now_iso,
            "count": len(normalized),
            "items": normalized,
        }
    except Exception as e:
        return {
            "ok": False,
            "status": "fail",
            "generated_at": now_iso,
            "message": f"candidate board save failed: {e}",
            "count": len(normalized),
            "items": normalized[:20],
        }


def _normalize_investment_auto_judge_rules(rules: Any) -> Dict[str, Any]:
    src = rules if isinstance(rules, dict) else {}
    verification = src.get("verification") if isinstance(src.get("verification"), dict) else {}
    execution = src.get("execution") if isinstance(src.get("execution"), dict) else {}

    def _kw_list(node: Any) -> List[str]:
        out: List[str] = []
        seen: set[str] = set()
        if not isinstance(node, list):
            return out
        for raw in node[:128]:
            s = str(raw or "").strip()
            if not s:
                continue
            key = s.lower()
            if key in seen:
                continue
            seen.add(key)
            out.append(s[:80])
            if len(out) >= 64:
                break
        return out

    return {
        "verification": {
            "verified": _kw_list(verification.get("verified")),
            "watch": _kw_list(verification.get("watch")),
            "rejected": _kw_list(verification.get("rejected")),
        },
        "execution": {
            "execution_ready": _kw_list(execution.get("execution_ready")),
            "watch": _kw_list(execution.get("watch")),
            "rejected": _kw_list(execution.get("rejected")),
        },
    }


def _normalize_investment_auto_judge_applied_history(rows: Any) -> List[Dict[str, Any]]:
    if not isinstance(rows, list):
        return []
    allowed_mode = {"verification", "execution"}
    allowed_target = {"verified", "watch", "rejected", "execution_ready"}
    out: List[Dict[str, Any]] = []
    for raw in rows[:200]:
        if not isinstance(raw, dict):
            continue
        mode = str(raw.get("mode") or "").strip()
        target = str(raw.get("target") or "").strip()
        phrase = str(raw.get("phrase") or "").strip()
        if mode not in allowed_mode or target not in allowed_target or not phrase:
            continue
        if mode == "verification" and target == "execution_ready":
            continue
        if mode == "execution" and target == "verified":
            continue
        try:
            applied_at = int(raw.get("appliedAt") or int(time.time() * 1000))
        except Exception:
            applied_at = int(time.time() * 1000)
        if applied_at <= 0:
            applied_at = int(time.time() * 1000)
        out.append({
            "mode": mode,
            "target": target,
            "phrase": phrase[:80],
            "appliedAt": applied_at,
        })
    return out


def _load_investment_auto_judge_rules() -> Dict[str, Any]:
    if not INVESTMENT_AUTO_JUDGE_RULES_FILE.exists():
        return {
            "ok": True,
            "status": "empty",
            "generated_at": datetime.utcnow().isoformat(timespec="seconds"),
            "updated_at": "",
            "rules": None,
            "applied_history": [],
        }
    try:
        raw = json.loads(INVESTMENT_AUTO_JUDGE_RULES_FILE.read_text(encoding="utf-8"))
        rules = _normalize_investment_auto_judge_rules((raw or {}).get("rules") if isinstance(raw, dict) else {})
        applied_history = _normalize_investment_auto_judge_applied_history(
            (raw or {}).get("applied_history") if isinstance(raw, dict) else []
        )
        return {
            "ok": True,
            "status": "ok",
            "generated_at": datetime.utcnow().isoformat(timespec="seconds"),
            "updated_at": str((raw or {}).get("updated_at") or "") if isinstance(raw, dict) else "",
            "rules": rules,
            "applied_history": applied_history,
            "history_count": len(applied_history),
        }
    except Exception as e:
        return {
            "ok": False,
            "status": "fail",
            "generated_at": datetime.utcnow().isoformat(timespec="seconds"),
            "message": f"auto judge rules load failed: {e}",
            "rules": None,
            "applied_history": [],
            "history_count": 0,
        }


def _save_investment_auto_judge_rules(rules: Any, applied_history: Any, source: str = "ui") -> Dict[str, Any]:
    normalized_rules = _normalize_investment_auto_judge_rules(rules)
    normalized_history = _normalize_investment_auto_judge_applied_history(applied_history)
    now_iso = datetime.utcnow().isoformat(timespec="seconds")
    payload = {
        "updated_at": now_iso,
        "source": str(source or "ui")[:80],
        "rules": normalized_rules,
        "applied_history": normalized_history,
        "history_count": len(normalized_history),
    }
    try:
        INVESTMENT_AUTO_JUDGE_RULES_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = INVESTMENT_AUTO_JUDGE_RULES_FILE.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(INVESTMENT_AUTO_JUDGE_RULES_FILE)
        return {
            "ok": True,
            "status": "pass",
            "generated_at": now_iso,
            "updated_at": now_iso,
            "rules": normalized_rules,
            "applied_history": normalized_history,
            "history_count": len(normalized_history),
        }
    except Exception as e:
        return {
            "ok": False,
            "status": "fail",
            "generated_at": now_iso,
            "message": f"auto judge rules save failed: {e}",
            "rules": normalized_rules,
            "applied_history": normalized_history[:20],
            "history_count": len(normalized_history),
        }


def _build_routing_data(msg: str):
    routing_data = RunRoutingV1(intent="chat", plan_label="FAST → REASON → VERIFY → SYNTH") if V35_ENABLED else None
    try:
        p = maestro.engine_router.plan(msg)
        if routing_data is not None:
            routing_data.plan_label = "FAST → REASON → VERIFY → SYNTH"
            routing_data.engines = [s.engine for s in p.steps]
    except Exception:
        pass
    return routing_data


def _save_v35_run(run_id: str, msg: str, pinned: str, answer: str, routing_data: Any) -> None:
    default_pack = IdeaPackageV1(
        evidence=EvidenceBundleV1(items=[]),
        idea_cards=[],
        gate_report=None
    )
    envelope = RunEnvelopeV1(
        run_id=run_id,
        created_at=datetime.now(),
        input=RunInputV1(user_message=msg, pinned_context=pinned),
        routing=routing_data,
        output=RunOutputV1(
            answer_markdown=answer,
            package=default_pack
        )
    )
    (RUNS_DIR / f"{run_id}.json").write_text(envelope.model_dump_json(indent=2), encoding="utf-8")


def _save_legacy_run(run_id: str, msg: str, answer: str) -> Dict[str, Any]:
    payload = {
        "id": run_id,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "message": msg,
        "answer": answer,
        "plan": {"label": "LEGACY"},
        "metrics": {"portfolio": {}},
        "series": {"equity": [], "drawdown": []},
    }
    (RUNS_DIR / f"{run_id}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def _to_run_summary(obj: Dict[str, Any], fallback_id: str) -> Dict[str, Any]:
    if obj.get("schema_version") == "run_envelope.v1":
        return {
            "id": obj["run_id"],
            "timestamp": obj["created_at"],
            "message": obj["input"]["user_message"],
            "v35": True
        }
    return {
        "id": obj.get("id", fallback_id),
        "timestamp": obj.get("timestamp", ""),
        "message": obj.get("message", "")
    }


def _run_backend_script(script_name: str, args: Optional[List[str]] = None, timeout_sec: int = 900) -> Dict[str, Any]:
    script_path = BASE_DIR / "scripts" / script_name
    if not script_path.exists():
        raise HTTPException(status_code=500, detail=f"script missing: {script_path}")

    cmd = [sys.executable, str(script_path), *(args or [])]
    try:
        p = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            cwd=str(BASE_DIR),
            timeout=timeout_sec,
        )
    except subprocess.TimeoutExpired:
        return {
            "ok": False,
            "returncode": -1,
            "stdout": "",
            "stderr": f"timeout after {timeout_sec}s",
            "result": None,
        }
    except OSError as e:
        return {
            "ok": False,
            "returncode": -1,
            "stdout": "",
            "stderr": str(e),
            "result": None,
        }

    stdout = (p.stdout or "").strip()
    stderr = (p.stderr or "").strip()
    parsed: Optional[Dict[str, Any]] = None
    if stdout:
        try:
            obj = json.loads(stdout)
            if isinstance(obj, dict):
                parsed = obj
        except Exception:
            parsed = None

    return {
        "ok": p.returncode == 0,
        "returncode": p.returncode,
        "stdout": stdout[-12000:],
        "stderr": stderr[-4000:],
        "result": parsed,
    }


def _frontend_dir() -> Path:
    return (BASE_DIR.parent / "frontend").resolve()


def _frontend_verify_find_bin(name: str) -> str:
    name = str(name or "").strip().lower()
    if not name:
        return ""
    # nvm-managed Linux binaries fallback (works even when nvm isn't sourced)
    home = Path.home()
    nvm_versions = home / ".nvm" / "versions" / "node"
    cand_name = "node" if name == "node" else "npm"
    cands = sorted(nvm_versions.glob(f"*/bin/{cand_name}"), key=lambda p: _safe_mtime(p), reverse=True)
    for p in cands:
        try:
            if p.exists():
                return str(p)
        except Exception:
            continue
    direct = shutil.which(name)
    if direct:
        return direct
    return ""


def _frontend_verify_exec_env() -> Dict[str, str]:
    env = dict(os.environ)
    extra_dirs: List[str] = []
    for name in ("node", "npm"):
        bin_path = _frontend_verify_find_bin(name)
        if bin_path:
            parent = str(Path(bin_path).parent)
            if parent and parent not in extra_dirs:
                extra_dirs.append(parent)
    if extra_dirs:
        current_path = str(env.get("PATH") or "")
        env["PATH"] = os.pathsep.join(extra_dirs + ([current_path] if current_path else []))
    return env


def _frontend_verify_versions() -> Dict[str, Any]:
    node_bin = _frontend_verify_find_bin("node")
    npm_bin = _frontend_verify_find_bin("npm")
    exec_env = _frontend_verify_exec_env()
    out: Dict[str, Any] = {
        "frontend_dir": str(_frontend_dir()),
        "frontend_exists": _frontend_dir().exists(),
        "package_json_exists": (_frontend_dir() / "package.json").exists(),
        "node": {"found": bool(node_bin), "path": node_bin or "", "version": ""},
        "npm": {"found": bool(npm_bin), "path": npm_bin or "", "version": ""},
    }
    for key, cmd in (("node", [node_bin or "node", "--version"]), ("npm", [npm_bin or "npm", "--version"])):
        if not out[key]["found"]:
            continue
        try:
            p = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=10,
                cwd=str(_frontend_dir()),
                env=exec_env,
            )
            ver = (p.stdout or p.stderr or "").strip().splitlines()
            out[key]["version"] = ver[0].strip() if ver else ""
            out[key]["ok"] = p.returncode == 0
        except Exception as e:
            out[key]["ok"] = False
            out[key]["error"] = str(e)
    return out


def _frontend_verify_presets(mode: str) -> List[Dict[str, Any]]:
    m = str(mode or "quick").strip().lower()
    presets: Dict[str, List[Dict[str, Any]]] = {
        "typecheck": [
            {"name": "typecheck", "cmd": ["npm", "exec", "--", "tsc", "--noEmit", "--pretty", "false"], "timeout_sec": 180},
        ],
        "build": [
            {"name": "build", "cmd": ["npm", "run", "build", "--", "--no-lint"], "timeout_sec": 420},
        ],
        "lint": [
            {"name": "lint", "cmd": ["npm", "run", "lint"], "timeout_sec": 240},
        ],
        "quick": [
            {"name": "typecheck", "cmd": ["npm", "exec", "--", "tsc", "--noEmit", "--pretty", "false"], "timeout_sec": 180},
            {"name": "build", "cmd": ["npm", "run", "build", "--", "--no-lint"], "timeout_sec": 420},
        ],
    }
    if m not in presets:
        raise HTTPException(status_code=400, detail=f"unsupported verify mode: {mode}")
    return presets[m]


def _frontend_verify_parse_issues(text: str) -> List[Dict[str, Any]]:
    if not text:
        return []
    lines = [str(x) for x in text.splitlines()]
    issues: List[Dict[str, Any]] = []
    seen: set[str] = set()
    ts_re = re.compile(r"^(?P<file>.+?)\((?P<line>\d+),(?P<col>\d+)\):\s*error\s+(?P<code>[A-Z]+\d+):\s*(?P<msg>.+)$")
    colon_re = re.compile(r"^(?P<file>[^:\s][^:]*\.(?:ts|tsx|js|jsx)):(?P<line>\d+):(?P<col>\d+)\s*(?:-|)\s*(?P<rest>.*)$")
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        m1 = ts_re.match(line)
        if m1:
            row = {
                "file": m1.group("file").lstrip("./"),
                "line": int(m1.group("line")),
                "column": int(m1.group("col")),
                "code": m1.group("code"),
                "message": m1.group("msg").strip(),
            }
            key = f"{row['file']}:{row['line']}:{row['column']}:{row['code']}:{row['message']}"
            if key not in seen:
                seen.add(key)
                issues.append(row)
            continue
        m2 = colon_re.match(line)
        if m2:
            rest = m2.group("rest").strip()
            code_match = re.search(r"\b([A-Z]+\d+)\b", rest)
            row = {
                "file": m2.group("file").lstrip("./"),
                "line": int(m2.group("line")),
                "column": int(m2.group("col")),
                "code": code_match.group(1) if code_match else "",
                "message": rest[:500],
            }
            key = f"{row['file']}:{row['line']}:{row['column']}:{row['message']}"
            if key not in seen:
                seen.add(key)
                issues.append(row)
            continue
        if "Type error:" in line or "Failed to compile." in line or "Module not found" in line:
            key = f"msg::{line}"
            if key not in seen:
                seen.add(key)
                issues.append({"file": "", "line": 0, "column": 0, "code": "", "message": line[:500]})
    return issues[:30]


def _frontend_verify_run_step(step: Dict[str, Any], timeout_override_sec: Optional[int] = None) -> Dict[str, Any]:
    frontend = _frontend_dir()
    cmd = [str(x) for x in list(step.get("cmd") or [])]
    if not cmd:
        raise HTTPException(status_code=500, detail="verify preset command missing")
    if cmd and cmd[0] in {"npm", "node"}:
        resolved = _frontend_verify_find_bin(cmd[0])
        if resolved:
            cmd[0] = resolved
    timeout_sec = int(timeout_override_sec or step.get("timeout_sec") or 180)
    started = time.time()
    try:
        p = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=str(frontend),
            env=_frontend_verify_exec_env(),
            timeout=max(10, min(timeout_sec, 1800)),
        )
        stdout = (p.stdout or "").strip()
        stderr = (p.stderr or "").strip()
        merged = "\n".join([x for x in [stdout, stderr] if x]).strip()
        issues = _frontend_verify_parse_issues(merged)
        return {
            "name": str(step.get("name") or "verify"),
            "cmd": cmd,
            "cwd": str(frontend),
            "ok": p.returncode == 0,
            "returncode": p.returncode,
            "duration_ms": int((time.time() - started) * 1000),
            "stdout_tail": stdout[-12000:],
            "stderr_tail": stderr[-12000:],
            "issues": issues,
            "issue_count": len(issues),
        }
    except subprocess.TimeoutExpired as e:
        stdout = (e.stdout or "") if isinstance(e.stdout, str) else ""
        stderr = (e.stderr or "") if isinstance(e.stderr, str) else ""
        merged = "\n".join([x for x in [stdout, stderr] if x]).strip()
        issues = _frontend_verify_parse_issues(merged)
        return {
            "name": str(step.get("name") or "verify"),
            "cmd": cmd,
            "cwd": str(frontend),
            "ok": False,
            "returncode": -1,
            "duration_ms": int((time.time() - started) * 1000),
            "stdout_tail": stdout[-12000:],
            "stderr_tail": (stderr[-12000:] + f"\n[timeout after {timeout_sec}s]").strip(),
            "issues": issues,
            "issue_count": len(issues),
            "timeout": True,
        }
    except FileNotFoundError as e:
        return {
            "name": str(step.get("name") or "verify"),
            "cmd": cmd,
            "cwd": str(frontend),
            "ok": False,
            "returncode": -1,
            "duration_ms": int((time.time() - started) * 1000),
            "stdout_tail": "",
            "stderr_tail": f"command not found: {e}",
            "issues": [],
            "issue_count": 0,
            "command_missing": True,
        }
    except Exception as e:
        return {
            "name": str(step.get("name") or "verify"),
            "cmd": cmd,
            "cwd": str(frontend),
            "ok": False,
            "returncode": -1,
            "duration_ms": int((time.time() - started) * 1000),
            "stdout_tail": "",
            "stderr_tail": str(e),
            "issues": [],
            "issue_count": 0,
        }


def _codex_cli_find_bin() -> str:
    direct = shutil.which("codex")
    if direct:
        return direct
    home = Path.home()
    cands = sorted(
        home.glob(".vscode-server/extensions/openai.chatgpt-*/bin/*/codex"),
        key=lambda p: _safe_mtime(p),
        reverse=True,
    )
    for p in cands:
        try:
            if p.exists():
                return str(p)
        except Exception:
            continue
    return ""


def _codex_bridge_exec_env() -> Dict[str, str]:
    env = _frontend_verify_exec_env()
    codex_home = (DEVASSIST_DIR / "codex_home").resolve()
    codex_tmp = (DEVASSIST_DIR / "codex_tmp").resolve()
    try:
        codex_home.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass
    try:
        codex_tmp.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass
    # Prefer workspace-local Codex state/tmp so backend service account or sandbox perms do not break ~/.codex writes.
    env["CODEX_HOME"] = str(codex_home)
    env["TMPDIR"] = str(codex_tmp)
    return env


def _git_status_paths() -> List[str]:
    repo = str(BASE_DIR.parent)
    try:
        p = subprocess.run(
            ["git", "status", "--porcelain"],
            capture_output=True,
            text=True,
            cwd=repo,
            timeout=15,
        )
        if p.returncode != 0:
            return []
        paths: List[str] = []
        for raw in (p.stdout or "").splitlines():
            line = raw.rstrip()
            if len(line) < 4:
                continue
            path_text = line[3:].strip()
            if " -> " in path_text:
                path_text = path_text.split(" -> ", 1)[1].strip()
            if path_text:
                paths.append(path_text)
        return sorted(set(paths))
    except Exception:
        return []


def _build_frontend_verify_codex_fix_prompt(req: DevAssistFrontendCodexFixReq) -> str:
    issues = list(req.issues or [])
    top_rows: List[str] = []
    for idx, item in enumerate(issues[:8]):
        if not isinstance(item, dict):
            continue
        file = str(item.get("file") or "").strip()
        line = int(item.get("line") or 0)
        col = int(item.get("column") or 0)
        code = str(item.get("code") or "").strip()
        msg = str(item.get("message") or "").strip()
        step = str(item.get("step") or "").strip()
        loc = file or "(unknown file)"
        if line > 0:
            loc += f":{line}"
            if col > 0:
                loc += f":{col}"
        row = f"{idx+1}. {loc}"
        if step:
            row += f" [{step}]"
        if code:
            row += f" ({code})"
        if msg:
            row += f" - {msg[:240]}"
        top_rows.append(row)
    issue_count = int(req.issue_count or len(issues))
    verify_mode = str(req.verify_mode or "quick").strip().lower() or "quick"
    verification_cmd = "npm exec -- tsc --noEmit --pretty false"
    if verify_mode == "build":
        verification_cmd = "npm run build -- --no-lint"
    elif verify_mode == "quick":
        verification_cmd = "npm exec -- tsc --noEmit --pretty false"
    issue_block = "\n".join(top_rows) if top_rows else "(No structured issues were provided. Inspect latest frontend verify output.)"
    return (
        "You are fixing frontend build/type errors for PolymathPro.\n"
        "Goal: apply the minimum safe code changes to resolve the reported errors.\n\n"
        "Constraints:\n"
        "- Do NOT modify investment decision core logic (risk regime / BUY-WATCH-HEDGE / Top Pick criteria).\n"
        "- Prefer minimal changes over broad refactors.\n"
        "- Focus on frontend TypeScript/React issues first.\n"
        "- If an error is in a secondary file (e.g. components/chat/RightPanel.tsx), fix it directly.\n\n"
        f"Reported issue count: {issue_count}\n"
        "Top issues:\n"
        f"{issue_block}\n\n"
        "Required workflow:\n"
        "1) Inspect the listed files and make minimal fixes.\n"
        f"2) Run `{verification_cmd}`.\n"
        "3) If it passes, summarize changed files and what was fixed.\n"
        "4) If it fails, summarize remaining errors clearly.\n"
    )


def _build_run_error_codex_fix_prompt(
    req: DevAssistRunErrorCodexFixReq,
    packet: Optional[Dict[str, Any]] = None,
) -> str:
    packet_obj = packet if isinstance(packet, dict) else {}
    digest = packet_obj.get("failure_digest", {}) if isinstance(packet_obj.get("failure_digest"), dict) else {}
    top_trace = digest.get("top_trace", {}) if isinstance(digest.get("top_trace"), dict) else {}
    top_v34 = digest.get("top_v34", {}) if isinstance(digest.get("top_v34"), dict) else {}
    request_ctx = packet_obj.get("request_context", {}) if isinstance(packet_obj.get("request_context"), dict) else {}

    failed_command = _clean_escalation_ctx_text(req.failed_command or request_ctx.get("failed_command"), 500) or "(unknown)"
    source_label = _clean_escalation_ctx_text(req.source_label or request_ctx.get("source_label"), 120) or "(unknown)"
    run_status = _clean_escalation_ctx_text(req.run_status, 48) or "(unknown)"
    run_intent = _clean_escalation_ctx_text(req.run_intent, 64) or "(unknown)"
    reasoner_error = _clean_escalation_ctx_text(req.reasoner_error, 500)
    builder_error = _clean_escalation_ctx_text(req.builder_error, 500)
    error_text = _clean_escalation_ctx_text(req.error_text, 2000)
    trace_route = _clean_escalation_ctx_text(str(top_trace.get("route") or ""), 120) or "(none)"
    trace_error = _clean_escalation_ctx_text(str(top_trace.get("error") or ""), 240) or "(none)"
    v34_error = _clean_escalation_ctx_text(str(top_v34.get("error") or ""), 240) or "(none)"
    findings = packet_obj.get("summary", {}).get("findings", []) if isinstance(packet_obj.get("summary"), dict) else []
    finding_rows: List[str] = []
    for idx, row in enumerate(findings[:5]):
        if not isinstance(row, dict):
            continue
        sev = _clean_escalation_ctx_text(str(row.get("severity") or ""), 24)
        title = _clean_escalation_ctx_text(str(row.get("title") or row.get("message") or ""), 180)
        if not sev and not title:
            continue
        finding_rows.append(f"{idx+1}. [{sev or 'info'}] {title}")
    finding_block = "\n".join(finding_rows) if finding_rows else "(none)"

    return (
        "You are fixing a runtime failure for PolymathPro.\n"
        "Goal: apply the minimum safe code/config changes so the failing flow can run again.\n\n"
        "Constraints:\n"
        "- Do NOT modify investment decision core logic (risk regime / BUY-WATCH-HEDGE / Top Pick criteria).\n"
        "- Prefer runtime stability fixes first (timeouts, guards, retries, memory budget), then minimal code fixes.\n"
        "- Keep changes localized and explain remaining risks if full fix is not possible.\n\n"
        "Failure context:\n"
        f"- source_label: {source_label}\n"
        f"- failed_command: {failed_command}\n"
        f"- run_status: {run_status}\n"
        f"- run_intent: {run_intent}\n"
        f"- reasoner_error: {reasoner_error or '(none)'}\n"
        f"- builder_error: {builder_error or '(none)'}\n"
        f"- user_visible_error: {error_text or '(none)'}\n\n"
        "Recent diagnostics digest:\n"
        f"- trace_count(last7d): {int(digest.get('trace_count') or 0)}\n"
        f"- v34_incident_count(last7d): {int(digest.get('v34_incident_count') or 0)}\n"
        f"- top_trace_route: {trace_route}\n"
        f"- top_trace_error: {trace_error}\n"
        f"- top_v34_error: {v34_error}\n"
        "Top findings:\n"
        f"{finding_block}\n\n"
        "Required workflow:\n"
        "1) Inspect relevant backend/frontend files for this failure path.\n"
        "2) Apply minimal safe fixes.\n"
        "3) Run focused verification commands for touched areas.\n"
        "4) Summarize changed files, verification result, and any residual risk.\n"
    )


def _codex_bridge_failure_hint_from_output(stdout: str, stderr: str) -> str:
    merged_err = "\n".join([x for x in [stderr or "", stdout or ""] if x]).strip()
    merged_lower = merged_err.lower()
    if "not inside a trusted directory" in merged_lower:
        return "Codex CLI trusted directory 체크로 실행이 막혔습니다."
    if "stream disconnected before completion" in merged_lower or "error sending request for url" in merged_lower:
        if "api.openai.com" in merged_lower or "/v1/responses" in merged_lower:
            return "Codex(OpenAI) 응답 스트림이 끊겼습니다. 로그인/네트워크 문제 가능성이 큽니다."
        return "Codex 응답 스트림이 끊겼습니다. 로그인/네트워크 문제 가능성이 큽니다."
    if "permission denied" in merged_lower and ".codex" in merged_lower:
        return "Codex 로컬 상태 디렉터리 쓰기 권한 문제입니다."
    if "login" in merged_lower and "codex" in merged_lower:
        return "Codex CLI 로그인 상태를 확인하세요 (`codex login`)."
    if "lmstudio" in merged_lower and ("refused" in merged_lower or "connect" in merged_lower or "unreachable" in merged_lower):
        return "LM Studio 로컬 제공자 연결 실패입니다. LM Studio 서버/모델 상태를 확인하세요."
    return ""


def _run_codex_exec_attempt(
    codex_bin: str,
    repo_dir: Path,
    prompt: str,
    output_last_message_path: Path,
    timeout_sec: int,
    exec_env: Dict[str, str],
    *,
    use_local_provider: bool = False,
    local_provider: str = "lmstudio",
) -> Dict[str, Any]:
    cmd = [
        codex_bin,
        "exec",
        "--full-auto",
        "--skip-git-repo-check",
    ]
    if use_local_provider:
        cmd.extend(["--oss", "--local-provider", str(local_provider or "lmstudio")])
    cmd.extend([
        "--cd",
        str(repo_dir),
        "--output-last-message",
        str(output_last_message_path),
        "-",
    ])
    started = time.time()
    p = subprocess.run(
        cmd,
        input=prompt,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=str(repo_dir),
        env=exec_env,
        timeout=timeout_sec,
    )
    stdout = (p.stdout or "").strip()
    stderr = (p.stderr or "").strip()
    last_message = ""
    try:
        if output_last_message_path.exists():
            last_message = output_last_message_path.read_text(encoding="utf-8", errors="replace").strip()
    except Exception:
        last_message = ""
    return {
        "ok": p.returncode == 0,
        "returncode": p.returncode,
        "duration_ms": int((time.time() - started) * 1000),
        "stdout": stdout,
        "stderr": stderr,
        "last_message": last_message,
        "command": cmd,
        "provider": str(local_provider or "lmstudio") if use_local_provider else "openai",
        "failure_hint": _codex_bridge_failure_hint_from_output(stdout, stderr),
    }


def _devassist_run_codex_fix_frontend_verify(req: DevAssistFrontendCodexFixReq) -> Dict[str, Any]:
    timeout_sec = max(60, min(3600, int(req.timeout_sec or 900)))
    codex_bin = _codex_cli_find_bin()
    if not codex_bin:
        return {
            "ok": False,
            "status": "fail",
            "message": "codex CLI not found",
            "bridge": {"codex_found": False, "codex_path": "", "returncode": -1},
        }

    repo_dir = BASE_DIR.parent.resolve()
    output_dir = DEVASSIST_DIR / "codex_bridge"
    output_dir.mkdir(parents=True, exist_ok=True)
    run_id = f"frontend_fix_{int(time.time())}_{uuid.uuid4().hex[:8]}"
    last_msg_path = output_dir / f"{run_id}_last_message.txt"
    prompt = str(req.prompt_override or "").strip() or _build_frontend_verify_codex_fix_prompt(req)
    force_local_only = POLYMATH_DEVASSIST_CODEX_LOCAL_ONLY if req.force_local_only is None else bool(req.force_local_only)
    local_provider = str(req.local_provider or POLYMATH_DEVASSIST_CODEX_LOCAL_PROVIDER).strip() or "lmstudio"

    before_paths = set(_git_status_paths())
    started = time.time()
    # Ensure codex process can also find node/npm from nvm if it chooses to run frontend checks.
    exec_env = _codex_bridge_exec_env()
    base_cmd_for_error = [
        codex_bin,
        "exec",
        "--full-auto",
        "--skip-git-repo-check",
    ]
    if force_local_only:
        base_cmd_for_error.extend(["--oss", "--local-provider", local_provider])
    base_cmd_for_error.extend([
        "--cd",
        str(repo_dir),
        "--output-last-message",
        str(last_msg_path),
        "-",
    ])

    try:
        first_attempt = _run_codex_exec_attempt(
            codex_bin=codex_bin,
            repo_dir=repo_dir,
            prompt=prompt,
            output_last_message_path=last_msg_path,
            timeout_sec=timeout_sec,
            exec_env=exec_env,
            use_local_provider=force_local_only,
            local_provider=local_provider,
        )
        final_attempt = first_attempt
        fallback_attempt: Optional[Dict[str, Any]] = None
        merged_lower = "\n".join([str(first_attempt.get("stderr") or ""), str(first_attempt.get("stdout") or "")]).lower()
        should_try_local = (not force_local_only) and (not bool(first_attempt.get("ok"))) and (
            "api.openai.com" in merged_lower
            or "/v1/responses" in merged_lower
            or "stream disconnected before completion" in merged_lower
            or "error sending request for url" in merged_lower
            or ("login" in merged_lower and "codex" in merged_lower)
        )
        if should_try_local:
            remaining = max(120, timeout_sec - int((time.time() - started)))
            fallback_tag = re.sub(r"[^a-zA-Z0-9_.-]+", "_", local_provider) or "local"
            fallback_last_msg_path = output_dir / f"{run_id}_last_message_{fallback_tag}.txt"
            try:
                fallback_attempt = _run_codex_exec_attempt(
                    codex_bin=codex_bin,
                    repo_dir=repo_dir,
                    prompt=prompt,
                    output_last_message_path=fallback_last_msg_path,
                    timeout_sec=remaining,
                    exec_env=exec_env,
                    use_local_provider=True,
                    local_provider=local_provider,
                )
                if bool(fallback_attempt.get("ok")):
                    final_attempt = fallback_attempt
            except subprocess.TimeoutExpired as e2:
                stdout2 = (e2.stdout or "") if isinstance(e2.stdout, str) else ""
                stderr2 = (e2.stderr or "") if isinstance(e2.stderr, str) else ""
                fallback_attempt = {
                    "ok": False,
                    "returncode": -1,
                    "duration_ms": int((time.time() - started) * 1000),
                    "stdout": stdout2,
                    "stderr": stderr2 + f"\n[timeout after {remaining}s]",
                    "last_message": "",
                    "command": [codex_bin, "exec", "--full-auto", "--skip-git-repo-check", "--oss", "--local-provider", local_provider, "--cd", str(repo_dir), "--output-last-message", str(fallback_last_msg_path), "-"],
                    "provider": local_provider,
                    "failure_hint": f"{local_provider} 로컬 제공자 재시도 시간초과",
                    "timeout": True,
                }
        after_paths = set(_git_status_paths())
        changed_delta = sorted([p for p in (after_paths - before_paths)])
        result: Dict[str, Any] = {
            "ok": bool(final_attempt.get("ok")),
            "status": "pass" if bool(final_attempt.get("ok")) else "fail",
            "message": "Codex 자동 수정 실행 완료" if bool(final_attempt.get("ok")) else "Codex 자동 수정 실행 실패",
            "generated_at": datetime.utcnow().isoformat(timespec="seconds"),
            "request": {
                "verify_mode": str(req.verify_mode or "quick"),
                "issue_count": int(req.issue_count or len(req.issues or [])),
                "auto_verify_after": bool(req.auto_verify_after),
                "force_local_only": force_local_only,
                "local_provider": local_provider,
                "prompt_override": bool(str(req.prompt_override or "").strip()),
            },
            "bridge": {
                "codex_found": True,
                "codex_path": codex_bin,
                "command": list(final_attempt.get("command") or []),
                "env": {
                    "CODEX_HOME": exec_env.get("CODEX_HOME", ""),
                    "TMPDIR": exec_env.get("TMPDIR", ""),
                },
                "provider": str(final_attempt.get("provider") or (local_provider if force_local_only else "openai")),
                "returncode": int(final_attempt.get("returncode") or -1),
                "duration_ms": int((time.time() - started) * 1000),
                "stdout_tail": str(final_attempt.get("stdout") or "")[-12000:],
                "stderr_tail": str(final_attempt.get("stderr") or "")[-8000:],
                "last_message": str(final_attempt.get("last_message") or "")[-8000:],
                "failure_hint": (
                    (
                        f"OpenAI 시도 실패 후 {local_provider} 재시도도 실패: {str((fallback_attempt or {}).get('failure_hint') or f'{local_provider} 재시도 실패')}"
                    )
                    if (fallback_attempt is not None and not bool((fallback_attempt or {}).get("ok")) and not bool(final_attempt.get("ok")))
                    else str(final_attempt.get("failure_hint") or "")
                ),
                "run_id": run_id,
                "retry_lmstudio_attempted": bool(fallback_attempt is not None),
                "retry_local_attempted": bool(fallback_attempt is not None),
                "retry_lmstudio": {
                    "ok": bool((fallback_attempt or {}).get("ok")),
                    "provider": str((fallback_attempt or {}).get("provider") or ""),
                    "returncode": (fallback_attempt or {}).get("returncode"),
                    "failure_hint": str((fallback_attempt or {}).get("failure_hint") or ""),
                } if fallback_attempt is not None else None,
            },
            "changed_files_delta": changed_delta[:200],
            "changed_files_total_after": sorted(after_paths)[:400],
        }
        if bool(req.auto_verify_after):
            verify_req = DevAssistFrontendVerifyReq(mode=(req.verify_mode or "quick"), timeout_sec=480)
            try:
                verify_res = devassist_verify_frontend(verify_req)
                if isinstance(verify_res, dict):
                    result["verify_after"] = {
                        "ok": bool(verify_res.get("ok")),
                        "status": str(verify_res.get("status") or ""),
                        "message": str(verify_res.get("message") or ""),
                        "summary": verify_res.get("summary", {}),
                        "issues": list(verify_res.get("issues") or [])[:10],
                    }
            except Exception as ve:
                result["verify_after_error"] = str(ve)
        return result
    except subprocess.TimeoutExpired as e:
        stdout = (e.stdout or "") if isinstance(e.stdout, str) else ""
        stderr = (e.stderr or "") if isinstance(e.stderr, str) else ""
        return {
            "ok": False,
            "status": "fail",
            "message": f"Codex 자동 수정 실행 시간초과 ({timeout_sec}s)",
            "generated_at": datetime.utcnow().isoformat(timespec="seconds"),
            "bridge": {
                "codex_found": True,
                "codex_path": codex_bin,
                "command": base_cmd_for_error,
                "env": {
                    "CODEX_HOME": exec_env.get("CODEX_HOME", ""),
                    "TMPDIR": exec_env.get("TMPDIR", ""),
                },
                "returncode": -1,
                "duration_ms": int((time.time() - started) * 1000),
                "stdout_tail": stdout[-12000:],
                "stderr_tail": stderr[-8000:],
                "run_id": run_id,
                "timeout": True,
            },
        }
    except Exception as e:
        return {
            "ok": False,
            "status": "fail",
            "message": f"Codex 자동 수정 실행 오류: {e}",
            "generated_at": datetime.utcnow().isoformat(timespec="seconds"),
            "bridge": {
                "codex_found": True,
                "codex_path": codex_bin,
                "command": base_cmd_for_error,
                "env": {
                    "CODEX_HOME": exec_env.get("CODEX_HOME", ""),
                    "TMPDIR": exec_env.get("TMPDIR", ""),
                },
                "returncode": -1,
                "duration_ms": int((time.time() - started) * 1000),
                "stdout_tail": "",
                "stderr_tail": str(e),
                "run_id": run_id,
            },
        }

@app.get("/health")
def health():
    return {"ok": True, "v35_enabled": V35_ENABLED}

@app.get("/status")
def status() -> Dict[str, Any]:
    """현재 엔진/메모리/공식자료 인덱스 상태"""
    out: Dict[str, Any] = {"api": {"ok": True}}
    try:
        out["maestro"] = maestro.get_status()
    except Exception as e:
        out["maestro_error"] = str(e)
    # ... (omitted for brevity, keeping original logic if needed, but aliases are key)
    return out

# --- UI Compatibility: /api/* aliases (frontend expects these) ---
@app.get("/api/health")
def api_health():
    return health()

@app.get("/api/status")
def api_status():
    return status()


@app.post("/api/env/check")
def api_env_check():
    run = _run_backend_script("check_env.py", args=["--json"], timeout_sec=180)
    if run.get("result") is None:
        raise HTTPException(
            status_code=500,
            detail={
                "message": "check_env output parse failed",
                "returncode": run.get("returncode"),
                "stderr": run.get("stderr"),
                "stdout_tail": run.get("stdout"),
            },
        )
    return {
        "ok": run.get("ok", False),
        "status": "pass" if run.get("ok", False) else "fail",
        "returncode": run.get("returncode"),
        "result": run.get("result"),
        "stderr": run.get("stderr"),
    }


@app.post("/api/env/install")
def api_env_install(req: Optional[EnvInstallReq] = None):
    req = req or EnvInstallReq()
    args = ["--json"]
    if req.include_system_python:
        args.append("--include-system-python")
    if req.with_agent_stack:
        args.append("--with-agent-stack")
    run = _run_backend_script("install_env.py", args=args, timeout_sec=3600)
    if run.get("result") is None:
        raise HTTPException(
            status_code=500,
            detail={
                "message": "install_env output parse failed",
                "returncode": run.get("returncode"),
                "stderr": run.get("stderr"),
                "stdout_tail": run.get("stdout"),
            },
        )
    return {
        "ok": run.get("ok", False),
        "status": "pass" if run.get("ok", False) else "fail",
        "returncode": run.get("returncode"),
        "result": run.get("result"),
        "stderr": run.get("stderr"),
    }

@app.post("/api/chat")
def api_chat(req: ChatReq):
    return chat(req)

@app.get("/lenses")
def lenses() -> Dict[str, Any]:
    """렌즈(학문) 목록 확인"""
    try:
        return {"ok": True, "text": maestro.get_lenses_info()}
    except Exception as e:
        return {"ok": False, "error": str(e)}

@app.post("/chat")
def chat(req: ChatReq):
    msg = req.message.strip()
    pinned = (req.pinned or "").strip()
    file_content = pinned if pinned else None

    routing_data = _build_routing_data(msg)

    # Execute Maestro
    # In V35, Maestro might return a tuple or dict with pack info, but for now assuming text
    # Future TODO: Update Maestro to return IdeaPackageV1 directly
    answer = maestro.process(msg, file_content=file_content)

    run_id = str(uuid.uuid4())[:8]
    
    if V35_ENABLED:
        _save_v35_run(run_id=run_id, msg=msg, pinned=pinned, answer=answer, routing_data=routing_data)
        # Return simplified view for frontend (legacy compat) + envelope metadata
        return {
            "answer": answer, 
            "run_id": run_id, 
            "plan": {"label": routing_data.plan_label if routing_data is not None else "FAST → REASON → VERIFY → SYNTH"},
            "envelope_saved": True
        }
    else:
        payload = _save_legacy_run(run_id=run_id, msg=msg, answer=answer)
        return {"answer": answer, "run_id": run_id, "plan": payload["plan"]}

@app.get("/runs")
def list_runs() -> List[Dict[str, Any]]:
    out = []
    # Reads both legacy and v35 envelopes (compat)
    for p in sorted(RUNS_DIR.glob("*.json"), reverse=True):
        try:
            obj = json.loads(p.read_text(encoding="utf-8"))
            out.append(_to_run_summary(obj=obj, fallback_id=p.stem))
        except Exception:
            continue
    return out[:200]

@app.get("/runs/{run_id}")
def get_run(run_id: str) -> Dict[str, Any]:
    p = RUNS_DIR / f"{run_id}.json"
    if not p.exists():
        return {"error": "not_found"}
    return json.loads(p.read_text(encoding="utf-8"))

# [MVP] Manual Trigger for Daily Loop
class DailyReq(BaseModel):
    focus: str = "투자/자산"
    include_v34: bool = True

@app.post("/emergent/daily")
def trigger_daily_emergence(req: DailyReq):
    if not scheduler:
         return {"error": "Scheduler not initialized"}
    
    # Run in background via scheduler logic but immediately for now
    # Or start thread? For MVP, run sync to see valid response or use thread logic
    # Using scheduler.run_daily_job() which prints to stdout
    threading.Thread(target=scheduler.run_daily_job).start()
    return {"status": "triggered", "focus": req.focus}

@app.get("/ideas/recent")
def get_recent_ideas():
    if not vault: return {"error": "VaultDB not ready"}
    try:
        # Return outcomes + last 5 ideas
        return vault.get_recent_outcomes()
    except Exception as e:
        return {"error": str(e)}

# [V5] Outcome Management Endpoints
@app.get("/outcomes/pending")
def get_pending_outcomes():
    try:
        return outcome_engine.get_pending_evaluations()
    except Exception as e:
        return {"error": str(e)}

@app.post("/outcomes/resolve")
def resolve_outcome_endpoint(req: OutcomeResolveReq):
    try:
        outcome_engine.resolve_outcome(
            req.outcome_id, 
            req.result, 
            req.reason, 
            req.metrics
        )
        return {"status": "resolved", "id": req.outcome_id}
    except Exception as e:
        return {"error": str(e)}

@app.get("/v34/latest")
def get_v34_latest():
    """Verify v34 snapshot integration"""
    try:
        from polymath.adapters.screener_adapter import ScreenerAdapter
        adapter = ScreenerAdapter()
        snap = adapter.get_snapshot()
        if not snap:
            return {"status": "empty", "message": "No v34 output found"}
        return {"status": "ok", "snapshot": snap}
    except Exception as e:
        return {"error": str(e)}


@app.post("/v34/run")
def run_v34(req: V34RunReq):
    slot = (req.slot or "manual").strip().lower()
    if slot not in {"am", "pm", "manual"}:
        slot = "manual"

    # Prevent duplicate runs in progress
    with V34_RUN_LOCK:
        running = [jid for jid, j in V34_RUN_JOBS.items() if j.get("status") == "running"]
        if running:
            latest_running = V34_RUN_JOBS[running[-1]]
            return {
                "status": "already_running",
                "job_id": running[-1],
                "job": latest_running,
            }

    ts = int(time.time() * 1000)
    job_id = f"v34_{slot}_{ts}"
    with V34_RUN_LOCK:
        V34_RUN_JOBS[job_id] = {
            "job_id": job_id,
            "status": "queued",
            "slot": slot,
            "created_at": datetime.now().isoformat(timespec="seconds"),
        }
        _save_v34_run_jobs_unlocked()

    t = threading.Thread(target=_run_v34_job, args=(job_id, slot), daemon=True)
    t.start()
    return {"status": "started", "job_id": job_id}


@app.get("/v34/run/latest")
def v34_run_latest():
    with V34_RUN_LOCK:
        jobs = list(V34_RUN_JOBS.values())
    jobs.sort(key=lambda x: str(x.get("created_at", "")), reverse=True)
    return {
        "ok": True,
        "jobs": jobs[:20],
        "latest": jobs[0] if jobs else None,
        "summary": _build_v34_run_status_summary(jobs),
    }


@app.get("/v34/run/{job_id}")
def v34_run_status(job_id: str):
    with V34_RUN_LOCK:
        job = V34_RUN_JOBS.get(job_id)
    if not job:
        return {"error": "not_found", "job_id": job_id}
    return {"ok": True, "job": job}


@app.get("/results/latest")
def results_latest():
    return {"ok": True, "latest": _build_latest_results_payload()}


@app.get("/results/open")
def results_open(kind: str = Query(..., description="v34_xlsx|deepdive_json|deepdive_html|deepdive_xlsx|automl_latest|automl_archived|e2e_report")):
    allowed = {
        "v34_xlsx",
        "deepdive_json",
        "deepdive_html",
        "deepdive_xlsx",
        "automl_latest",
        "automl_archived",
        "e2e_report",
    }
    if kind not in allowed:
        raise HTTPException(status_code=400, detail=f"invalid kind: {kind}")
    p = _resolve_open_kind(kind)
    if not p:
        raise HTTPException(status_code=404, detail=f"no file for kind: {kind}")
    return FileResponse(str(p), filename=p.name)


def _build_v34_ops_snapshot(window_days: int = 7) -> Dict[str, Any]:
    now = datetime.now()
    since = now - timedelta(days=window_days)
    with V34_RUN_LOCK:
        jobs = list(V34_RUN_JOBS.values())
    recent = []
    failed = 0
    running = 0
    for j in jobs:
        created = _parse_iso_dt(j.get("created_at"))
        if created and created >= since:
            recent.append(j)
            status = str(j.get("status") or "").lower()
            if status == "failed":
                failed += 1
            if status in {"queued", "running"}:
                running += 1
    return {
        "window_days": window_days,
        "runs": len(recent),
        "failed_runs": failed,
        "fail_rate": round(failed / max(1, len(recent)), 4) if recent else 0.0,
        "inflight": running,
        "latest": sorted(recent, key=lambda x: str(x.get("created_at") or ""), reverse=True)[:5],
    }


@app.get("/ops/metrics/latest")
def ops_metrics_latest():
    return {
        "ok": True,
        "ops_monitor": get_ops_latest_metrics(window_days=7, limit=5000),
        "v34": _build_v34_ops_snapshot(window_days=7),
    }


@app.get("/api/ops/metrics/latest")
def api_ops_metrics_latest():
    return ops_metrics_latest()


@app.get("/startup/advisor")
def startup_advisor():
    return _build_startup_advisor_payload()


@app.get("/api/startup/advisor")
def api_startup_advisor():
    return startup_advisor()


@app.post("/startup/advisor/action")
def startup_advisor_action(req: StartupAdvisorActionReq):
    action = str(req.action or "").strip().lower()
    tool = str(req.tool or "").strip() or "global"
    allowed = {"snooze_today", "snooze_7d", "mute_tool", "unmute_tool", "dismiss_once"}
    if action not in allowed:
        raise HTTPException(status_code=400, detail=f"invalid action: {action}")
    state = _record_startup_advisor_action(action=action, tool=tool)
    return {
        "ok": True,
        "status": "pass",
        "action": action,
        "tool": tool,
        "state": {"tools": state.get("tools", {}) if isinstance(state, dict) else {}},
    }


@app.post("/api/startup/advisor/action")
def api_startup_advisor_action(req: StartupAdvisorActionReq):
    return startup_advisor_action(req)


@app.get("/devassist/diagnose")
def devassist_diagnose():
    return _build_dev_assist_payload(days=7)


@app.get("/api/devassist/diagnose")
def api_devassist_diagnose():
    return devassist_diagnose()


@app.get("/devassist/knowledge_audit")
def devassist_knowledge_audit():
    return _build_knowledge_storage_audit()


@app.get("/api/devassist/knowledge_audit")
def api_devassist_knowledge_audit():
    return devassist_knowledge_audit()


@app.get("/devassist/investment_candidates")
def devassist_investment_candidates():
    return _load_investment_candidate_board()


@app.get("/api/devassist/investment_candidates")
def api_devassist_investment_candidates():
    return devassist_investment_candidates()


@app.get("/devassist/investment_candidate_metrics")
def devassist_investment_candidate_metrics(limit: int = Query(default=120, ge=1, le=500)):
    return _build_investment_candidate_metrics_payload(limit=limit)


@app.get("/api/devassist/investment_candidate_metrics")
def api_devassist_investment_candidate_metrics(limit: int = Query(default=120, ge=1, le=500)):
    return devassist_investment_candidate_metrics(limit=limit)


@app.get("/devassist/investment_auto_judge_rules")
def devassist_investment_auto_judge_rules():
    return _load_investment_auto_judge_rules()


@app.get("/api/devassist/investment_auto_judge_rules")
def api_devassist_investment_auto_judge_rules():
    return devassist_investment_auto_judge_rules()


@app.post("/devassist/investment_candidates")
def devassist_save_investment_candidates(req: Optional[DevAssistInvestmentCandidateBoardSaveReq] = None):
    req = req or DevAssistInvestmentCandidateBoardSaveReq()
    return _save_investment_candidate_board(req.items, source="ui")


@app.post("/api/devassist/investment_candidates")
def api_devassist_save_investment_candidates(req: Optional[DevAssistInvestmentCandidateBoardSaveReq] = None):
    return devassist_save_investment_candidates(req)


@app.post("/devassist/investment_auto_judge_rules")
def devassist_save_investment_auto_judge_rules(req: Optional[DevAssistInvestmentAutoJudgeRulesSaveReq] = None):
    req = req or DevAssistInvestmentAutoJudgeRulesSaveReq()
    return _save_investment_auto_judge_rules(req.rules, req.applied_history, source="ui")


@app.post("/api/devassist/investment_auto_judge_rules")
def api_devassist_save_investment_auto_judge_rules(req: Optional[DevAssistInvestmentAutoJudgeRulesSaveReq] = None):
    return devassist_save_investment_auto_judge_rules(req)


@app.post("/devassist/verify_frontend")
def devassist_verify_frontend(req: Optional[DevAssistFrontendVerifyReq] = None):
    req = req or DevAssistFrontendVerifyReq()
    mode = str(req.mode or "quick").strip().lower() or "quick"
    timeout_sec = max(15, min(1800, int(req.timeout_sec or 480)))
    started = time.time()

    env = _frontend_verify_versions()
    frontend_ready = bool(env.get("frontend_exists")) and bool(env.get("package_json_exists"))
    node_ok = bool(((env.get("node") or {}).get("found")))
    npm_ok = bool(((env.get("npm") or {}).get("found")))
    setup_ok = frontend_ready and node_ok and npm_ok

    steps: List[Dict[str, Any]] = []
    summary: Dict[str, Any] = {
        "mode": mode,
        "frontend_ready": frontend_ready,
        "node_found": node_ok,
        "npm_found": npm_ok,
        "total_steps": 0,
        "passed_steps": 0,
        "failed_steps": 0,
        "stopped_after_failure": False,
        "issue_count": 0,
        "first_failed_step": "",
        "duration_ms": 0,
    }
    message = ""
    status = "pass"

    if not setup_ok:
        missing: List[str] = []
        if not bool(env.get("frontend_exists")):
            missing.append("frontend directory")
        if bool(env.get("frontend_exists")) and not bool(env.get("package_json_exists")):
            missing.append("frontend/package.json")
        if not node_ok:
            missing.append("node")
        if not npm_ok:
            missing.append("npm")
        status = "fail"
        message = f"프론트 검증 환경 미준비: {', '.join(missing)}"
    else:
        presets = _frontend_verify_presets(mode)
        summary["total_steps"] = len(presets)
        for idx, step in enumerate(presets):
            remaining = timeout_sec - int(time.time() - started)
            if remaining <= 5:
                steps.append(
                    {
                        "name": str(step.get("name") or f"step_{idx+1}"),
                        "cmd": [str(x) for x in list(step.get("cmd") or [])],
                        "cwd": str(_frontend_dir()),
                        "ok": False,
                        "returncode": -1,
                        "duration_ms": 0,
                        "stdout_tail": "",
                        "stderr_tail": f"verify session timeout budget exceeded ({timeout_sec}s)",
                        "issues": [],
                        "issue_count": 0,
                        "skipped": True,
                    }
                )
                summary["failed_steps"] = int(summary.get("failed_steps") or 0) + 1
                summary["stopped_after_failure"] = True
                if not summary["first_failed_step"]:
                    summary["first_failed_step"] = str(step.get("name") or f"step_{idx+1}")
                status = "fail"
                break
            row = _frontend_verify_run_step(step, timeout_override_sec=min(remaining, timeout_sec))
            steps.append(row)
            if row.get("ok"):
                summary["passed_steps"] = int(summary.get("passed_steps") or 0) + 1
            else:
                summary["failed_steps"] = int(summary.get("failed_steps") or 0) + 1
                if not summary["first_failed_step"]:
                    summary["first_failed_step"] = str(row.get("name") or step.get("name") or "")
                status = "fail"
                if idx < len(presets) - 1:
                    summary["stopped_after_failure"] = True
                break
        if status == "pass":
            message = "프론트 검증 통과"
        else:
            failed_name = str(summary.get("first_failed_step") or "verify")
            message = f"프론트 검증 실패: {failed_name}"

    issue_rows: List[Dict[str, Any]] = []
    issue_seen: set[str] = set()
    for step in steps:
        for item in list(step.get("issues") or []):
            if not isinstance(item, dict):
                continue
            row = {
                "step": str(step.get("name") or ""),
                "file": str(item.get("file") or ""),
                "line": int(item.get("line") or 0),
                "column": int(item.get("column") or 0),
                "code": str(item.get("code") or ""),
                "message": str(item.get("message") or "")[:500],
            }
            key = f"{row['step']}::{row['file']}::{row['line']}::{row['column']}::{row['code']}::{row['message']}"
            if key in issue_seen:
                continue
            issue_seen.add(key)
            issue_rows.append(row)
            if len(issue_rows) >= 50:
                break
        if len(issue_rows) >= 50:
            break

    summary["issue_count"] = len(issue_rows)
    summary["duration_ms"] = int((time.time() - started) * 1000)
    if summary["total_steps"] == 0:
        summary["total_steps"] = len(steps)

    return {
        "ok": status == "pass",
        "status": status,
        "mode": mode,
        "message": message,
        "generated_at": datetime.utcnow().isoformat(timespec="seconds"),
        "environment": env,
        "summary": summary,
        "steps": steps,
        "issues": issue_rows,
        "ui_hint": {
            "needs_node_install": not node_ok,
            "needs_npm_install": not npm_ok,
            "needs_frontend_deps_or_workspace": not frontend_ready,
            "restart_note": "프론트 파일 수정 후에는 보통 대화창 종료 재실행보다 핫리로드/새로고침을 먼저 확인하세요.",
        },
    }


@app.post("/api/devassist/verify_frontend")
def api_devassist_verify_frontend(req: Optional[DevAssistFrontendVerifyReq] = None):
    return devassist_verify_frontend(req)


@app.post("/devassist/codex_fix_frontend_verify")
def devassist_codex_fix_frontend_verify(req: Optional[DevAssistFrontendCodexFixReq] = None):
    req = req or DevAssistFrontendCodexFixReq()
    return _devassist_run_codex_fix_frontend_verify(req)


@app.post("/api/devassist/codex_fix_frontend_verify")
def api_devassist_codex_fix_frontend_verify(req: Optional[DevAssistFrontendCodexFixReq] = None):
    return devassist_codex_fix_frontend_verify(req)


@app.post("/devassist/codex_fix_run_error")
def devassist_codex_fix_run_error(req: Optional[DevAssistRunErrorCodexFixReq] = None):
    req = req or DevAssistRunErrorCodexFixReq()
    timeout_sec = max(60, min(3600, int(req.timeout_sec or 900)))
    request_context = _build_dev_assist_escalation_request_context(
        failed_command=req.failed_command,
        source_label=req.source_label,
    )
    packet = _build_dev_assist_escalation_packet(days=7, mode="fix_and_verify", request_context=request_context)
    bridge_req = DevAssistFrontendCodexFixReq(
        verify_mode="quick",
        timeout_sec=timeout_sec,
        auto_verify_after=False,
        issue_count=0,
        issues=[],
        prompt_override=_build_run_error_codex_fix_prompt(req, packet=packet),
    )
    res = _devassist_run_codex_fix_frontend_verify(bridge_req)
    if isinstance(res, dict):
        res["request"] = {
            "mode": "run_error_fix",
            "source_label": _clean_escalation_ctx_text(req.source_label, 120),
            "failed_command": _clean_escalation_ctx_text(req.failed_command, 500),
            "run_status": _clean_escalation_ctx_text(req.run_status, 48),
            "run_intent": _clean_escalation_ctx_text(req.run_intent, 64),
            "timeout_sec": timeout_sec,
            "force_local_only_default": POLYMATH_DEVASSIST_CODEX_LOCAL_ONLY,
            "local_provider_default": POLYMATH_DEVASSIST_CODEX_LOCAL_PROVIDER,
        }
        res["failure_digest"] = packet.get("failure_digest", {})
    return res


@app.post("/api/devassist/codex_fix_run_error")
def api_devassist_codex_fix_run_error(req: Optional[DevAssistRunErrorCodexFixReq] = None):
    return devassist_codex_fix_run_error(req)


@app.post("/devassist/recover")
def devassist_recover(req: Optional[DevAssistRecoverReq] = None):
    req = req or DevAssistRecoverReq()
    action = str(req.action or "auto_safe").strip().lower()
    dry_run = bool(req.dry_run)
    stale_minutes = max(1, min(24 * 60, int(req.stale_minutes or 20)))

    actions_taken: List[Dict[str, Any]] = []
    if action in {"auto_safe", "cleanup_stale_v34"}:
        cleaned = _cleanup_stale_v34_jobs(stale_minutes=stale_minutes, dry_run=dry_run)
        actions_taken.append({"action": "cleanup_stale_v34", "result": cleaned})
        if action == "auto_safe":
            probe = _devassist_probe_lmstudio(timeout_sec=3)
            actions_taken.append({"action": "probe_lmstudio", "result": probe})
    elif action == "probe_lmstudio":
        probe = _devassist_probe_lmstudio(timeout_sec=3)
        actions_taken.append({"action": "probe_lmstudio", "result": probe})
    elif action == "recover_lmstudio_soft":
        before = _devassist_probe_lmstudio(timeout_sec=3)
        launch = {"ok": False, "attempted": False, "message": "not needed"}
        if not bool(before.get("reachable")) and not dry_run:
            launch = _devassist_try_launch_lmstudio()
            # give the app a brief moment to boot and expose /v1/models
            time.sleep(2.0)
        after = _devassist_probe_lmstudio(timeout_sec=3)
        actions_taken.extend(
            [
                {"action": "probe_lmstudio_before", "result": before},
                {"action": "launch_lmstudio_soft", "result": launch},
                {"action": "probe_lmstudio_after", "result": after},
            ]
        )
    elif action == "load_lmstudio_models":
        load_res = _devassist_try_load_missing_lmstudio_models(dry_run=dry_run)
        actions_taken.append({"action": "load_lmstudio_models", "result": load_res})
    else:
        raise HTTPException(status_code=400, detail=f"invalid action: {action}")

    _probe_any = None
    _load_res_any = None
    for row in actions_taken:
        if not isinstance(row, dict):
            continue
        act_name = str(row.get("action") or "")
        if act_name in {"probe_lmstudio", "probe_lmstudio_after"} and isinstance(row.get("result"), dict):
            _probe_any = row.get("result")
        if act_name == "load_lmstudio_models" and isinstance(row.get("result"), dict):
            _load_res_any = row.get("result")
    _devassist_append_history(
        "recover",
        {
            "action": action,
            "dry_run": dry_run,
            "actions": [str((r or {}).get("action") or "") for r in actions_taken if isinstance(r, dict)],
            "action_count": len(actions_taken),
            "cleaned_v34_count": next(
                (int(((r or {}).get("result") or {}).get("count") or 0) for r in actions_taken if isinstance(r, dict) and str(r.get("action") or "") == "cleanup_stale_v34"),
                0,
            ),
            "lmstudio_reachable": bool((_probe_any or {}).get("reachable")) if isinstance(_probe_any, dict) else None,
            "lm_load_cooldown_blocked": bool((_load_res_any or {}).get("cooldown_blocked")) if isinstance(_load_res_any, dict) else False,
            "lm_load_ok_count": int((_load_res_any or {}).get("load_ok_count") or 0) if isinstance(_load_res_any, dict) else 0,
            "lm_load_fail_count": int((_load_res_any or {}).get("load_fail_count") or 0) if isinstance(_load_res_any, dict) else 0,
        },
    )

    return {
        "ok": True,
        "status": "pass",
        "action": action,
        "dry_run": dry_run,
        "actions_taken": actions_taken,
        "diagnose": _build_dev_assist_payload(days=7),
    }


@app.post("/api/devassist/recover")
def api_devassist_recover(req: Optional[DevAssistRecoverReq] = None):
    return devassist_recover(req)


@app.post("/devassist/suggest")
def devassist_suggest(req: Optional[DevAssistSuggestReq] = None):
    req = req or DevAssistSuggestReq()
    diag = _build_dev_assist_payload(days=7)
    raw_props = list(diag.get("l3_suggestions", []) or []) if isinstance(diag.get("l3_suggestions"), list) else []
    saved_props: List[Dict[str, Any]] = []
    for p in raw_props:
        if not isinstance(p, dict):
            continue
        row = dict(p)
        row.setdefault("proposal_id", f"dvp_{int(time.time()*1000)}_{len(saved_props)+1}")
        row.setdefault("mode", str(req.mode or "proposal_only"))
        saved_props.append(_devassist_save_proposal(row))
    return {
        "ok": True,
        "status": "pass",
        "mode": str(req.mode or "proposal_only"),
        "l3": {
            "status": "proposal_only",
            "proposals": saved_props,
            "restrictions": [
                "투자 핵심 로직 자동 변경 금지",
                "승인형 적용은 MVP에서 `.env` 저위험 제안 + 일부 UI/로깅 anchor 삽입만 허용",
                "대부분의 코드 패치 제안은 preview/검토용이며 자동 적용 차단",
            ],
        },
        "diagnose": {
            "findings": diag.get("findings", []),
            "error_class_counts": diag.get("error_class_counts", {}),
        },
    }


@app.post("/api/devassist/suggest")
def api_devassist_suggest(req: Optional[DevAssistSuggestReq] = None):
    return devassist_suggest(req)


@app.post("/devassist/apply_preview")
def devassist_apply_preview(req: DevAssistApplyPreviewReq):
    proposal = _devassist_load_proposal(req.proposal_id)
    preview = _devassist_validate_proposal_for_apply(proposal)
    return {
        "ok": True,
        "status": "pass",
        "proposal": {
            "proposal_id": proposal.get("proposal_id"),
            "title": proposal.get("title"),
            "scope": proposal.get("scope"),
            "risk": proposal.get("risk"),
            "targets": proposal.get("targets", []),
            "diff_preview": proposal.get("diff_preview", ""),
        },
        "preview": preview,
    }


@app.post("/api/devassist/apply_preview")
def api_devassist_apply_preview(req: DevAssistApplyPreviewReq):
    return devassist_apply_preview(req)


@app.post("/devassist/apply")
def devassist_apply(req: DevAssistApplyReq):
    if not req.confirm:
        raise HTTPException(status_code=400, detail="confirm=true required")
    proposal = _devassist_load_proposal(req.proposal_id)
    tx = _devassist_apply_proposal(proposal)
    return {
        "ok": True,
        "status": "pass",
        "tx": tx,
    }


@app.post("/api/devassist/apply")
def api_devassist_apply(req: DevAssistApplyReq):
    return devassist_apply(req)


@app.post("/devassist/rollback")
def devassist_rollback(req: Optional[DevAssistRollbackReq] = None):
    req = req or DevAssistRollbackReq()
    tx_id = str(req.tx_id or "last").strip() or "last"
    if tx_id == "last":
        found = _devassist_find_last_apply_tx()
        if not found:
            return {"ok": False, "status": "fail", "message": "no apply tx found"}
        tx_id = found
    result = _devassist_rollback_tx(tx_id)
    return {"ok": True, "status": "pass", **result}


@app.post("/api/devassist/rollback")
def api_devassist_rollback(req: Optional[DevAssistRollbackReq] = None):
    return devassist_rollback(req)


@app.get("/devassist/history")
def devassist_history():
    return _devassist_history(limit=40)


@app.get("/api/devassist/history")
def api_devassist_history():
    return devassist_history()


@app.get("/devassist/escalation_packet")
def devassist_escalation_packet(
    mode: str = Query("analyze"),
    failed_command: str = Query(""),
    source_label: str = Query(""),
    proposal_id: str = Query(""),
    preview_status: str = Query(""),
    apply_status: str = Query(""),
    repair_cycle_id: str = Query(""),
):
    request_context = _build_dev_assist_escalation_request_context(
        failed_command=failed_command,
        source_label=source_label,
        proposal_id=proposal_id,
        preview_status=preview_status,
        apply_status=apply_status,
        repair_cycle_id=repair_cycle_id,
    )
    return _build_dev_assist_escalation_packet(days=7, mode=mode, request_context=request_context)


@app.get("/api/devassist/escalation_packet")
def api_devassist_escalation_packet(
    mode: str = Query("analyze"),
    failed_command: str = Query(""),
    source_label: str = Query(""),
    proposal_id: str = Query(""),
    preview_status: str = Query(""),
    apply_status: str = Query(""),
    repair_cycle_id: str = Query(""),
):
    return devassist_escalation_packet(
        mode=mode,
        failed_command=failed_command,
        source_label=source_label,
        proposal_id=proposal_id,
        preview_status=preview_status,
        apply_status=apply_status,
        repair_cycle_id=repair_cycle_id,
    )

@app.get("/datasets")
def datasets() -> List[Dict[str, str]]:
    items = []
    for p in sorted(DATASETS_DIR.glob("*")):
        if p.is_file():
            kind = p.suffix.lstrip(".").lower() or "file"
            items.append({"name": p.name, "kind": kind})
    return items

# Serve frontend static files
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend" / "out"
NEXT_STATIC_DIR = FRONTEND_DIR / "_next" / "static"

print(f"[DEBUG] FRONTEND_DIR: {FRONTEND_DIR}")
print(f"[DEBUG] NEXT_STATIC_DIR: {NEXT_STATIC_DIR}")

# Serve index.html at root
@app.get("/")
def serve_root():
    index_file = FRONTEND_DIR / "index.html"
    if index_file.exists():
        return FileResponse(str(index_file))
    return {"error": "Frontend not found. Please run 'npm run build' in frontend directory."}

# Serve specific HTML pages for direct access
@app.get("/chat")
def serve_chat():
    f = FRONTEND_DIR / "chat.html"
    return FileResponse(str(f)) if f.exists() else FileResponse(str(FRONTEND_DIR / "index.html"))

@app.get("/insights")
def serve_insights():
    f = FRONTEND_DIR / "insights.html"
    return FileResponse(str(f)) if f.exists() else FileResponse(str(FRONTEND_DIR / "index.html"))

# Mount _next/static -> frontend/out/_next/static
if NEXT_STATIC_DIR.exists():
    try:
        app.mount("/_next/static", StaticFiles(directory=str(NEXT_STATIC_DIR)), name="next_static")
        print(f"[OK] Mounted /_next/static from {NEXT_STATIC_DIR}")
    except Exception as e:
        print(f"[ERROR] Failed to mount static files: {e}")
else:
    print(f"[WARN] Static directory not found: {NEXT_STATIC_DIR}")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
