from __future__ import annotations
import os

# Load environment variables from .env file
try:
    from dotenv import load_dotenv
    load_dotenv()
    print("[OK] .env loaded")
except ImportError:
    print("[WARN] python-dotenv not installed")

import json, uuid
from pathlib import Path
from typing import Optional, Dict, Any, List
from datetime import datetime

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel

# Polymath core
from polymath.maestro import Maestro
from polymath.outcome_engine import outcome_engine # [V5]
from polymath.api_snapshot import router as snapshot_router # [V6]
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
RUNS_DIR.mkdir(parents=True, exist_ok=True)
DATASETS_DIR.mkdir(parents=True, exist_ok=True)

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

app.include_router(snapshot_router) # [V6]

# Keep a single Maestro instance to preserve memory/proposals across requests
print("[DEBUG] Main: Initializing Maestro Instance...")
try:
    maestro = Maestro(project_root=BASE_DIR)
    print("[DEBUG] Main: Maestro Instance Ready!")
except Exception as e:
    print(f"[ERROR] Main: Maestro Init Failed: {e}")
    raise e

# [MVP] Initialize Daily Scheduler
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
    session_id: Optional[str] = None
    markets: Optional[List[str]] = None

# [V5] Outcome Models
class OutcomeResolveReq(BaseModel):
    outcome_id: int
    result: str
    reason: str
    metrics: Optional[Dict[str, Any]] = None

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
    try:
        if hasattr(maestro, "memory") and hasattr(maestro.memory, "get_stats"):
            out["memory"] = maestro.memory.get_stats()
    except Exception as e:
        out["memory_error"] = str(e)
    try:
        if hasattr(maestro, "memory") and hasattr(maestro.memory, "get_dataset_stats"):
            out["datasets_index"] = maestro.memory.get_dataset_stats()
    except Exception as e:
        out["datasets_index_error"] = str(e)
    return out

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

    session_id = (req.session_id or "").strip() or "default"
    markets = req.markets if req.markets else None

    # Augment pinned context with persistent chat memory + latest market snapshot (if available)
    extra_parts = []
    if vault:
        try:
            chat_ctx = vault.get_chat_context(session_id=session_id, n_recent=8)
            if chat_ctx:
                extra_parts.append("[대화기억]\n" + chat_ctx)
        except Exception:
            pass
        try:
            snap = vault.get_latest_market_snapshot(markets=markets)
            if snap:
                # keep it bounded for prompt budget
                snap_text = json.dumps(snap, ensure_ascii=False)[:2500]
                extra_parts.append("[시장스냅샷]\n" + snap_text)
        except Exception:
            pass

    if extra_parts:
        extra_context = "\n\n".join(extra_parts)
        file_content = (file_content + "\n\n" + extra_context) if file_content else extra_context


    # V35Envelope Routing
    routing_data = RunRoutingV1(intent="chat", plan_label="FAST → REASON → VERIFY → SYNTH")
    
    # Try legacy planning hook (optional)
    try:
        p = maestro.engine_router.plan(msg)
        routing_data.plan_label = "FAST → REASON → VERIFY → SYNTH" # or p description
        routing_data.engines = [s.engine for s in p.steps]
        # Also capture mode logic if available
        if hasattr(p, 'mode'):
             # Map mode to intent maybe?
             pass 
    except Exception:
        pass

    # Execute Maestro
    # In V35, Maestro might return a tuple or dict with pack info, but for now assuming text
    # Future TODO: Update Maestro to return IdeaPackageV1 directly
    try:
        answer = maestro.process(msg, file_content=file_content, session_id=session_id)
    except TypeError:
        # backward compatibility
        answer = maestro.process(msg, file_content=file_content)

    run_id = str(uuid.uuid4())[:8]

    # Persist chat turn to VaultDB (best-effort)
    if vault:
        try:
            vault.save_chat_turn(session_id=session_id, user_message=msg, assistant_message=answer, meta={"markets": markets})
        except Exception:
            pass

    
    # Create Default Empty Package if not provided by Maestro
    # ideally maestro integration will provide this. 
    # For now, we wrap the text.
    default_pack = IdeaPackageV1(
        evidence=EvidenceBundleV1(items=[]),
        idea_cards=[],
        gate_report=None
    )
    
    if V35_ENABLED:
        # Wrap in RunEnvelopeV1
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
        
        # Save as Run Envelope JSON
        (RUNS_DIR / f"{run_id}.json").write_text(envelope.model_dump_json(indent=2), encoding="utf-8")
        
        # Return simplified view for frontend (legacy compat) + envelope metadata
        return {
            "answer": answer, 
            "run_id": run_id, 
            "plan": {"label": routing_data.plan_label},
            "envelope_saved": True
        }
    else:
        # Legacy Fallback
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
        return {"answer": answer, "run_id": run_id, "plan": payload["plan"]}

@app.get("/runs")
def list_runs() -> List[Dict[str, Any]]:
    out = []
    # Reads both legacy and v35 envelopes (compat)
    for p in sorted(RUNS_DIR.glob("*.json"), reverse=True):
        try:
            obj = json.loads(p.read_text(encoding="utf-8"))
            
            # V35 Detection
            if "schema_version" in obj and obj["schema_version"] == "run_envelope.v1":
                 out.append({
                     "id": obj["run_id"], 
                     "timestamp": obj["created_at"], 
                     "message": obj["input"]["user_message"],
                     "v35": True
                 })
            else:
                # Legacy
                out.append({
                    "id": obj.get("id", p.stem), 
                    "timestamp": obj.get("timestamp", ""), 
                    "message": obj.get("message", "")
                })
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
    markets: Optional[List[str]] = None

@app.post("/emergent/daily")
def trigger_daily_emergence(req: DailyReq):
    markets = req.markets if req.markets else None

    # Prefer synchronous Maestro pipeline (returns structured result)
    try:
        if hasattr(maestro, "run_daily_emergence"):
            result = maestro.run_daily_emergence(focus=req.focus, include_v34=req.include_v34, markets=markets)
            return {"status": "ok", "focus": req.focus, "markets": markets, "result": result}
    except Exception as e:
        print(f"[WARN] run_daily_emergence failed: {e}")

    # Fallback: background scheduler trigger
    if not scheduler:
        return {"error": "Scheduler not initialized"}
    threading.Thread(target=scheduler.run_daily_job).start()
    return {"status": "triggered", "focus": req.focus, "markets": markets}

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

import threading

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
    uvicorn.run(app, host="127.0.0.1", port=8000)