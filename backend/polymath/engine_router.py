import os
from typing import Dict, Any, Optional
from types import SimpleNamespace

class EngineRouter:
    def __init__(self, config: Optional[Dict[str, Any]] = None, oracles: Optional[Dict[str, Any]] = None, **kwargs):
        # LM Studio OpenAI-compat Server URL
        self.base_url = os.getenv("LMSTUDIO_BASE_URL", "http://127.0.0.1:1234/v1").rstrip("/")

        # Model IDs (must match loaded models in LM Studio)
        # Force Single Mode via .env or default to 32b
        self.models = {
            "learner": os.getenv("LMSTUDIO_LEARNER_MODEL", "qwen/qwen3-30b-a3b-2507"),
            "builder": os.getenv("LMSTUDIO_BUILDER_MODEL", "qwen/qwen3-30b-a3b-2507"), 
            "auditor": os.getenv("LMSTUDIO_AUDITOR_MODEL", "qwen/qwen3-30b-a3b-2507"),
            "reasoner": os.getenv("LMSTUDIO_REASONER_MODEL", os.getenv("LMSTUDIO_AUDITOR_MODEL", "qwen/qwen3-30b-a3b-2507")),
            "vision": os.getenv("LMSTUDIO_VISION_MODEL", "llava-v1.5-7b-llamafile"),
        }
        
        # Keep legacy init for compatibility if needed
        self.config = config or {}
        self.oracles = dict(oracles or {})
        # Legacy kwargs injection (cloud/flash/local)
        for key in ["cloud", "flash", "local"]:
            if key in kwargs and kwargs[key] is not None:
                self.oracles[key] = kwargs[key]

    def route(self, mode: str, user_input: str = "") -> dict:
        """
        Maps API 'mode' (build/audit/idea) to Engine Configuration
        """
        if mode == "idea":
            return {
                "role": "Learner", 
                "base_url": self.base_url, 
                "model": self.models["learner"], 
                "temperature": 0.3
            }
        if mode == "audit":
            return {
                "role": "Auditor", 
                "base_url": self.base_url, 
                "model": self.models["auditor"], 
                "temperature": 0.0, # Auditor needs deterministic logic
            }
        
        if mode == "EMERGENCE_INVEST":
            # [NEW] 창발 투자 파이프라인 전용 라우팅
            # Builder와 Auditor가 모두 필요하지만, 기본 진입점은 Builder
            return {
                "role": "Builder",
                "base_url": self.base_url,
                "model": self.models["builder"], # Qwen-32B
                "auditor_model": self.models["auditor"], # DeepSeek-R1-Distill
                "temperature": 0.2, # 약간의 창의성 허용
            }

        # default: build
        return {
            "role": "Builder", 
            "base_url": self.base_url, 
            "model": self.models["builder"], 
            "temperature": 0.1,
            "code_paths": ["./"] # Builder allows reading code
        }

    def plan(self, user_input: str):
        text = (user_input or "").lower()
        mode = "idea" if any(k in text for k in ["투자", "아이디어", "emergent", "창발"]) else "build"
        route = self.route(mode, user_input)
        step_engine = str(route.get("role", "Builder")).lower()
        return SimpleNamespace(mode=mode, steps=[SimpleNamespace(engine=step_engine)])

    def get_status(self) -> Dict[str, Any]:
        """
        Returns availability status for all engines
        """
        def _available(obj: Any) -> bool:
            if obj is None:
                return False
            fn = getattr(obj, "is_available", None)
            if callable(fn):
                try:
                    return bool(fn())
                except Exception:
                    return False
            return True

        learner_obj = self.oracles.get("learner")
        builder_obj = self.oracles.get("builder")
        auditor_obj = self.oracles.get("auditor")
        reasoner_obj = self.oracles.get("reasoner")
        vision_obj = self.oracles.get("vision")
        return {
            "engines": {
                "learner": {"available": _available(learner_obj), "model": self.models["learner"]},
                "builder": {"available": _available(builder_obj), "model": self.models["builder"]},
                "auditor": {"available": _available(auditor_obj), "model": self.models["auditor"]},
                "reasoner": {"available": _available(reasoner_obj), "model": self.models["reasoner"]},
                "vision": {"available": _available(vision_obj), "model": self.models["vision"]},
            }
        }

def create_oracle_getter(oracles: Dict[str, Any]):
    oracle_map = dict(oracles or {})

    alias = {
        "reasoner": ["reasoner", "auditor", "cloud", "local"],
        "verifier": ["verifier", "auditor", "cloud", "local"],
        "synth": ["synth", "builder", "cloud", "local"],
        "fast": ["fast", "flash", "local"],
        "local": ["local"],
        "builder": ["builder", "cloud", "local"],
        "auditor": ["auditor", "cloud", "local"],
        "learner": ["learner", "builder", "cloud", "local"],
        "vision": ["vision", "cloud", "local"],
        "cloud": ["cloud", "local"],
        "flash": ["flash", "local"],
    }

    def _get(role: str):
        key = (role or "").strip().lower()
        candidates = alias.get(key, [key, "local", "cloud"])
        for cand in candidates:
            if cand in oracle_map and oracle_map[cand] is not None:
                return oracle_map[cand]
        return None

    return _get
