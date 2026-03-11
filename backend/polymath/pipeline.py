# -*- coding: utf-8 -*-
"""FAST→REASON→VERIFY→SYNTH 실행 파이프라인(Option 1 UI용).

- FAST: Groq(가능 시)로 초안/구조
- REASON: DeepSeek(로컬 Ollama)로 가설/추론
- VERIFY: Sentinel(critic/verifier)로 환각/과신 점검
- SYNTH: Gemini(가능 시)로 최종 종합, 아니면 로컬 fallback

DeepSeek 정책(노메모리/레드액션)은 ProviderPolicy 레이어로 제공됩니다.
"""
from __future__ import annotations
import time, json, uuid, datetime
from pathlib import Path
from typing import Dict, Any, List, Optional

from .groq_oracle import GroqOracle
from .cloud_oracle import CloudOracle
from .local_oracle import LocalOracle
from .deepseek_oracle import DeepSeekOracle
from .alchemist import Alchemist
from .sentinel import Sentinel
from .engine_router import EngineRouter, create_oracle_getter
from .provider_policy import ProviderPolicy
from .sensitivity_classifier import classify
from .redactor import redact

def _now_iso():
    return datetime.datetime.now().isoformat(timespec="seconds")

def _ensure_runs_dir(root: Path) -> Path:
    runs = root / "vault" / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    return runs

def create_default_stack(project_root: Optional[Path] = None) -> Dict[str, Any]:
    project_root = project_root or Path(__file__).parent.parent
    # instantiate
    local = LocalOracle()
    fast = GroqOracle()
    synth = CloudOracle()
    reasoner = DeepSeekOracle()

    # oracle mapping with fallback handled at call-time
    oracles = {"local": local, "fast": fast, "synth": synth, "reasoner": reasoner, "verifier": local}
    getter = create_oracle_getter(oracles)

    # agents
    alchemist = Alchemist(oracle_getter=getter)
    sentinel = Sentinel(oracle_getter=getter)

    router = EngineRouter(oracles=oracles)
    policy = ProviderPolicy()

    return {"project_root": project_root, "oracles": oracles, "oracle_getter": getter, "alchemist": alchemist, "sentinel": sentinel, "router": router, "policy": policy}

def _safe_generate(oracle, prompt: str, system_prompt: str = "", temperature: float = 0.3, image_path: str = None) -> str:
    try:
        if hasattr(oracle, "is_available") and not oracle.is_available():
            return ""
        return oracle.generate(prompt, image_path=image_path, system_prompt=system_prompt, temperature=temperature)
    except TypeError:
        # 일부 오라클은 image_path/system_prompt를 안 받을 수 있음
        try:
            return oracle.generate(prompt, temperature=temperature)
        except Exception:
            return ""
    except Exception:
        return ""

def run_polymath_pipeline(
    stack: Dict[str, Any],
    user_input: str,
    chat_history: Optional[List[Dict[str, str]]] = None,
    file_context: str = "",
    mode: str = "대화"
) -> Dict[str, Any]:
    project_root: Path = stack["project_root"]
    router: EngineRouter = stack["router"]
    alchemist: Alchemist = stack["alchemist"]
    sentinel: Sentinel = stack["sentinel"]
    oracles: Dict[str, Any] = stack["oracles"]
    policy: ProviderPolicy = stack["policy"]

    chat_history = chat_history or []
    sensitivity = classify(user_input + "\n" + (file_context or ""))
    plan = router.plan(user_input, mode=mode, sensitivity=sensitivity)

    # Prepare context (no memory to DeepSeek remote; current DeepSeek is local, but keep the hook)
    context_block = ""
    if file_context:
        context_block = f"\n\n[첨부/컨텍스트]\n{file_context[:12000]}"

    t0 = time.time()
    stages = []

    # FAST
    fast_oracle = oracles.get("fast") if getattr(oracles.get("fast"), "is_available", lambda: False)() else oracles.get("local")
    fast_prompt = f"""너는 'FAST' 초안 작성기다. 아래 사용자 요청을 빠르게 구조화하라.
- 5~10줄 내로 문제정의/요구사항/핵심포인트를 정리
- 불확실하면 질문 후보를 3개까지 제시(질문만 나열)

[사용자 입력]
{user_input}
{context_block}
"""
    s = time.time()
    fast_out = _safe_generate(fast_oracle, fast_prompt, temperature=0.2)
    stages.append({"stage":"FAST","ms": int((time.time()-s)*1000), "engine": fast_oracle.__class__.__name__})

    # REASON
    reason_oracle = oracles.get("reasoner") if getattr(oracles.get("reasoner"), "is_available", lambda: False)() else oracles.get("local")
    # alchemist uses oracle_getter("reasoner")
    s = time.time()
    try:
        hypotheses = alchemist.generate_hypotheses(topic=user_input, n=5)
    except Exception as e:
        hypotheses = [{"error": str(e), "lens": "Fallback"}]
    stages.append({"stage":"REASON","ms": int((time.time()-s)*1000), "engine": reason_oracle.__class__.__name__})

    # VERIFY
    verifier_oracle = oracles.get("verifier") if getattr(oracles.get("verifier"), "is_available", lambda: True)() else oracles.get("local")
    s = time.time()
    verify_text = f"""[FAST 초안]\n{fast_out}\n\n[가설/추론]\n{hypotheses}\n"""
    verify = sentinel.check_for_hallucination(verify_text)
    stages.append({"stage":"VERIFY","ms": int((time.time()-s)*1000), "engine": verifier_oracle.__class__.__name__})

    # SYNTH
    synth_oracle = oracles.get("synth") if getattr(oracles.get("synth"), "is_available", lambda: False)() else (oracles.get("local") if getattr(oracles.get("local"), "is_available", lambda: True)() else oracles.get("fast"))
    s = time.time()
    synth_prompt = f"""너는 'SYNTH' 최종 종합자다. 아래 정보를 바탕으로, 사용자에게 실행 가능한 최종 답을 작성하라.
원칙:
- 근거 부족/불확실은 명시하고 가정/추정으로 라벨링
- 단계별 제안(추천 UI/기능)은 우선순위/도입 난이도/효과를 함께 제시
- 필요하면 간결한 표(텍스트)로 정리

[사용자 입력]
{user_input}

[FAST 초안]
{fast_out}

[REASON: 가설/아이디어]
{hypotheses}

[VERIFY: 점검 결과]
{json.dumps(verify, ensure_ascii=False, indent=2) if isinstance(verify, dict) else str(verify)}

{context_block}
"""
    final_answer = _safe_generate(synth_oracle, synth_prompt, temperature=0.35)
    stages.append({"stage":"SYNTH","ms": int((time.time()-s)*1000), "engine": synth_oracle.__class__.__name__})

    run_id = str(uuid.uuid4())[:8]
    run = {
        "run_id": run_id,
        "ts": _now_iso(),
        "mode": mode,
        "sensitivity": sensitivity,
        "plan": plan.to_dict(),
        "input": user_input,
        "file_context_present": bool(file_context),
        "outputs": {
            "fast": fast_out,
            "hypotheses": hypotheses,
            "verify": verify,
            "final": final_answer
        },
        "stages": stages,
    }

    runs_dir = _ensure_runs_dir(project_root)
    (runs_dir / f"{run_id}.json").write_text(json.dumps(run, ensure_ascii=False, indent=2), encoding="utf-8")
    return run

def list_runs(project_root: Optional[Path] = None) -> List[Dict[str, Any]]:
    project_root = project_root or Path(__file__).parent.parent
    runs_dir = _ensure_runs_dir(project_root)
    out = []
    for p in sorted(runs_dir.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True):
        try:
            out.append(json.loads(p.read_text(encoding="utf-8")))
        except Exception:
            continue
    return out

def load_run(project_root: Optional[Path], run_id: str) -> Dict[str, Any]:
    project_root = project_root or Path(__file__).parent.parent
    p = (project_root / "vault" / "runs" / f"{run_id}.json")
    return json.loads(p.read_text(encoding="utf-8"))
