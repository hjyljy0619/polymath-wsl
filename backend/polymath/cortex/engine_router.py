# -*- coding: utf-8 -*-
"""EngineRouter: 역할 기반 엔진 라우팅(FAST/REASON/VERIFY/SYNTH).

이 번들에서는 '실행 가능 + 확장 용이'를 우선으로 최소 구현을 제공합니다.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
from typing import Dict, Any, Callable, List, Optional
import time

@dataclass
class Step:
    name: str
    role: str
    provider: str
    notes: str = ""

@dataclass
class Plan:
    steps: List[Step]
    sensitivity: str = "public"
    mode: str = "대화"

    def to_dict(self) -> Dict[str, Any]:
        return {"sensitivity": self.sensitivity, "mode": self.mode, "steps": [asdict(s) for s in self.steps]}

def create_oracle_getter(oracles: Dict[str, Any]) -> Callable[[str], Any]:
    """role -> oracle 인스턴스 매핑"""
    def _get(role: str):
        # canonicalize
        role = (role or "").lower()
        if role in ("fast", "draft"):
            return oracles.get("fast") or oracles.get("local")
        if role in ("reasoner", "reason", "hypothesis"):
            return oracles.get("reasoner") or oracles.get("local")
        if role in ("verifier", "verify", "critic"):
            return oracles.get("verifier") or oracles.get("local")
        if role in ("synth", "synthesizer", "final"):
            return oracles.get("synth") or oracles.get("local")
        return oracles.get("local") or next(iter(oracles.values()))
    return _get

class EngineRouter:
    def __init__(self, oracles: Dict[str, Any], policy: Optional[Any] = None):
        self.oracles = oracles
        self.policy = policy

    def get_status(self) -> Dict[str, Any]:
        engines = {}
        for k, o in self.oracles.items():
            try:
                available = bool(getattr(o, "is_available", lambda: True)())
            except Exception:
                available = False
            engines[k] = {"available": available, "class": o.__class__.__name__}
        return {"engines": engines}

    def plan(self, user_input: str, mode: str = "대화", sensitivity: str = "auto") -> Plan:
        # Sensitivity handled by policy layer outside if needed; keep simple here.
        sens = "public" if sensitivity in (None, "auto") else sensitivity
        steps = [
            Step(name="FAST", role="fast", provider="fast", notes="빠른 초안/아웃라인"),
            Step(name="REASON", role="reasoner", provider="reasoner", notes="가설/추론"),
            Step(name="VERIFY", role="verifier", provider="verifier", notes="주장/논리 점검"),
            Step(name="SYNTH", role="synth", provider="synth", notes="최종 종합"),
        ]
        return Plan(steps=steps, sensitivity=sens, mode=mode)
