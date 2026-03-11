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
from polymath.market_scope import get_markets_from_env
from polymath.market_snapshot import create_market_snapshot, build_market_snapshot_text
from polymath.v34_market_mapper import map_ticker_to_market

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
    answer = maestro.process(msg, file_content=file_content)

    run_id = str(uuid.uuid4())[:8]
    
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
    markets: Optional[str] = None  # 예: "KR,US" (비우면 env 기본값)
    per_market_champion: bool = True
    async_run: bool = False
    limit_per_market: int = 1
    pinned_context: Optional[str] = None

@app.post("/emergent/daily")
def trigger_daily_emergence(req: DailyReq):
    """
    [V9] Daily Emergence Runner (KR+US 지원)
    - 기본: markets=env(DAILY_IDEA_MARKETS / MARKET_SNAPSHOT_MARKETS) 또는 KR,US
    - per_market_champion=True면 시장별(KR/US)로 1개씩 Champion 생성
    - include_v34=True면 v34 엑셀 스냅샷을 Evidence로 주입
    - async_run=True면 백그라운드 스레드로 실행하고 run_id만 즉시 반환
    """
    if not maestro:
        return {"error": "Maestro not initialized"}

    # Resolve markets
    mk = None
    if req.markets:
        mk = tuple([m.strip().upper() for m in req.markets.split(",") if m.strip()])
    markets = mk or get_markets_from_env(default=("KR","US"))

    run_id = str(uuid.uuid4())[:8]

    def _run_sync() -> Dict[str, Any]:
        # 1) v34 snapshot (optional)
        v34_snapshot = {}
        if req.include_v34:
            try:
                from polymath.adapters.screener_adapter import ScreenerAdapter
                adapter = ScreenerAdapter()
                v34_snapshot = adapter.get_snapshot() or {}
            except Exception as e:
                v34_snapshot = {"error": str(e)}

        champions: Dict[str, Any] = {}

        # 2) Market-wise generation
        for m in markets:
            # Filter v34 top picks by market (if present)
            v34_m = {}
            if v34_snapshot and isinstance(v34_snapshot, dict) and v34_snapshot.get("top_picks"):
                tops = v34_snapshot.get("top_picks") or []
                filt = []
                for r in tops:
                    t = str(r.get("ticker") or r.get("Ticker") or "").strip()
                    if not t:
                        continue
                    if map_ticker_to_market(t) == m:
                        filt.append(r)
                v34_m = dict(v34_snapshot)
                v34_m["top_picks"] = filt

            # Market snapshot (Evidence Bundle)
            snap = create_market_snapshot(markets=(m,), include_v34=v34_m if v34_m else None)
            snap_text = build_market_snapshot_text(snap)

            pinned = (req.pinned_context or "").strip()
            pinned_block = f"\n\n[PINNED CONTEXT]\n{pinned}\n" if pinned else ""

            v34_hint = ""
            if v34_m and v34_m.get("top_picks"):
                tickers = []
                for r in (v34_m.get("top_picks") or [])[:3]:
                    tickers.append(str(r.get("ticker") or r.get("Ticker") or ""))
                tickers = [t for t in tickers if t]
                if tickers:
                    v34_hint = "\n\n[V34 SYSTEMATIC HINT]\n- " + ", ".join(tickers)

            prompt = f"""
[DAILY EMERGENT RUN]
- run_id: {run_id}_{m}
- focus: {req.focus}
- target_market: {m}

목표: {m} 시장을 대상으로, 경제적 가치가 있는 “투자 아이디어”를 {req.limit_per_market}개(가능하면 Champion 1개 중심) 매우 구체적·현실적·실천가능하게 제시하세요.

필수 출력 포맷:
1) 아이디어 요약(1문장)
2) 대상 자산/티커(정확히 1개) + 왜 이게 Champion인지(3줄)
3) 근거(최소 6개)  - 정량(지표/가격/스프레드/변동성) 3개 이상 + 정성(내러티브/촉매) 3개 이상
4) 실행 계획(진입/추가/손절/익절/기간/대체 시나리오)
5) 리스크(최소 6개) + 무효화 조건(명시적 트리거)
6) 검증 루틴(내일/1주/1달 체크리스트, 각 3개 이상)
7) 최신성 규칙: 아래 MARKET SNAPSHOT 또는 명시 URL 근거 없이 “오늘/현재 수치”를 단정하지 말고, 불확실하면 ABSTAIN.

제약:
- KR이면 한국 상장(코스피/코스닥 등), US이면 미국 상장(주식/ETF/채권/원자재/달러지수 등)만 선택.
- 투자 조언이 아니라 “가설+실행 플랜”으로 작성.

[MARKET SNAPSHOT]
{snap_text}
{v34_hint}
{pinned_block}
""".strip()

            # Generate via emergence pipeline if available
            try:
                if hasattr(maestro, "emergence") and hasattr(maestro.emergence, "generate"):
                    answer = maestro.emergence.generate(prompt)
                else:
                    answer = maestro.process(prompt)
            except Exception as e:
                answer = f"[ERROR] Generation failed for {m}: {e}"

            # Verify via Sentinel (Freshness Gate 포함)
            try:
                if hasattr(maestro, "sentinel") and hasattr(maestro.sentinel, "verify_response"):
                    vr = maestro.sentinel.verify_response(answer, user_query=prompt, context=snap_text)
                    if vr.get("should_abstain"):
                        answer = "ABSTAIN: 최신 근거가 부족하거나 시간민감 주장 검증이 불가합니다.\n\n" + answer
                    if hasattr(maestro.sentinel, "format_verification_footer"):
                        footer = maestro.sentinel.format_verification_footer(vr)
                        if footer:
                            answer = answer + footer
            except Exception:
                pass

            champions[m] = {
                "market": m,
                "snapshot_id": snap.get("snapshot_id"),
                "answer_markdown": answer,
                "v34_used": bool(v34_m and v34_m.get("top_picks")),
            }

            # Persist minimal to Runs + Vault
            try:
                daily_payload = {
                    "run_id": f"{run_id}_{m}",
                    "created_at": datetime.now().isoformat(),
                    "focus": req.focus,
                    "market": m,
                    "snapshot_id": snap.get("snapshot_id"),
                    "answer_markdown": answer,
                    "v34_snapshot": v34_m if v34_m else None,
                }
                (RUNS_DIR / f"daily_{run_id}_{m}.json").write_text(json.dumps(daily_payload, ensure_ascii=False, indent=2), encoding="utf-8")

                if vault:
                    vault.save_run(f"{run_id}_{m}", req.focus)
                    if v34_m:
                        vault.save_v34_snapshot(f"{run_id}_{m}", v34_m)

                    idea_obj = {
                        "id": f"daily_{run_id}_{m}_champion",
                        "title": f"Daily Champion ({m}) - {req.focus}",
                        "market": m,
                        "snapshot_id": snap.get("snapshot_id"),
                        "answer_markdown": answer,
                        "created_at": datetime.now().isoformat(),
                    }
                    vault.save_idea(idea_obj, run_id=f"{run_id}_{m}")
            except Exception:
                pass

        return {"status": "ok", "run_id": run_id, "markets": list(markets), "champions": champions}

    if req.async_run:
        def _bg():
            try:
                _run_sync()
            except Exception as e:
                print(f"[Daily] async run error: {e}")
        threading.Thread(target=_bg, daemon=True).start()
        return {"status": "triggered", "run_id": run_id, "markets": list(markets)}

    return _run_sync()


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