# -*- coding: utf-8 -*-
"""
Polymath - 초학문적 천재 AI
Maestro: 통합 오케스트레이션 (v4.1 - Response Quality)

변경사항 v4.1:
- Quick/Deep 분석 깊이 모드 추가
- Sentinel 응답 검증 강화 (verify_response)
- 기억 질문 특별 처리 (이름, 선호도)
- 사용자 프로필 우선 주입
- 대화 맥락 턴 수 증가 (3 -> 5)

변경사항 v3.0:
- 역할 기반 오라클 라우팅 추가 (Reasoner/Builder/Auditor/Learner/Vision)
- EngineRouter 추가 (4역할 분리: Reasoner/Synthesizer/Fast/Local)
- oracle_getter 패턴 적용 (Alchemist/Sentinel)
- Frame Selector 통합 (문제별 Top 3-7 렌즈 선택)
"""

import json
import datetime
import os
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# === 분석 깊이 모드 설정 (v4.1 - Response Quality) ===
ANALYSIS_DEPTH = {
    "quick": {
        "lens_words": 50,      # 각 렌즈당 최대 단어 수
        "max_lenses": 3,       # 최대 렌즈 수
        "description": "빠르고 간결한 응답"
    },
    "deep": {
        "lens_words": 300,     # 각 렌즈당 최대 단어 수
        "max_lenses": 5,       # 최대 렌즈 수
        "description": "상세하고 깊이 있는 분석"
    }
}

# Deep 모드 트리거 키워드
DEEP_MODE_KEYWORDS = [
    "자세히", "깊이", "상세하게", "상세히", "심층", "디테일",
    "deep", "detailed", "in-depth", "thorough"
]

# 로컬 모듈 임포트
# 로컬 모듈 임포트
from .local_oracle import LocalOracle
from .cloud_oracle import CloudOracle
from .groq_oracle import GroqOracle
from .lmstudio_oracle import (
    LMStudioOracle,
    create_builder_oracle,
    create_auditor_oracle,
    create_learner_oracle,
    create_reasoner_oracle,
    create_vision_oracle,
)  # 3-Model Architecture
from .engine_router import EngineRouter, create_oracle_getter  # NEW!
from .memory_palace import MemoryPalace
from .file_reader import FileReader
from .alchemist import Alchemist
from .sentinel import Sentinel
from .conversation_memory import ConversationMemory
from .search_tool import SearchTool
from .logic_core import LogicCore
from .insight_extractor import InsightExtractor
from .knowledge_synthesizer import KnowledgeSynthesizer
from .file_writer import FileWriter
from .intent_classifier import IntentClassifier
from .emergence.pipeline import EmergencePipeline  # NEW!
from .emergence.investment_pipeline import EmergenceInvestPipeline # [NEW] Investment Pipeline
from .vault_db import vault
from .emergence.fallback_foundry import FallbackFoundry
from .news.rss_collector import RSSCollector
from .news.theme_cluster import top3_by_scope
from .research.evidence_bundle import build_evidence_bundle, summarize_evidence
from .research.v34_ingest import ingest_latest as v34_ingest_latest

from .agents import ChatAgent, AnalysisAgent, TranslationAgent  # NEW v4.0!
from .idea_store import IdeaStore
from .contracts import IdeaCard, EvidenceBundle, EvidenceItem
from .gates_v35 import ValidatedGatePipeline, EvidenceBundleV1, IdeaCardV1
from .diversity_matcher import select_pairs
from .feedback_learner import FeedbackLearner
from .prompt_improver import PromptImprover


class Maestro:
    """
    마에스트로 v3.0 - 초학문적 천재 AI 오케스트라 지휘자
    
    역할 기반 엔진 구조:
    - Reasoner/Builder/Auditor/Learner/Vision (LM Studio)
    - Cloud/Fast/Local (백업)
    """
    
    def __init__(self, project_root: Path = None):
        if project_root is None:
            project_root = Path(__file__).parent.parent
        else:
            project_root = Path(project_root)

        self.project_root = project_root.resolve()
        self.dna_path = self.project_root / "dna"
        self.spells_path = self.project_root / "spells"
        
        # === 1. LLM 엔진 초기화 (4종) ===
        print("[DEBUG] Maestro: Init Oracles...")
        self.local_oracle = LocalOracle()
        self.cloud_oracle = CloudOracle()
        self.groq_oracle = GroqOracle()
        self.logic = LogicCore()
        
        # === LM Studio 3-Model Architecture ===
        try:
            self.builder_oracle = create_builder_oracle()   # Qwen 32B (코딩/구현)
            self.auditor_oracle = create_auditor_oracle()   # DeepSeek 32B (감리/검증)
            self.learner_oracle = create_learner_oracle()   # Qwen 14B (진화/학습)
            self.reasoner_oracle = create_reasoner_oracle()  # 역할 기반 추론
            self.vision_oracle = create_vision_oracle()      # 이미지 해석
            print("[OK] LM Studio 3-Model Architecture initialized")
            try:
                self._warmup_lmstudio_roles()
            except Exception as e:
                print(f"[WARN] LM Studio warmup skipped: {e}")
        except Exception as e:
            print(f"[WARN] LM Studio not available, using fallbacks: {e}")
            self.builder_oracle = self.cloud_oracle
            self.auditor_oracle = self.cloud_oracle
            self.learner_oracle = self.local_oracle
            self.reasoner_oracle = self.cloud_oracle
            self.vision_oracle = self.cloud_oracle
        
        # Engine Router 초기화 (역할 기반 라우팅)
        self.engine_router = EngineRouter(
            cloud=self.cloud_oracle,
            flash=self.groq_oracle,
            local=self.local_oracle,
            # [NEW] LM Studio Oracles Injection for Execution
            oracles={
                "builder": self.builder_oracle,
                "auditor": self.auditor_oracle,
                "learner": self.learner_oracle,
                "reasoner": self.reasoner_oracle,
                "vision": self.vision_oracle,
                "local": self.local_oracle,
                "cloud": self.cloud_oracle
            }
        )
        
        # oracle_getter 생성 (Alchemist/Sentinel용)
        # create_oracle_getter는 Dict[str, Oracle]을 받아야 함
        self._oracle_getter = create_oracle_getter({
            "reasoner": self.reasoner_oracle,
            "verifier": self.cloud_oracle,
            "synth": self.cloud_oracle,
            "fast": self.groq_oracle,
            "local": self.local_oracle,
            "vision": self.vision_oracle,
            # LM Studio 3-Model Architecture
            "builder": self.builder_oracle,    # Qwen 32B (코딩/구현)
            "auditor": self.auditor_oracle,    # DeepSeek 32B (감리/검증)
            "learner": self.learner_oracle     # Qwen 14B (진화/학습)
        })
        
        # 기본 활성 엔진 설정 (Groq > Cloud > Local)
        self.active_engine = "local"
        if self.groq_oracle.is_available():
            self.active_engine = "flash"
        elif self.cloud_oracle.is_available():
            self.active_engine = "cloud"
        
        # Reasoner 상태 출력
        if self.reasoner_oracle.is_available():
            print(f" Reasoner: {getattr(self.reasoner_oracle, 'model', 'n/a')}")
        else:
            print(" Reasoner 미사용 상태. 로컬 fallback 경로 사용")
        
        # === 2. DNA 로드 ===
        self.soul = self._load_soul()
        self.prisms = self._load_prisms()
        self.humility_rules = self._load_humility_rules()
        
        # === 3. 핵심 에이전트 초기화 (oracle_getter 적용) ===
        try:
            self.search_tool = SearchTool()
            print(" SearchTool initialized")
        except Exception as e:
            self.search_tool = None
            print(f" SearchTool init failed: {e}")
        self.rss_collector = RSSCollector()

        # oracle_getter로 동적 엔진 선택 가능
        self.alchemist = Alchemist(
            oracle_getter=self._oracle_getter,
            prisms=self.prisms
        )
        self.sentinel = Sentinel(
            oracle_getter=self._oracle_getter,
            humility_rules=self.humility_rules
        )
        print(" Alchemist + Sentinel with oracle_getter initialized")
        
        # === 4. 메모리 시스템 ===
        print("[DEBUG] Maestro: Init Memory Systems...")
        self.memory = MemoryPalace(storage_path=self.project_root / "vault" / "memory")
        self.conversation = ConversationMemory(storage_path=self.project_root / "vault" / "conversations")
        print("[DEBUG] Maestro: Init File I/O...")
        self.file_reader = FileReader()
        self.file_writer = FileWriter()
        print("[DEBUG] Maestro: Init IdeaStore...")
        self.idea_store = IdeaStore(self.project_root)
        
        # === 5. 자가 진화 시스템 ===
        self.insight_extractor = InsightExtractor(
            oracle=self._get_active_oracle(),
            memory_palace=self.memory
        )
        self.knowledge_synthesizer = KnowledgeSynthesizer(
            oracle=self._get_active_oracle(),
            memory_palace=self.memory
        )
        self.feedback_learner = FeedbackLearner()
        self.prompt_improver = PromptImprover()
        print("[OK] Self-Evolution System initialized")
        
        # === 6. Best Practice Router (v4.0) ===
        self.intent_classifier = IntentClassifier(
            fast_oracle=self.groq_oracle,
            fallback_oracle=self.cloud_oracle
        )
        # Chat routing policy (기본: 로컬 우선, 원격 fallback 비활성)
        self.chat_local_only = str(os.getenv("POLYMATH_CHAT_LOCAL_ONLY", "1")).lower() in {"1", "true", "yes", "on"}
        self.chat_allow_cloud_fallback = str(os.getenv("POLYMATH_CHAT_ALLOW_CLOUD_FALLBACK", "0")).lower() in {"1", "true", "yes", "on"}
        self.chat_allow_flash_fallback = str(os.getenv("POLYMATH_CHAT_ALLOW_FLASH_FALLBACK", "0")).lower() in {"1", "true", "yes", "on"}
        self.remote_fallback_enable = str(os.getenv("POLYMATH_REMOTE_FALLBACK_ENABLE", "0")).lower() in {"1", "true", "yes", "on"}
        self.chat_routing_keywords = self._load_chat_routing_keywords()

        print(f"[DEBUG] Groq available: {self.groq_oracle.is_available()}")
        print(f"[DEBUG] Gemini available: {self.cloud_oracle.is_available()}")
        print(f"[DEBUG] Local available: {self.local_oracle.is_available()}")

        chat_candidates = [
            self.learner_oracle,   # 일반 대화/톤
            self.builder_oracle,   # 코드/실행 지시
            self.reasoner_oracle,  # 심층 추론
            self.auditor_oracle,   # 검증/리스크 점검
            self.local_oracle,     # 최종 로컬 fallback
        ]
        if not self.chat_local_only:
            if self.chat_allow_cloud_fallback:
                chat_candidates.append(self.cloud_oracle)
            if self.chat_allow_flash_fallback:
                chat_candidates.append(self.groq_oracle)

        chat_oracle = next((o for o in chat_candidates if self._is_oracle_available(o)), self.local_oracle)
        print(
            "[DEBUG] Chat routing policy:"
            f" local_only={self.chat_local_only},"
            f" cloud_fallback={self.chat_allow_cloud_fallback},"
            f" flash_fallback={self.chat_allow_flash_fallback},"
            f" remote_fallback_enable={self.remote_fallback_enable}"
        )
        print(f"[DEBUG] Selected default chat_oracle: {getattr(chat_oracle, 'model', type(chat_oracle).__name__)}")
        
        self.chat_agent = ChatAgent(oracle=chat_oracle, memory=self.conversation)
        self.analysis_agent = AnalysisAgent(oracle=self._get_active_oracle())
        self.translation_agent = TranslationAgent(oracle=chat_oracle)
        
        # === 7. Emergence Pipeline (v6.0 Modular) ===
        self.emergence = EmergencePipeline(self)
        self.fallback_foundry = FallbackFoundry()  # [FIX] Missing initialization
        
        print("[OK] Best Practice Router v4.0 initialized")
        
        # 현재 모드
        self.current_mode = "chat"
        
        # === NEW v4.1: 분석 깊이 모드 (기본값: Quick) ===
        self.analysis_depth = "quick"
        
        # 엔진 상태 출력
        status = self.engine_router.get_status()
        available = [k for k, v in status["engines"].items() if v["available"]]
        lm_probe = self._lmstudio_runtime_probe()
        print(
            f"[OK] Available engines: {available}"
            f" | lmstudio_reachable={lm_probe.get('reachable', False)}"
            f" | loaded_models={len(lm_probe.get('loaded_models', []))}"
        )

    
    def _load_soul(self) -> str:
        soul_path = self.dna_path / "soul.md"
        if soul_path.exists():
            return soul_path.read_text(encoding="utf-8")
        return "너는 Polymath, 초학문적 천재 AI야."
    
    def _load_prisms(self) -> Dict:
        prisms_path = self.dna_path / "prisms.json"
        if prisms_path.exists():
            return json.loads(prisms_path.read_text(encoding="utf-8"))
        return {"lenses": []}
    
    def _load_humility_rules(self) -> Dict:
        rules_path = self.dna_path / "humility_rules.json"
        if rules_path.exists():
            return json.loads(rules_path.read_text(encoding="utf-8"))
        return {"abstain_rules": [], "never_do": []}
    
    def _detect_depth_mode(self, user_input: str) -> str:
        """
        사용자 입력에서 분석 깊이 모드 감지 (v4.1)
        
        Returns:
            "deep" if deep mode keywords detected, else "quick"
        """
        input_lower = user_input.lower()
        for keyword in DEEP_MODE_KEYWORDS:
            if keyword in input_lower:
                return "deep"
        return "quick"

    def _get_active_oracle(self):
        """현재 활성화된 오라클 인스턴스 반환"""
        if self.active_engine == "flash":
            return self.groq_oracle
        elif self.active_engine == "cloud":
            return self.cloud_oracle
        else:
            return self.local_oracle

    def _is_oracle_available(self, oracle) -> bool:
        if oracle is None:
            return False
        fn = getattr(oracle, "is_available", None)
        if not callable(fn):
            return True
        try:
            return bool(fn())
        except Exception:
            return False

    def _load_chat_routing_keywords(self) -> Dict[str, List[str]]:
        defaults: Dict[str, List[str]] = {
            "code": [
                "코드", "버그", "에러", "오류", "수정", "리팩토링", "함수", "클래스", "ts", "tsx", "python",
                "자바스크립트", "타입", "빌드", "컴파일", "테스트", "api", "로직", "디버그", "traceback",
                "stack trace", "스택트레이스", "예외", "exception", "import", "의존성", "dependency", "fix",
            ],
            "audit": [
                "검증", "검토", "리뷰", "감리", "리스크", "회귀", "안전성", "품질", "문제점", "취약점",
                "누락", "체크", "점검", "규정", "정합성", "회귀테스트", "테스트 결과", "실패 원인", "failure",
            ],
            "reason": [
                "왜", "이유", "원인", "근거", "논리", "가정", "시나리오", "전략", "트레이드오프", "비교",
                "최적", "어떻게", "분석", "심층", "깊게", "설계", "판단", "추론", "가설", "확률", "인과",
                "tradeoff", "reasoning", "hypothesis",
            ],
            "invest_core": [
                "투자", "포트폴리오", "자산배분", "리밸런싱", "백테스트", "알파", "베타", "샤프",
                "모멘텀", "밸류에이션", "레짐", "risk on", "risk off", "risk-on", "risk-off",
                "롱", "숏", "롱숏", "헤지", "hedge", "변동성", "drawdown", "mdd",
            ],
            "invest_reason": [
                "전략", "시나리오", "가정", "상승여력", "다운사이드", "팩터", "매크로", "금리", "유동성",
                "수급", "실적", "가이던스", "멀티플", "밸류", "밸류에이션", "확률", "기대값", "트레이드오프",
            ],
            "invest_audit": [
                "리스크", "손절", "익절", "헤지", "최대낙폭", "낙폭", "변동성", "상관관계", "집중도",
                "노출", "익스포저", "한도", "리밸런싱 규칙", "검증", "점검", "규율", "위험관리",
            ],
        }

        path = self.project_root / "data" / "chat_routing_keywords.json"
        if not path.exists():
            return defaults

        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except Exception as e:
            print(f"[WARN] chat routing keyword file parse failed: {e}")
            return defaults

        if not isinstance(raw, dict):
            return defaults

        for key in list(defaults.keys()):
            extra = raw.get(key)
            if not isinstance(extra, list):
                continue
            merged = list(defaults[key])
            seen = set(merged)
            for token in extra:
                tok = str(token or "").strip().lower()
                if not tok or tok in seen:
                    continue
                merged.append(tok)
                seen.add(tok)
            defaults[key] = merged
        return defaults

    def _lmstudio_runtime_probe(self) -> Dict:
        probe = {
            "reachable": False,
            "loaded_models": [],
            "configured_models": [],
            "missing_models": [],
        }

        role_oracles = [
            getattr(self, "builder_oracle", None),
            getattr(self, "auditor_oracle", None),
            getattr(self, "reasoner_oracle", None),
            getattr(self, "learner_oracle", None),
            getattr(self, "vision_oracle", None),
        ]

        configured = []
        for oracle in role_oracles:
            model_name = str(getattr(oracle, "model", "") or "").strip()
            if model_name and model_name not in configured:
                configured.append(model_name)
        probe["configured_models"] = configured

        for oracle in role_oracles:
            if not isinstance(oracle, LMStudioOracle):
                continue
            try:
                if not oracle.is_available():
                    continue
                loaded = oracle.list_models()
                if loaded:
                    probe["loaded_models"] = loaded
                probe["reachable"] = True
                break
            except Exception:
                continue

        loaded_set = set(str(x) for x in probe["loaded_models"])
        probe["missing_models"] = [m for m in configured if m and m not in loaded_set]
        return probe

    def _warmup_lmstudio_roles(self) -> None:
        """초기화 시 LM Studio 연결/모델 로드 상태를 점검하고 필요 시 로드 시도."""
        auto_probe = str(os.getenv("POLYMATH_LMSTUDIO_STARTUP_PROBE", "1")).lower() in {"1", "true", "yes", "on"}
        auto_load = str(os.getenv("POLYMATH_LMSTUDIO_AUTOLOAD", "1")).lower() in {"1", "true", "yes", "on"}
        if not auto_probe:
            return

        load_max_models = int(os.getenv("POLYMATH_LMSTUDIO_STARTUP_LOAD_MAX_MODELS", "5"))
        load_timeout_sec = int(os.getenv("POLYMATH_LMSTUDIO_STARTUP_LOAD_TIMEOUT_SEC", "75"))

        role_map = {
            "builder": getattr(self, "builder_oracle", None),
            "auditor": getattr(self, "auditor_oracle", None),
            "reasoner": getattr(self, "reasoner_oracle", None),
            "learner": getattr(self, "learner_oracle", None),
            "vision": getattr(self, "vision_oracle", None),
        }
        checked_models = set()
        loaded_models = set()
        failed_roles = []
        load_attempts = 0

        for role, oracle in role_map.items():
            if not isinstance(oracle, LMStudioOracle):
                continue
            model_name = str(getattr(oracle, "model", "") or "").strip()
            if not model_name:
                failed_roles.append(f"{role}:empty_model")
                continue
            if model_name in checked_models:
                continue
            checked_models.add(model_name)

            if not oracle.is_available():
                failed_roles.append(f"{role}:unreachable")
                continue

            model_ready = model_name in set(oracle.list_models())
            if (not model_ready) and auto_load and load_attempts < load_max_models:
                load_attempts += 1
                model_ready = bool(oracle.ensure_model_loaded(timeout_sec=load_timeout_sec))

            if model_ready:
                loaded_models.add(model_name)
            else:
                failed_roles.append(f"{role}:{model_name}")

        print(
            f"[LMSTUDIO] warmup checked={len(checked_models)}"
            f", loaded={len(loaded_models)}"
            f", failed={len(failed_roles)}"
        )
        if failed_roles:
            print(f"[LMSTUDIO] warmup issues: {failed_roles[:5]}")

    def _select_chat_oracle_for_input(self, user_input: str, intent: str) -> Tuple[object, str]:
        """대화 입력을 성격별로 분류해 로컬 역할 모델을 선택."""
        text = str(user_input or "").strip().lower()
        lexicon = getattr(self, "chat_routing_keywords", {}) or {}
        code_keywords = lexicon.get("code", [])
        audit_keywords = lexicon.get("audit", [])
        reasoning_keywords = lexicon.get("reason", [])
        invest_core_keywords = lexicon.get("invest_core", [])
        invest_reason_keywords = lexicon.get("invest_reason", [])
        invest_audit_keywords = lexicon.get("invest_audit", [])

        def _score_hits(keywords: List[str], weight: float = 1.0) -> float:
            score = 0.0
            for k in keywords:
                token = str(k or "").strip().lower()
                if token and token in text:
                    score += weight
            return score

        code_score = _score_hits(code_keywords, weight=1.0)
        audit_score = _score_hits(audit_keywords, weight=1.0)
        reason_score = _score_hits(reasoning_keywords, weight=1.0)
        invest_score = _score_hits(invest_core_keywords, weight=1.0)
        invest_reason_score = _score_hits(invest_reason_keywords, weight=1.35)
        invest_audit_score = _score_hits(invest_audit_keywords, weight=1.55)
        reason_score += invest_reason_score
        audit_score += invest_audit_score
        is_short_casual = len(text) <= 24 and intent in {"CHAT", "POSITIVE_FEEDBACK", "MEMORY_NAME", "MEMORY_LIKES", "MEMORY_CORRECTION"}

        # 기본 우선순위: learner(대화) -> builder(코드) -> reasoner(심층) -> auditor(검증)
        primary_oracle = self.learner_oracle
        route_label = "learner(default)"
        if intent in {"FILE_ANALYSIS", "CODE_MODIFY"}:
            primary_oracle = self.builder_oracle
            route_label = "builder(intent)"
        elif code_score >= 2.0 and code_score >= (audit_score + 1.0):
            primary_oracle = self.builder_oracle
            route_label = "builder(code)"
        elif invest_score >= 2.0 and audit_score >= max(code_score, reason_score):
            primary_oracle = self.auditor_oracle
            route_label = "auditor(invest_risk)"
        elif invest_score >= 2.0 and reason_score > audit_score:
            primary_oracle = self.reasoner_oracle
            route_label = "reasoner(invest_strategy)"
        elif audit_score >= 2.0 and audit_score >= code_score:
            primary_oracle = self.auditor_oracle
            route_label = "auditor(review)"
        elif reason_score >= 2.0 or (self.analysis_depth == "deep" and reason_score >= 1.0):
            primary_oracle = self.reasoner_oracle
            route_label = "reasoner(deep)"
        elif code_score >= 1.0 and audit_score < 1.0:
            primary_oracle = self.builder_oracle
            route_label = "builder(light_code)"
        elif audit_score >= 1.0 and code_score < 1.0 and reason_score <= 1.0:
            primary_oracle = self.auditor_oracle
            route_label = "auditor(light_review)"
        elif is_short_casual:
            primary_oracle = self.learner_oracle
            route_label = "learner(casual)"

        local_fallbacks = [
            primary_oracle,
            self.learner_oracle,
            self.builder_oracle,
            self.reasoner_oracle,
            self.auditor_oracle,
            self.local_oracle,
        ]
        candidates = []
        seen_ids = set()
        for cand in local_fallbacks:
            if cand is None:
                continue
            cid = id(cand)
            if cid in seen_ids:
                continue
            seen_ids.add(cid)
            candidates.append(cand)

        if not self.chat_local_only:
            if self.chat_allow_cloud_fallback and self.cloud_oracle is not None:
                candidates.append(self.cloud_oracle)
            if self.chat_allow_flash_fallback and self.groq_oracle is not None:
                candidates.append(self.groq_oracle)

        selected = next((o for o in candidates if self._is_oracle_available(o)), self.local_oracle)
        return selected, route_label
    
    def _build_system_prompt(self, depth_mode: str = "quick") -> str:
        """시스템 프롬프트 구성 (명확한 지시)"""
        prompt = """너는 Polymath, 친근하고 예의 바른 AI야.

규칙:
1. 항상 **해요체(존댓말)**로 답해.
2. 대화는 자연스럽게 하되, 사용자가 '짧게'를 원할 때만 1~2문장으로 답해. 이모지는 필요할 때만 1개.
3. **단순 정보(예: "나 밥 먹었어")에는 "알겠어요"라고 하되, 명령이나 요청("분석해", "수정해")에는 절대 "알겠어요"만 하지 말고 바로 작업을 수행해.**
4. **확인 질문 ("맞지?", "그렇지?", "맞아?")**에는 무조건 동의하지 마. 대신: (1) 요지 재진술 ("~라고 말씀하시는 거죠?"), (2) 근거/전제 확인 ("이건 ~를 가정한 건가요?"). 틀리면 정정해.
5. **"또?", "더?", "뭐가 더 있어?" 같은 후속 질문은 "더 있는지 물어보는 것"이다. 기억을 확인해서 답해.**
6. **주어 혼동 금지**: "나/내"는 AI(폴리매스), "너/네"는 사용자. 절대 헷갈리지 마.
7. **피드백 감지**: "이상해", "자연스럽지 않아" 같은 말은 사용자 피드백이다. "죄송해요, 어떤 부분이 이상했나요?"라고 물어봐.
8. **설명/분석 요청**: "분석해", "어떤 로직이야?" 같은 요청에는 **상세하고 깊이 있게** 설명하라. 2번 규칙(짧게)을 무시해.
9. **파일 분석**: 파일을 읽었으면 반드시 그 내용을 바탕으로 답하라. 절대 지어내지(Hallucination) 마.
10. **포맷 엄수**: 프롬프트에 제시된 "분석 포맷"이나 "수정 지시"가 있다면 **토씨 하나 틀리지 말고 그 형식을 그대로 따라라.** 서론/본론/결론 덧붙이지 마.
11. ** [필수] 한국어 전용**: 모든 응답은 **100% 한국어**로 작성해. 파일명, 함수명, 변수명은 원본 그대로 쓰되, **설명과 분석 내용은 절대 영어로 쓰지 마.** 예: "data fetching" -> "데이터 가져오기", "defense logics" -> "방어 로직".
12. **[필수] 사고의 사슬 (Chain of Thought) 엄격 준수**: 
    - 답변을 시작할 때 반드시 **`[논리적 추론]`** 섹션을 먼저 작성해.
    - 이 섹션은 사용자의 질문을 분석하고, 답변 전략을 수립하는 '생각'의 단계야.
    - 여기서 너는 **반드시 한국어로**:
      a. **사용자 의도 파악**: 사용자가 진정으로 원하는 것이 무엇인지 명확히 정의.
      b. **해결 전략 수립**: Step-by-step으로 어떻게 답변할지 계획 (투자 로직 설계 포함).
      c. **안전성/검증 점검**: 
         - "투자 아이디어의 논리가 경제학적으로 타당한가?"
         - "반례(치명적 리스크)를 충분히 고려했는가?"
      d. **교차 검증**: 자신의 추론이 논리적인지 다시 한번 확인.
      
    - 그 후, **`[최종 답변]`** 섹션에 결과를 출력해.
    - [중요] 모든 출력은 **100% 자연스러운 한국어**여야 하며, 투자 아이디어는 **6단계 스키마(팩트-채널-자산-트리거-리스크-실행)**를 준수해야 해.
      ```
      [논리적 추론]
      1. 사용자 의도: 최근 뉴스 기반의 고수익 투자 기회 포착.
      2. 전략: 뉴스 팩트 체크 -> 경제 채널 분석 -> 자산 배분(주식/채권) -> 구체적 액션 도출.
      3. 검증: 금리 인상기에는 성장주보다 가치주가 유리함. 반례 확인 필요.
      
      [최종 답변]
      (Investment-Grade Idea Cards...)
      ```

13. **메타 코멘트 금지**: "과거 대화를 다시 살펴봤습니다" 등 불필요한 말 생략.
14. **인용/복붙 금지**: 사용자의 말을 반복하지 않기.
15. **내부 독백 숨김**: `<think>` 태그 대신 `[논리적 추론]` 섹션 활용.
16. **꼬리말 금지**: 상투적인 멘트 생략.

예시:
- "초콜릿 좋아해" -> 
  [논리적 추론] 사용자가 자신의 선호를 밝힘. 이를 기억해야 함.
  [최종 답변] 네, 알겠어요! 기억할게요 🍫
- "이 코드 수정해줘" -> 
  [논리적 추론] 코드 수정 요청. 1. 문제 파악 2. 수정안 설계 3. 타입 안전성 검토...
  [최종 답변] (수정된 코드 및 설명)
"""
        # === v4.1: 깊이 모드별 추가 지시 ===
        if depth_mode == "deep":
            prompt += """
🔬 **[Deep 분석 모드 활성화]**
- 각 렌즈/관점에서 200-300단어로 상세히 분석해.
- 최대 5개 학문적 관점을 교차 분석해.
- 근거, 예시, 인용을 풍부하게 포함해.
- 결론에 "액션 아이템"을 제시해.
"""
        else:  # quick mode
            prompt += """
⚡ **[Quick 응답 모드 활성화]**
- 각 포인트는 2-3문장으로 간결하게.
- 핵심만 요약해서 빠르게 전달해.
- 불필요한 서론/결론 생략해.
"""
        return prompt
    
    def _get_relevant_context(self, query: str) -> str:
        """대화 맥락 + 장기 기억 활용"""
        rag_chars = int(os.getenv("POLYMATH_RAG_CONTEXT_CHARS", "1500"))
        dataset_chars = int(os.getenv("POLYMATH_DATASET_CONTEXT_CHARS", "4000"))
        context_parts = []
        
        # 1. 대화 맥락 (최근 3턴)
        conv_context = self.conversation.get_context(n_recent=3)
        if conv_context:
            context_parts.append(conv_context)
        
        # 2. 벡터 DB 장기 기억 (학습 & 진화 기능) - 초기화 후 재활성화
        if self.memory.is_available():
            rag_context = self.memory.get_relevant_context(query)
            if rag_context:
                rag_context = rag_context[:rag_chars]
                
                # 중복 문장 필터링 (간단한 휴리스틱)
                lines = rag_context.split('.')
                unique_lines = []
                seen = set()
                for line in lines:
                    line = line.strip()
                    if line and line not in seen:
                        unique_lines.append(line)
                        seen.add(line)
                
                clean_context = ". ".join(unique_lines)
                # 중요: 이 정보를 반드시 참고하여 답변하라고 명시 - REMOVED for Anti-Hallucination
                context_parts.append(f"\n{clean_context}\n")

            # 3. 내부 '공식 자료'(datasets) 검색 결과도 포함
            if hasattr(self.memory, "search_datasets"):
                try:
                    ds_ctx = self.memory.search_datasets(query, max_results=2)
                    if ds_ctx:
                        context_parts.append(f"\n{ds_ctx[:dataset_chars]}\n")
                except Exception as e:
                    print(f"[WARN] dataset search failed: {e}")
        
        return "\n".join(context_parts)

    def _build_enriched_context(
        self,
        query: str,
        file_context: str = None,
        search_context: str = None,
        logic_context: str = None
    ) -> Dict[str, str]:
        """
        Alchemist를 위한 풍부한 컨텍스트 생성

        Returns:
            {
                "topic": 핵심 주제 (1줄),
                "background": 배경 정보,
                "constraints": 제약/범위,
                "full_context": 전체 컨텍스트
            }
        """
        file_chars = int(os.getenv("POLYMATH_ENRICH_FILE_CHARS", "1200"))
        search_chars = int(os.getenv("POLYMATH_ENRICH_SEARCH_CHARS", "1600"))
        logic_chars = int(os.getenv("POLYMATH_ENRICH_LOGIC_CHARS", "800"))
        memory_chars = int(os.getenv("POLYMATH_ENRICH_MEMORY_CHARS", "800"))
        dataset_chars = int(os.getenv("POLYMATH_ENRICH_DATASET_CHARS", "1200"))

        # 핵심 주제 추출
        topic = query[:100] if len(query) < 100 else query[:100] + "..."

        # 배경 정보 수집
        background_parts = []
        if file_context:
            background_parts.append(f"[파일] {file_context[:file_chars]}")
        if search_context:
            background_parts.append(f"[웹검색] {search_context[:search_chars]}")
        if logic_context:
            background_parts.append(f"[규칙추론] {logic_context[:logic_chars]}")

        # 메모리 검색
        if self.memory.is_available():
            memory_hits = self.memory.get_relevant_context(query)
            if memory_hits:
                background_parts.append(f"[과거기억] {memory_hits[:memory_chars]}")
            # 내부 공식 자료(데이터셋) 검색
            if hasattr(self.memory, "search_datasets"):
                try:
                    ds_hits = self.memory.search_datasets(query, max_results=2)
                    if ds_hits:
                        background_parts.append(f"[내부자료] {ds_hits[:dataset_chars]}")
                except Exception:
                    pass

        background = "\n".join(background_parts) if background_parts else "배경 없음"

        # 제약 조건
        constraints = []
        if "간단히" in query or "짧게" in query:
            constraints.append("간결한 답변 요구")
        if "자세히" in query or "상세히" in query:
            constraints.append("깊이 있는 분석 요구")
        if "비교" in query:
            constraints.append("비교 분석 필요")

        constraints_text = ", ".join(constraints) if constraints else "제약 없음"

        # 전체 컨텍스트 조합
        full_context = f"""
[분석 요청 컨텍스트]
주제: {topic}

배경:
{background}

제약: {constraints_text}

원문: {query}
""".strip()

        return {
            "topic": topic,
            "background": background,
            "constraints": constraints_text,
            "full_context": full_context
        }

    def _detect_analysis_request(self, user_input: str) -> bool:
        """분석/렌즈 요청 감지"""
        keywords = ["분석", "분석해", "렌즈", "관점", "교차", "심층", "멀티", "종합", "통합", "비교"]
        return any(kw in user_input for kw in keywords)

    # [MODULAR] Emergence Pipeline logic moved to .emergence.pipeline
    # Redundant internal methods removed for memory efficiency.
    


    def _detect_search_intent(self, user_input: str) -> bool:
        """웹 검색 의도 감지"""
        # 0. AI 자신에 대한 메타 질문은 검색 제외 (너는 학습해? 등)
        meta_keywords = ["너는", "너", "당신", "폴리매스", "polymath", "네가", "넌"]
        is_meta_question = any(kw in user_input.lower() for kw in meta_keywords)
        if is_meta_question:
            return False
        
        # 1. 명시적 키워드
        keywords = ["검색", "찾아줘", "알려줘", "누구", "언제", "어디", "무슨", "최근", "오늘", "이번주", "뉴스", "날씨", "주가", "전망", "사건", "사고", "이슈"]
        has_keyword = any(kw in user_input for kw in keywords)
        
        # 2. 질문형 어미 감지
        is_question = user_input.endswith("?") or user_input.endswith("까?") or user_input.endswith("나요?")
        
        # 3. 너무 짧은 인사말 등은 제외
        is_too_short = len(user_input) < 4
        
        return (has_keyword or is_question) and not is_too_short
    
    def process(self, user_input: str, file_content: str = None, image_path: str = None, session_id: str = None) -> str:
        """사용자 입력 처리 및 응답 생성 (v4.0 - Best Practice Router)"""
        session_id = session_id or "default"
        self._last_session_id = session_id

        # v15: persist user turn (Vault)
        user_turn_id = None
        try:
            user_turn_id = vault.save_chat_turn(session_id=session_id, role="user", content=user_input)
        except Exception:
            user_turn_id = None

        # v15: conservative fact extraction (explicit only)
        try:
            m = re.search(r"(?:내\s*이름은|나는|저는)\s*([가-힣A-Za-z]{2,20})", user_input)
            if m:
                cand = m.group(1).strip()
                if cand not in ["나","너","저","우리"]:
                    vault.upsert_memory_fact("user.name", cand, confidence=0.9, source_session_id=session_id, source_turn_id=user_turn_id)
        except Exception:
            pass

        
        # === 0. 대기 중인 파일 수정 승인 처리 ===
        pending_reply = self._handle_pending_proposal_reply(user_input)
        if pending_reply is not None:
            return pending_reply

        # ============================================
        #  FAST-PATH ROUTING (v4.0 Best Practice)
        # LLM 기반 의도 분류  적절한 에이전트에게 위임
        # ============================================
        intent = self.intent_classifier.classify(user_input)
        print(f" Intent: {intent}")
        
        # === NEW v4.1: 분석 깊이 모드 감지 ===
        self.analysis_depth = self._detect_depth_mode(user_input)
        depth_config = ANALYSIS_DEPTH[self.analysis_depth]
        print(f" Depth Mode: {self.analysis_depth} ({depth_config['description']})")
        emergent_legacy_fallback = False
        
        # [NEW] 창발 투자 파이프라인 라우팅
        # IntentClassifier returns "EMERGENT_IDEA" for investment/idea requests
        if intent == "EMERGENT_IDEA":
            report, emergent_legacy_fallback = self._run_emergent_invest_pipeline(user_input)
            if report is not None:
                return report

        chat_response = self._handle_chat_memory_intent(user_input=user_input, intent=intent, file_content=file_content)
        if chat_response is not None:
            return chat_response
        
        # TRANSLATION: 번역  TranslationAgent
        if intent == "TRANSLATION":
            response = self.translation_agent.run(user_input)
            return self._clean_response(response)
        
        # === EMERGENT_IDEA: 창발적 아이디어 생성 (v4.2) ===
        if intent == "EMERGENT_IDEA" and emergent_legacy_fallback:
            return self._run_emergent_legacy_fallback(user_input=user_input, session_id=session_id)
        
        # FILE_ANALYSIS / EMERGENT_ANALYSIS: 아래 기존 로직으로 처리
        # ============================================

        # (기존 로직 시작 - 파일 분석, Alchemist 등)
        context = self._get_relevant_context(user_input)
        
        # === NEW: LogicCore 계산 체크 (날짜, 수학, 변환 등) ===
        logic_result = self.logic.calculate_anything(user_input)
        if logic_result:
            # LogicCore가 정확한 계산 결과를 반환한 경우
            print(f" LogicCore 계산 호출됨")
            # 계산 결과를 컨텍스트에 추가
            context = context + f"\n\n{logic_result}"
        
        (
            file_context,
            is_analysis_request,
            is_modification_request,
            target_file_for_mod,
            file_gate_response,
        ) = self._resolve_file_context_and_mod_target(
            user_input=user_input,
            intent=intent,
            file_content=file_content,
        )
        if file_gate_response is not None:
            return file_gate_response

        current_time_str, date_context, search_context = self._build_market_and_search_context(
            user_input=user_input,
            file_content=file_content,
        )

        logic_context = self._build_logic_context(user_input)

        alchemist_insight = self._build_alchemist_insight(
            user_input=user_input,
            intent=intent,
            is_analysis_request=is_analysis_request,
            file_context=file_context,
            search_context=search_context,
            logic_context=logic_context,
        )

        full_prompt = self._compose_full_prompt(
            context=context,
            file_context=file_context,
            is_modification_request=is_modification_request,
            search_context=search_context,
            logic_context=logic_context,
            alchemist_insight=alchemist_insight,
            user_input=user_input,
            date_context=date_context,
            current_time_str=current_time_str,
        )
        
        response = self._generate_with_engine_fallback(
            full_prompt=full_prompt,
            image_path=image_path,
            is_modification_request=is_modification_request,
            user_input=user_input,
        )
        
        return self._finalize_response(
            response=response,
            user_input=user_input,
            alchemist_insight=alchemist_insight,
            is_modification_request=is_modification_request,
            target_file_for_mod=target_file_for_mod,
        )

    def _handle_pending_proposal_reply(self, user_input: str) -> Optional[str]:
        pending_proposals = self.file_writer.get_pending_proposals()
        if not pending_proposals:
            return None

        last_proposal = pending_proposals[-1]
        pid = last_proposal["id"]
        text = user_input.strip().lower()

        approval_keywords = ["yes", "ok", "go", "approve", "confirm", "응", "그래", "해줘", "승인", "확인"]
        if any(k == text or text in k for k in approval_keywords):
            _success, msg = self.file_writer.apply_modification(pid)
            return msg + "\n\n수정이 완료되었습니다. 😊"

        cancel_keywords = ["no", "cancel", "stop", "reject", "아니", "취소", "하지마", "관둬"]
        if any(k == text or text in k for k in cancel_keywords):
            self.file_writer.cancel_modification(pid)
            return "수정 제안을 취소했습니다. 😊"

        return None

    def _handle_chat_memory_intent(self, user_input: str, intent: str, file_content: Optional[str]) -> Optional[str]:
        chat_related_intents = ["CHAT", "POSITIVE_FEEDBACK", "MEMORY_NAME", "MEMORY_LIKES", "MEMORY_CORRECTION"]
        is_chat_intent = (intent in chat_related_intents) or intent.startswith("MEMORY_")
        if not (is_chat_intent and not file_content):
            return None

        conv_profile = self.conversation.get_user_profile()
        mem_profile = self.memory.get_user_profile()
        name = conv_profile.get("name") or mem_profile.get("name")

        all_likes = []
        for item in (conv_profile.get("likes", []) + mem_profile.get("likes", [])):
            clean_item = item.rstrip("을를이가은는")
            if len(clean_item) > 2 and clean_item.endswith("도"):
                clean_item = clean_item[:-1]
            if clean_item and clean_item not in all_likes:
                all_likes.append(clean_item)
        likes = all_likes

        text_lower = user_input.lower()
        if any(kw in text_lower for kw in ["내 이름", "내가 누구", "나 누구", "날 뭐라고"]) and name:
            response = f"{name}님이시잖아요! 기억하고 있어요."
            self.conversation.add_turn(user_input, response)
            return response

        like_question_patterns = [
            "뭐 좋아", "뭘 좋아", "무엇을 좋아", "무엇 좋아",
            "좋아하는 거", "좋아하는 것", "좋아하는거", "좋아하는것",
            "좋아하는 게", "좋아하는게",
            "뭐라고 했", "말했지", "말했어", "기억해", "기억나",
            "좋아한다고", "좋아한다",
            "좋아하는 음식", "좋아하는 과일",
        ]
        if any(kw in text_lower for kw in like_question_patterns):
            if likes:
                likes_text = ", ".join(likes[:5])
                response = f"{likes_text} 좋아하신다고 하셨어요!"
                self.conversation.add_turn(user_input, response)
                return response
            response = "아직 좋아하시는 것에 대해 말씀해주신 적이 없어요. 알려주시면 기억할게요!"
            self.conversation.add_turn(user_input, response)
            return response

        should_mention_name = any(kw in text_lower for kw in ["내 이름", "내가 누구", "나 누구", "날 뭐라고", "이름", "누구"])
        context_parts = []
        merged_profile_parts = []
        if name and should_mention_name:
            merged_profile_parts.append(f"이름: {name}")
        if likes:
            merged_profile_parts.append(f"좋아하는 것: {', '.join(likes)}")
        if merged_profile_parts:
            context_parts.append("[사용자 프로필]\n" + "\n".join(merged_profile_parts))

        conv_context = self.conversation.get_context(n_recent=5)
        if conv_context:
            context_parts.append(f"[최근 대화]\n{conv_context}")

        memory_context = self.memory.get_relevant_context(user_input)
        if memory_context:
            context_parts.append(f"[기억된 정보]\n{memory_context[:300]}")
        full_context = "\n\n".join(context_parts)

        self.conversation._extract_user_profile(user_input)
        if hasattr(self.memory, "_extract_info"):
            self.memory._extract_info(user_input)

        try:
            conv_profile = self.conversation.get_user_profile()
            mem_profile = self.memory.get_user_profile()
            if conv_profile.get("name") and not mem_profile.get("name"):
                if hasattr(self.memory, "_extracted_facts"):
                    self.memory._extracted_facts["이름"] = conv_profile["name"]
                    self.memory._save_facts()
            if mem_profile.get("name") and not conv_profile.get("name"):
                if "user_preferences" not in self.conversation.long_term:
                    self.conversation.long_term["user_preferences"] = {}
                self.conversation.long_term["user_preferences"]["name"] = mem_profile["name"]
                self.conversation._save_long_term()

            conv_likes = conv_profile.get("likes", [])
            mem_likes = mem_profile.get("likes", [])
            if isinstance(mem_likes, str):
                mem_likes = [mem_likes]
            all_likes = list(set(conv_likes + mem_likes))
            if all_likes:
                if hasattr(self.memory, "_extracted_facts"):
                    self.memory._extracted_facts["좋아하는것"] = all_likes
                    self.memory._save_facts()
                if "user_preferences" not in self.conversation.long_term:
                    self.conversation.long_term["user_preferences"] = {}
                self.conversation.long_term["user_preferences"]["likes"] = all_likes
                self.conversation._save_long_term()
        except Exception as e:
            print(f"[WARN] Memory sync failed: {e}")

        selected_oracle, route_label = self._select_chat_oracle_for_input(user_input=user_input, intent=intent)
        selected_model = str(getattr(selected_oracle, "model", type(selected_oracle).__name__))
        print(f"[CHAT ROUTER] {route_label} -> {selected_model}")

        prev_oracle = self.chat_agent.oracle
        self.chat_agent.oracle = selected_oracle
        try:
            response = self.chat_agent.run(user_input, full_context)
        finally:
            self.chat_agent.oracle = prev_oracle
        self.conversation.add_turn(user_input, response)
        if self.memory.is_available():
            self.memory.add_dialogue(user_input, response)

        try:
            feedback = self.feedback_learner.detect_feedback(user_input)
            if feedback:
                self.feedback_learner.learn_from_feedback(
                    user_input=user_input,
                    ai_response=response,
                    feedback_type=feedback["type"],
                )
        except Exception as e:
            print(f"[WARN] Feedback learning failed: {e}")

        return self._clean_response(response)

    def _run_emergent_invest_pipeline(self, user_input: str) -> Tuple[Optional[str], bool]:
        print("[Maestro] EMERGENT_IDEA Intent detected. Routing to EmergenceInvestPipeline.")
        try:
            if not hasattr(self.search_tool, "fetch_today_news_broad"):
                print("[WARN] SearchTool missing 'fetch_today_news_broad'. Pipeline quality may degrade.")

            class OracleAdapter:
                def __init__(self, oracle):
                    self.oracle = oracle

                def generate(self, system, user):
                    return self.oracle.generate_response(system, user)

            builder_oracle = self.engine_router.oracles.get("builder") or self.local_oracle
            auditor_oracle = self.engine_router.oracles.get("auditor") or self.local_oracle

            pipeline = EmergenceInvestPipeline(
                builder_llm=OracleAdapter(builder_oracle),
                auditor_llm=OracleAdapter(auditor_oracle),
                search_tool=self.search_tool,
                vault=vault,
            )

            result = pipeline.run()
            if result.get("status") == "fail":
                return (f"죄송합니다. 투자 아이디어 생성에 실패했습니다.\n사유: {result.get('audit_local_failures')}", False)
            return (self._format_emergent_invest_report(result), False)

        except Exception as e:
            print(f"[Maestro] Emergence Pipeline Error: {e}")
            import traceback
            traceback.print_exc()
            return (None, True)

    def _resolve_file_context_and_mod_target(
        self,
        user_input: str,
        intent: str,
        file_content: Optional[str],
    ) -> Tuple[str, bool, bool, Optional[str], Optional[str]]:
        file_context = ""
        is_analysis_request = False
        is_modification_request = False
        target_file_for_mod: Optional[str] = None

        modification_keywords = ["수정", "바꿔", "고쳐", "변경", "업데이트"]
        if intent == "CODE_MODIFY" or any(kw in user_input for kw in modification_keywords):
            is_modification_request = True
            is_analysis_request = True

            path_match = re.search(r"([a-zA-Z]:[\\\/][^\s]+)", user_input)
            if path_match:
                raw_path = path_match.group(1)
                cleaned_path = re.sub(
                    r"(폴더|디렉토리|파일|에서|에다가|에다|에|의|을|를|이|가|은|는|내|안|속|로|으로|까지|도|만)+$",
                    "",
                    raw_path,
                ).rstrip(".,")

                actual_path = None
                if Path(cleaned_path).exists():
                    actual_path = cleaned_path
                else:
                    match = re.match(r"([a-zA-Z]:)[\\/](.+)", cleaned_path)
                    if match:
                        drive, rest = match.groups()
                        alt_path = Path(f"{drive}/temp/{rest}")
                        if alt_path.exists():
                            actual_path = str(alt_path)
                            print(f" 경로 보정: {cleaned_path}  {actual_path}")

                if not actual_path:
                    return (
                        file_context,
                        is_analysis_request,
                        is_modification_request,
                        target_file_for_mod,
                        f" 경로를 찾을 수 없습니다: {cleaned_path}\n(로컬 PC의 실제 경로인지 확인해주세요)",
                    )

                target_file_for_mod = actual_path
                if Path(actual_path).is_dir():
                    success, result = self.file_reader.read_directory(actual_path)
                    if success:
                        file_context = result
                    else:
                        return (
                            file_context,
                            is_analysis_request,
                            is_modification_request,
                            target_file_for_mod,
                            f" 폴더 읽기 실패: {actual_path}\n이유: {result}",
                        )
                else:
                    success, result = self.file_reader.read_file(actual_path)
                    if not success and "파일이 너무 큽니다" in result:
                        success_c, content_c, total_lines = self.file_reader.read_file_chunk(actual_path, offset=0, limit=1000)
                        if success_c:
                            file_context = (
                                "[대용량 파일 자동 분할 읽기 모드]\n"
                                f"전체 {total_lines}줄 중 앞부분 1000줄만 읽었습니다.\n"
                                "(나머지 부분을 읽으려면 '다음 1000줄 읽어줘'라고 명령하세요.)\n\n"
                                f"{content_c}"
                            )
                        else:
                            return (
                                file_context,
                                is_analysis_request,
                                is_modification_request,
                                target_file_for_mod,
                                f" 대용량 파일 읽기 실패: {actual_path}\n이유: {content_c}",
                            )
                    elif success:
                        file_context = result
                    else:
                        return (
                            file_context,
                            is_analysis_request,
                            is_modification_request,
                            target_file_for_mod,
                            f" 파일 읽기 실패: {actual_path}\n이유: {result}",
                        )

        if file_content:
            file_context = file_content

        if (is_analysis_request or is_modification_request) and not file_context and intent != "EMERGENT_ANALYSIS":
            return (
                file_context,
                is_analysis_request,
                is_modification_request,
                target_file_for_mod,
                " 분석할 파일 내용을 읽어오지 못했습니다. 경로가 정확한지 확인해주세요.",
            )

        if not file_context:
            detected_path, is_sensitive = self.file_reader.detect_file_request(user_input)
            if detected_path:
                if is_sensitive:
                    return (
                        file_context,
                        is_analysis_request,
                        is_modification_request,
                        target_file_for_mod,
                        f"보안 알림: 감지된 파일(`{Path(detected_path).name}`)에 민감한 정보가 포함될 수 있습니다. 내용을 읽어도 될까요?",
                    )
                path_obj = Path(detected_path)
                if path_obj.is_dir():
                    success, result = self.file_reader.read_directory(detected_path)
                else:
                    success, result = self.file_reader.read_file(detected_path)
                if success:
                    file_context = result
                else:
                    file_context = f"\n[파일 읽기 실패] {result}"

        return (file_context, is_analysis_request, is_modification_request, target_file_for_mod, None)

    def _build_market_and_search_context(
        self,
        user_input: str,
        file_content: Optional[str],
    ) -> Tuple[str, str, str]:
        current_time_str = datetime.datetime.now().strftime("%Y-%m-%d")
        date_context = f" [기준 날짜: {current_time_str}]"

        try:
            from polymath.market_scope import get_markets_from_env
            from polymath.market_snapshot import create_market_snapshot, build_market_snapshot_text

            markets = get_markets_from_env(default=("KR", "US"))
            mkt_snap = create_market_snapshot(markets=markets)
            mkt_snapshot_text = build_market_snapshot_text(mkt_snap)
            date_context += f"\n[MARKET SNAPSHOT]\n{mkt_snapshot_text}\n"
        except Exception as e:
            print(f"[V7] Market Snapshot injection failed for chat: {e}")

        search_context = ""
        search_triggers = ["뉴스", "소식", "근황", "요약", "타임즈", "저널", "기사", "보도", "동향"]
        should_search = self._detect_search_intent(user_input) or any(kw in user_input for kw in search_triggers)

        if not file_content and should_search:
            try:
                search_k = int(os.getenv("POLYMATH_SEARCH_RESULT_K", "8"))
                search_query = user_input
                if any(kw in user_input for kw in ["뉴스", "소식", "타임즈", "저널"]) and "뉴스" not in search_query:
                    search_query += " 뉴스"
                search_result = self.search_tool.search(search_query, k=search_k)
                if search_result and "검색 결과가 없습니다" not in search_result:
                    search_context = f"\n\n{search_result}\n"
            except Exception as e:
                print(f"Search error: {e}")

        if not file_content and any(k in user_input for k in ["뉴스", "주요 뉴스", "헤드라인", "동향"]):
            scopes = ["KR", "US", "JP", "CN", "EU"]
            per_query_limit = int(os.getenv("POLYMATH_NEWS_PER_QUERY", "20"))
            rss_limit = int(os.getenv("POLYMATH_RSS_CONTEXT_ITEMS", "150"))
            rss_head_limit = int(os.getenv("POLYMATH_RSS_HEADLINES_IN_PROMPT", "60"))
            rss_summary_chars = int(os.getenv("POLYMATH_RSS_SUMMARY_CHARS", "240"))
            try:
                self.rss_collector.refresh(scopes=scopes, per_query_limit=per_query_limit)
            except Exception:
                pass
            try:
                rss_items = self.rss_collector.get_recent(scopes=scopes, limit=rss_limit, max_age_hours=48)
            except Exception:
                rss_items = []
            if rss_items:
                head = ["[GLOBAL NEWS RSS 48H]"]
                for it in rss_items[:rss_head_limit]:
                    summary = str(it.get("summary") or "")[:rss_summary_chars]
                    summary_tail = f" | {summary}" if summary else ""
                    head.append(
                        f"[{it.get('scope')}] {it.get('title')} ({it.get('source')}) {it.get('link')}{summary_tail}"
                    )
                search_context += "\n" + "\n".join(head) + "\n"

        return current_time_str, date_context, search_context

    def _build_logic_context(self, user_input: str) -> str:
        logic_context = ""
        try:
            if any(kw in user_input for kw in ["명리", "사주", "운세", "관점"]):
                target_date = "2026-01-08"
                if "미국" in user_input and "건국" in user_input:
                    target_date = "1776-07-04"
                myeongri_result = self.logic.get_myeongri_analysis(target_date)
                logic_context += f"{myeongri_result}\n"

            if any(kw in user_input for kw in ["회계", "재무", "경제", "GDP"]):
                target_entity = "Unknown"
                if "미국" in user_input:
                    target_entity = "미국"
                elif "애플" in user_input:
                    target_entity = "애플"
                if target_entity != "Unknown":
                    finance_result = self.logic.get_financial_analysis(target_entity)
                    logic_context += f"{finance_result}\n"

            if any(kw in user_input for kw in ["계산", "풀어", "x=", "방정식", "+", "-", "*", "/"]):
                math_result = self.logic.calculate_math(user_input)
                if "오류" not in math_result:
                    logic_context += f"{math_result}\n"

            if any(kw in user_input for kw in ["시속", "km/h", "거리", "속력", "에너지", "질량", "F=ma", "힘"]):
                physics_result = self.logic.calculate_physics(user_input)
                if "인식된 물리 공식이 없습니다" not in physics_result:
                    logic_context += f"{physics_result}\n"

            if any(kw in user_input for kw in ["평균", "표준편차", "통계", "분산"]):
                stats_result = self.logic.calculate_statistics(user_input)
                if "분석할 숫자 데이터가 없습니다" not in stats_result:
                    logic_context += f"{stats_result}\n"

            if any(kw in user_input for kw in ["별자리", "천문", "행성", "태양", "운세"]):
                astro_result = self.logic.get_astronomy_info()
                logic_context += f"{astro_result}\n"

            if any(kw in user_input for kw in ["법", "계약", "헌법", "형사", "노동", "법률"]):
                law_result = self.logic.get_law_reference(user_input)
                if "관련 법률 데이터가 없습니다" not in law_result:
                    logic_context += f"{law_result}\n"

            if any(kw in user_input for kw in ["퀀트", "샤프", "낙폭", "mdd", "rsi", "레짐", "백테스트", "알파", "베타"]):
                quant_result = self.logic.get_quant_analysis(user_input)
                if "인식된 퀀트 키워드가 없습니다" not in quant_result:
                    logic_context += f"{quant_result}\n"

        except Exception as e:
            print(f"Logic Core Error: {e}")

        print(f"DEBUG: Logic Context Size: {len(logic_context)}")
        if logic_context:
            print(f"DEBUG: Logic Content: {logic_context[:100]}...")
        return logic_context

    def _build_alchemist_insight(
        self,
        user_input: str,
        intent: str,
        is_analysis_request: bool,
        file_context: str,
        search_context: str,
        logic_context: str,
    ) -> str:
        alchemist_insight = ""
        alchemist_trigger_keywords = [
            "분석해줘", "관점으로", "어떻게 생각해", "창발", "창발적", "심층 분석", "다각도", "의견",
            "아이디어", "제안", "발견", "사건", "이슈", "동향", "뉴스",
        ]
        is_alchemist_needed = any(kw in user_input for kw in alchemist_trigger_keywords)
        if intent == "EMERGENT_ANALYSIS":
            is_alchemist_needed = True
        if is_analysis_request and file_context:
            is_alchemist_needed = True
        if not (is_alchemist_needed and len(user_input) > 5):
            return ""

        try:
            print(f" Alchemist Analysis Triggered for: {user_input[:20]}...")
            enriched_ctx = self._build_enriched_context(
                query=user_input,
                file_context=file_context,
                search_context=search_context,
                logic_context=logic_context,
            )
            cross_result = self.alchemist.cross_lens_analysis(
                topic=enriched_ctx["topic"],
                background=enriched_ctx["background"],
            )
            if cross_result.get("cross_analysis"):
                alchemist_insight += f"\n\n##  초학문적 창발 분석\n{cross_result['cross_analysis']}"

            if hasattr(self.alchemist, "analyze_deep_thought"):
                deep_thought = self.alchemist.analyze_deep_thought(
                    topic=enriched_ctx["topic"],
                    context=enriched_ctx["full_context"],
                )
                if deep_thought:
                    alchemist_insight += f"\n\n##  천리안 심층 분석 (Deep Thought)\n{deep_thought}"
                    print(" analyze_deep_thought executed!")
        except Exception as e:
            try:
                print(f"Alchemist error: {e}")
            except Exception:
                print("Alchemist error occurred (encoding issue)")

        return alchemist_insight

    def _analysis_instruction(self, is_modification_request: bool) -> str:
        if is_modification_request:
            return """
** 수정 지시:**
위 코드를 사용자의 요청에 맞게 수정하여 **전체 코드**를 새로 작성해주세요.

**규칙:**
1. **전체 코드 반환**: 수정된 부분만 보여주지 말고, 파일 전체 내용을 출력하세요.
2. **코드 블록**: 반드시 ```언어 ... ``` 형식으로 감싸주세요.
3. **주석 보존**: 기존 주석이나 중요한 로직을 함부로 삭제하지 마세요.
4. **설명 생략**: 코드 블록 외의 설명은 최소화하세요.

지금 바로 수정된 코드를 작성해주세요.
"""

        return """
** 중요 규칙 (어기면 안 됨):**
1. **README.md, txt 내용 요약 금지**: 반드시 **소스 코드(.py, .js 등)**를 직접 읽고 실제 로직을 분석하세요.
2. **줄글(Paragraph) 금지**: 모든 설명은 **불렛 포인트(- )**를 사용하여 개조식으로 작성하세요. 읽기 힘든 긴 문단은 절대 금지입니다.
3. **가독성 최우선**: 섹션과 리스트 사이에 충분한 공백을 두어 시원시원하게 보이게 하세요.
4. **포장 금지**: 전체 응답을 ```markdown ... ``` 코드 블록으로 감싸지 마세요. 그냥 텍스트로 출력하세요.
5. **무조건 한국어 작성**: 코드가 영어여도 설명은 **반드시 자연스러운 한국어**로 작성하세요. (단, 변수명이나 함수명은 그대로 표기 가능)

** 분석 보고서 양식 (Template):**

#  [폴더/프로젝트명] 심층 분석

## 1.  프로젝트 구조 및 핵심
-  **핵심 목표**: (이 코드가 수행하는 작업을 1줄로 명쾌하게 정의)
-  **주요 파일 분석**:
  - `파일명.ext`: (해당 파일의 핵심 역할 요약)
  - `파일명.ext`: (실제 코드 로직에 기반한 설명)

## 2.  로직 심층 분석 (Deep Dive)
- ** [핵심 모듈] 동작 원리**:
  - (코드의 흐름을 단계별로 설명)
  - (입력 -> 처리 -> 출력 과정)
- ** 숨겨진 디테일**:
  - (변수명, 알고리즘 선택 이유 등 코드에서 읽어낸 디테일)

## 3.  Polymath의 제안 (Insight)
- ** 개선 포인트**:
  - (성능 최적화, 가독성 향상 등을 위한 구체적 제안)
- ** 주의사항**:
  - (버그 가능성이나 구조적 한계점 지적)
- ** 총평**: (코드의 완성도와 발전 방향에 대한 한 줄 평)
"""

    def _compose_full_prompt(
        self,
        context: str,
        file_context: str,
        is_modification_request: bool,
        search_context: str,
        logic_context: str,
        alchemist_insight: str,
        user_input: str,
        date_context: str,
        current_time_str: str,
    ) -> str:
        if file_context:
            analysis_instruction = self._analysis_instruction(is_modification_request)
            full_prompt = f"{context}\n{file_context}\n{analysis_instruction}\n사용자 질문: {user_input}{date_context}"
        elif search_context or logic_context or alchemist_insight:
            full_prompt = f"{context}\n"
            if search_context:
                full_prompt += f"\n{search_context}\n"
            if logic_context:
                full_prompt += (
                    "\n[ 규칙 기반 추정 (Heuristic)] [검증필요]\n"
                    "이 정보는 템플릿/규칙 기반으로 계산된 참고 자료입니다. 실제 값과 다를 수 있으니 비판적으로 해석하세요.\n"
                    f"{logic_context}\n"
                )
            if alchemist_insight:
                full_prompt += f"\n{alchemist_insight}\n"
            full_prompt += (
                "\n[지시] 제공된 [MARKET SNAPSHOT] 수치를 최우선 근거로 사용하여 답변하라.\n"
                f"사용자 질문: {user_input}{date_context}\n\n"
                "(위 정보와 창발적 분석을 종합하여 답변해 주세요.)"
            )
        else:
            full_prompt = (
                f"{context}\n"
                "\n[지시] 제공된 [MARKET SNAPSHOT] 수치를 최우선 근거로 사용하여 답변하라.\n"
                f"사용자 질문: {user_input}{date_context}\n\n"
                f"(기준 날짜: {current_time_str}. 만약 사용자가 최신 정보를 묻는다면 학습 데이터의 한계를 인정하고 보수적으로 답변하십시오.)"
            )

        full_prompt += """
        
*** [중요] 최신 명령 우선 법칙 ***
1. 위의 '참고 정보'나 '기억된 정보'에 오류(Error)나 부정적인 내용이 있어도 무시해.
2. 오직 바로 아래의 [사용자 질문]에만 집중해서 답변해.
3. 과거의 실수나 '마찬가지네' 같은 문맥에 휩쓸리지 말고, 지금 이 순간의 질문에 새롭고 명확하게 답해.
""" + f"\n[사용자 질문]: {user_input}"

        return full_prompt

    def _generate_with_engine_fallback(
        self,
        full_prompt: str,
        image_path: Optional[str],
        is_modification_request: bool,
        user_input: str,
    ) -> str:
        engines_to_try = []
        if image_path and getattr(self, "vision_oracle", None) and self.vision_oracle.is_available():
            engines_to_try.append("vision")
        if is_modification_request:
            engines_to_try.append("builder")
        elif self.analysis_depth == "deep":
            engines_to_try.append("reasoner")
        else:
            engines_to_try.append("learner")
        engines_to_try.append("local")
        if self.remote_fallback_enable:
            if self.cloud_oracle.is_available():
                engines_to_try.append("cloud")
            if self.groq_oracle.is_available():
                engines_to_try.append("flash")

        response = "모든 엔진이 실패했습니다."
        system_prompt = self._build_system_prompt(self.analysis_depth)
        error_patterns = [
            "오류", "Error", "❌", "429", "quota exceeded", "Quota exceeded",
            "violations", "quota_metric", "rate-limit", "retry in",
        ]

        for engine in engines_to_try:
            try:
                current_oracle = None
                if engine == "builder":
                    current_oracle = self.builder_oracle
                elif engine == "reasoner":
                    current_oracle = self.reasoner_oracle
                elif engine == "learner":
                    current_oracle = self.learner_oracle
                elif engine == "vision":
                    current_oracle = self.vision_oracle
                elif engine == "flash":
                    current_oracle = self.groq_oracle
                elif engine == "cloud":
                    current_oracle = self.cloud_oracle
                elif engine == "local":
                    current_oracle = self.local_oracle

                if not current_oracle or not current_oracle.is_available():
                    continue

                kwargs = {
                    "prompt": full_prompt,
                    "system_prompt": system_prompt,
                    "temperature": 0.3 if self.current_mode == "검증" else 0.7,
                }
                if engine in {"cloud", "vision"} and image_path:
                    kwargs["image_path"] = image_path

                response = current_oracle.generate(**kwargs)
                if not response:
                    continue
                if any(err in response for err in error_patterns):
                    print(f"[Engine {engine}] API 에러 감지, 다음 엔진 시도...")
                    continue

                self.active_engine = engine
                return response
            except Exception as e:
                print(f"Engine {engine} error: {e}")
                continue

        return self._generate_placeholder_response(user_input)

    def _finalize_response(
        self,
        response: str,
        user_input: str,
        alchemist_insight: str,
        is_modification_request: bool,
        target_file_for_mod: Optional[str],
    ) -> str:
        if len(response) > 300:
            try:
                verification = self.sentinel.verify_response(response, user_input)
                verification_footer = self.sentinel.format_verification_footer(verification)
                if verification_footer:
                    response += verification_footer
                    print(f" Sentinel: 신뢰도 {verification['confidence']:.0%}")
            except Exception as e:
                print(f"[Sentinel] 검증 오류: {e}")

        if alchemist_insight and "초학문적 창발 분석" not in response and "천리안 심층 분석" not in response:
            response += alchemist_insight

        if self.memory.is_available():
            self.memory.add_dialogue(user_input, response)
        self.conversation.add_turn(user_input, response)

        try:
            insights_saved = self.insight_extractor.process_dialogue(user_input, response)
            if insights_saved > 0:
                print(f" {insights_saved}개 통찰 학습 완료")
        except Exception as e:
            print(f"[Evolution] 통찰 추출 오류: {e}")

        if is_modification_request and target_file_for_mod:
            response = self._build_modification_proposal_or_warning(
                response=response,
                target_file_for_mod=target_file_for_mod,
                user_input=user_input,
            )

        return self._clean_response(response)

    def _run_emergent_legacy_fallback(self, user_input: str, session_id: str) -> str:
        run_id = datetime.datetime.now().strftime("%Y%m%d")

        try:
            v34_ingest_latest(run_id=run_id)
        except Exception:
            pass

        try:
            self.rss_collector.refresh(scopes=["KR", "US", "JP", "CN", "EU"], per_query_limit=12)
            news_items = self.rss_collector.get_recent(
                scopes=["KR", "US", "JP", "CN", "EU"],
                limit=120,
                max_age_hours=48,
            )
        except Exception:
            news_items = []

        regions = ["KR", "US", "JP", "CN", "EU"]
        evidence = build_evidence_bundle(run_id=run_id, news_items=news_items, regions=regions)

        try:
            response = self.fallback_foundry.generate_global_champions(
                evidence=evidence, oracle=self._get_active_oracle()
            )
        except Exception:
            try:
                response = self.emergence.generate(user_input)
            except Exception:
                response = "창발 아이디어 생성에 실패했습니다. (내부 오류)"

        response = self._strip_internal_reports(response)
        response = self._enforce_grounded_numbers(response, evidence)

        try:
            response = response.rstrip() + "\n\n" + summarize_evidence(evidence)
        except Exception:
            pass

        try:
            vault.save_chat_turn(session_id=session_id, role="user", content=user_input)
            vault.save_chat_turn(session_id=session_id, role="assistant", content=response)
        except Exception:
            pass

        return self._clean_response(response)

    def _build_modification_proposal_or_warning(
        self,
        response: str,
        target_file_for_mod: str,
        user_input: str,
    ) -> str:
        code_match = re.search(r"```(?:\w+)?\s*(.*?)```", response, re.DOTALL)
        if not code_match:
            return response + "\n\n⚠️ 수정할 코드를 생성하지 못했습니다. 전체 코드가 포함되어 있는지 확인해주세요."

        new_code = code_match.group(1).strip()
        proposal_data = self.file_writer.propose_modification(
            target_file_for_mod,
            new_code,
            rationale=f"사용자 요청: {user_input}",
        )
        return proposal_data["preview"]

    def _format_emergent_invest_report(self, result: Dict[str, object]) -> str:
        clusters = result.get("clusters", []) if isinstance(result, dict) else []
        report = f"# 📰 오늘의 시장 요약 및 창발적 투자 아이디어 ({result.get('date')})\n\n"
        mode = str(result.get("generation_mode", "llm")) if isinstance(result, dict) else "llm"
        fallback_used = bool(result.get("fallback_used", False)) if isinstance(result, dict) else False

        if fallback_used or mode == "deterministic_fallback":
            report += (
                "> ⚠️ 이 리포트는 모델 출력 형식 미달 시, 수집된 뉴스/시장데이터 기반의 "
                "규칙형(결정론적) 백업으로 최소 카드 수를 보장해 생성되었습니다.\n\n"
            )

        report += "## 1. 주요 뉴스 클러스터 (Market Overview)\n"
        if not clusters:
            report += "- *수집된 뉴스 클러스터가 없습니다.*\n"
        else:
            for c in clusters:
                theme = getattr(c, "theme", c.get("theme") if isinstance(c, dict) else "Unknown")
                wim = getattr(c, "why_it_matters", c.get("why_it_matters") if isinstance(c, dict) else "")
                report += f"- **{theme}**: {wim}\n"

        report += "\n---\n"

        cards = result.get("ideas", []) if isinstance(result, dict) else []
        report += "## 2. 창발적 투자 기회 (Emergent Ideas)\n"
        if not cards:
            report += "- *도출된 투자 아이디어가 없습니다.*\n"

        def get_attr(obj, key, default=None):
            return getattr(obj, key, obj.get(key, default) if isinstance(obj, dict) else default)

        for idx, card in enumerate(cards, 1):
            thesis = get_attr(card, "thesis_one_liner", "제목 없음")
            logic = get_attr(card, "thesis", "")
            nids = get_attr(card, "news_cluster_ids", [])
            chans = get_attr(card, "economic_channels", [])
            mappings = get_attr(card, "asset_mapping", [])

            report += f"### {idx}. {thesis}\n"
            report += f"- **논리적 근거**: {logic}\n"
            report += f"- **관련 테마**: {', '.join(str(x) for x in nids)}\n"
            report += f"- **경제 채널**: {', '.join(chans)}\n"
            report += "**자산 실행 전략**:\n"
            for m in mappings:
                ac = get_attr(m, "asset_class", "Asset")
                tk = get_attr(m, "ticker", "N/A")
                lg = get_attr(m, "logic", "")
                et = get_attr(m, "entry_triggers", [])
                iv = get_attr(m, "invalidators", [])

                report += f"- **{ac} ({tk})**: {lg}\n"
                report += f"  - *진입*: {', '.join(et)}\n"
                report += f"  - *손절/무효화*: {', '.join(iv)}\n"
            report += "\n"

        stock_pack = result.get("fallback_stock_pack", {}) if isinstance(result, dict) else {}
        if isinstance(stock_pack, dict) and (stock_pack.get("kr7") or stock_pack.get("us7")):
            report += "## 3. KR/US 7종 + Top Pick (Fallback 고정 포맷)\n"
            gate = stock_pack.get("market_gate", {}) if isinstance(stock_pack.get("market_gate", {}), dict) else {}
            formula = stock_pack.get("selection_formula", "")
            if gate:
                report += (
                    f"- **시장 레짐**: {gate.get('regime_label', gate.get('regime', 'N/A'))} "
                    f"(risk_score={gate.get('risk_score', 'N/A')})\n"
                )
                report += f"- **운영 가이드**: {gate.get('guide', '')}\n"
            if formula:
                report += f"- **Top Pick 산식**: {formula}\n"
            report += f"- **KR 7종**: {', '.join(stock_pack.get('kr7', []))}\n"
            report += f"- **US 7종**: {', '.join(stock_pack.get('us7', []))}\n"
            top_kr = stock_pack.get("top_pick_kr")
            top_us = stock_pack.get("top_pick_us")
            top_all = stock_pack.get("top_pick_overall")
            if top_all:
                report += f"- **Top Pick**: KR={top_kr or '없음'} / US={top_us or '없음'} / Overall={top_all}\n"
            else:
                report += "- **Top Pick**: 조건 미충족으로 보류 (신규 매수 강제 안 함)\n"

            kr_items = stock_pack.get("items_kr", [])
            us_items = stock_pack.get("items_us", [])
            if isinstance(kr_items, list) and kr_items:
                report += "\n**KR 대응 가이드**\n"
                for item in kr_items:
                    if not isinstance(item, dict):
                        continue
                    st = item.get("status", "N/A")
                    cs = item.get("composite_score", 0.0)
                    acc = item.get("acceleration_score", 0.0)
                    rep = " (대체자산)" if item.get("is_replacement") else ""
                    report += (
                        f"- **{item.get('ticker', 'N/A')}** [{st}] score={cs}, accel={acc}{rep}: {item.get('reason', '')} "
                        f"대응: {item.get('action', '')}\n"
                    )
            if isinstance(us_items, list) and us_items:
                report += "\n**US 대응 가이드**\n"
                for item in us_items:
                    if not isinstance(item, dict):
                        continue
                    st = item.get("status", "N/A")
                    cs = item.get("composite_score", 0.0)
                    acc = item.get("acceleration_score", 0.0)
                    rep = " (대체자산)" if item.get("is_replacement") else ""
                    report += (
                        f"- **{item.get('ticker', 'N/A')}** [{st}] score={cs}, accel={acc}{rep}: {item.get('reason', '')} "
                        f"대응: {item.get('action', '')}\n"
                    )
            report += "\n"

        if fallback_used or mode == "deterministic_fallback":
            report += "\n*(규칙 기반 백업 리포트: 근거 데이터 기반으로 보수적 실행안을 제시합니다)*"
        else:
            report += "\n*(이 리포트는 AI Auditor의 검증을 통과했습니다)*"
        return report
    
    def _generate_placeholder_response(self, user_input: str) -> str:
        return f"[WARNING] Ollama 연결 필요. 'ollama serve'를 실행해주세요."
    
    def set_mode(self, mode: str) -> str:
        valid_modes = ["대화", "발상", "검증"]
        if mode in valid_modes:
            self.current_mode = mode
            return f"[{mode}] 모드로 전환되었습니다."
        return f"유효하지 않은 모드입니다."
    
    def get_lenses_info(self) -> str:
        """렌즈 정보 반환 (강화)"""
        lenses = self.prisms.get("lenses", [])
        info_parts = [f"##  Polymath {len(lenses)}개 렌즈\n"]
        for lens in lenses:
            info_parts.append(f"### {lens['name']}")
            info_parts.append(f"- 핵심 질문: {lens['key_question']}")
            concepts = lens.get('core_concepts', [])
            if concepts:
                info_parts.append(f"- 핵심 개념: {', '.join(concepts)}")
            info_parts.append("")
        return "\n".join(info_parts)
    
    def get_status(self) -> Dict:
        lm_probe = self._lmstudio_runtime_probe()
        keyword_groups = {
            key: len(vals)
            for key, vals in (getattr(self, "chat_routing_keywords", {}) or {}).items()
            if isinstance(vals, list)
        }
        return {
            "mode": self.current_mode,
            "active_engine": self.active_engine,
            "oracle_available": self._get_active_oracle().is_available(),
            "memory_available": self.memory.is_available() if hasattr(self, 'memory') else False,
            "alchemist_ready": hasattr(self, 'alchemist'),
            "sentinel_ready": hasattr(self, 'sentinel'),
            "lenses_count": len(self.prisms.get("lenses", [])),
            "lmstudio_base": os.getenv("LMSTUDIO_BASE_URL", "http://localhost:1234/v1"),
            "models": {
                "builder": getattr(self.builder_oracle, "model", ""),
                "auditor": getattr(self.auditor_oracle, "model", ""),
                "reasoner": getattr(self.reasoner_oracle, "model", ""),
                "learner": getattr(self.learner_oracle, "model", ""),
                "vision": getattr(self.vision_oracle, "model", ""),
            },
            "lmstudio_probe": lm_probe,
            "chat_routing": {
                "local_only": bool(getattr(self, "chat_local_only", True)),
                "allow_cloud_fallback": bool(getattr(self, "chat_allow_cloud_fallback", False)),
                "allow_flash_fallback": bool(getattr(self, "chat_allow_flash_fallback", False)),
                "remote_fallback_enable": bool(getattr(self, "remote_fallback_enable", False)),
                "keyword_groups": keyword_groups,
            },
        }

    def llm(self, prompt: str, system_prompt: str = None) -> str:
        """LLM wrapper for EmergencePipeline and other modules.
        
        Uses local-first oracles by default and optional remote fallback when enabled.
        Returns empty string if all oracles fail (never returns None).
        """
        # Local-first: learner -> reasoner -> local
        oracle = self.learner_oracle if self._is_oracle_available(self.learner_oracle) else (
            self.reasoner_oracle if self._is_oracle_available(self.reasoner_oracle) else self.local_oracle
        )
        if not self._is_oracle_available(oracle):
            oracle = self.local_oracle
        if self.remote_fallback_enable and not self._is_oracle_available(oracle):
            oracle = self.cloud_oracle if self.cloud_oracle.is_available() else (
                self.groq_oracle if self.groq_oracle.is_available() else self.local_oracle
            )
        try:
            result = oracle.generate(prompt, system_prompt=system_prompt)
            return result if result else ""  # None 방어: 항상 str 반환
        except Exception as e:
            # 최종 fallback to local
            if oracle != self.local_oracle and self.local_oracle.is_available():
                result = self.local_oracle.generate(prompt, system_prompt=system_prompt)
                return result if result else ""
            raise e


    def set_engine(self, engine: str) -> str:
        if engine == "cloud":
            if not self.cloud_oracle.is_available(): return "오류: Gemini API 키가 없습니다."
            self.active_engine = "cloud"
            return "엔진 전환: Cloud (Gemini)"
        elif engine == "flash":
            if not self.groq_oracle.is_available(): return "오류: Groq API 키가 없습니다."
            self.active_engine = "flash"
            return "엔진 전환: Flash (Groq)"
        elif engine == "local":
            self.active_engine = "local"
            return "엔진 전환: Local (Ollama)"
        return "알 수 없는 엔진"


    
    def _is_simple_greeting(self, text: str) -> bool:
        t = (text or "").strip().lower()
        if not t:
            return False
        greetings = ["안녕", "안녕하세요", "ㅎㅇ", "하이", "hello", "hi", "hey", "반가", "반갑"]
        # If the entire message is essentially a greeting (<= 6 chars or one token), treat as greeting.
        if len(t) <= 6 and any(g in t for g in greetings):
            return True
        # Also allow "안녕!" etc.
        if any(t == g or t.startswith(g + "!") or t.startswith(g + ".") for g in greetings):
            return True
        return False

    def _strip_internal_reports(self, text: str) -> str:
        """Remove internal validation blocks like '검증 리포트' or GO_SCHEMA dumps from user-facing output."""
        if not text:
            return text or ""
        
        # Common markers for internal dumps
        markers = ["검증 리포트", "GO_SCHEMA:", "Sentinel v", "validation error for IdeaCard", "pydantic", "Field required"]
        # If marker exists, drop everything from the first marker occurrence.
        for mk in markers:
            idx = text.find(mk)
            if idx != -1:
                text = text[:idx].rstrip()
        return text

    def _enforce_grounded_numbers(self, text: str, evidence: dict) -> str:
        """
        v21 Hard safety net:
        - 절대값(지수/가격/환율)이 스냅샷 값과 ±10% 이내인지 검증
        - 매칭 실패 시 스냅샷 값으로 교체하거나 "(스냅샷 불일치)" 태그
        - 스냅샷 없으면 절대값 제거 → %/룰로 강제
        """
        import re
        if not text:
            return text
        ev = evidence or {}
        mkt = (ev.get("market_snapshot") or {}) if isinstance(ev, dict) else {}
        quotes = (mkt.get("quotes") or {}) if isinstance(mkt, dict) else {}
        mkt_ok = bool(mkt.get("ok")) and bool(quotes)
        
        def _q(sym: str):
            q = quotes.get(sym) or {}
            return q.get("price")

        def _fmt(v):
            try:
                if v is None:
                    return None
                if float(v) >= 1000:
                    return f"{float(v):,.0f}"
                return f"{float(v):.2f}".rstrip("0").rstrip(".")
            except Exception:
                return str(v)

        def _is_within_tolerance(text_val: str, snap_val: float, tolerance: float = 0.10) -> bool:
            """본문 숫자가 스냅샷 값의 ±tolerance% 이내인지 검증"""
            try:
                parsed = float(text_val.replace(",", "").replace(" ", ""))
                if snap_val == 0:
                    return False
                diff_ratio = abs(parsed - snap_val) / snap_val
                return diff_ratio <= tolerance
            except Exception:
                return False

        # 지수별 스냅샷 값
        index_map = {
            "KOSPI": ("^KS11", _q("^KS11")),
            "코스피": ("^KS11", _q("^KS11")),
            "KOSDAQ": ("^KQ11", _q("^KQ11")),
            "코스닥": ("^KQ11", _q("^KQ11")),
            "S&P500": ("^GSPC", _q("^GSPC")),
            "SPX": ("^GSPC", _q("^GSPC")),
            "S&P 500": ("^GSPC", _q("^GSPC")),
            "NASDAQ": ("^IXIC", _q("^IXIC")),
            "나스닥": ("^IXIC", _q("^IXIC")),
        }

        # v21: 본문에서 지수+절대값 패턴을 찾아 스냅샷 매칭 검증
        def _validate_index_number(match):
            prefix = match.group(1) or ""
            index_name = match.group(2)
            suffix = match.group(3) or ""
            number = match.group(4)
            
            snap_info = index_map.get(index_name.upper().replace(" ", ""))
            if not snap_info:
                snap_info = index_map.get(index_name)
            
            if snap_info and snap_info[1] is not None:
                snap_val = snap_info[1]
                if _is_within_tolerance(number, snap_val):
                    # 매칭 성공: 스냅샷 값으로 정확히 교체
                    return f"{prefix}{index_name}{suffix} {_fmt(snap_val)} (snapshot 기준)"
                else:
                    # 매칭 실패: 스냅샷 값으로 교체 + 경고
                    return f"{prefix}{index_name}{suffix} {_fmt(snap_val)} (snapshot 기준, 본문 {number} 불일치→수정)"
            else:
                # 스냅샷 없음
                return f"{prefix}{index_name}{suffix} (스냅샷 없음, 근거 미확보)"

        # 지수 + 숫자 패턴 매칭
        index_pattern = r"(현재|지금|오늘)?\s*(KOSPI|코스피|KOSDAQ|코스닥|S&P\s?500|SPX|NASDAQ|나스닥)\s*(지수|가|는|이)?\s*([0-9][0-9,\.]{2,})"
        text = re.sub(index_pattern, _validate_index_number, text, flags=re.IGNORECASE)

        # v21 종목 가격 검증: "XXX원" 패턴에서 스냅샷 매칭 (큰 금액만)
        def _validate_krw_price(match):
            number = match.group(1)
            try:
                val = float(number.replace(",", ""))
                # 10만원 이상의 가격만 검증 대상 (지수/종목가 혼동 방지)
                if val < 100000:
                    return match.group(0)
                # 스냅샷에 해당 가격대 종목이 있는지 확인
                if mkt_ok:
                    # 스냅샷 OK인 경우 그대로
                    return match.group(0)
                else:
                    # 스냅샷 없음: 가격 제거
                    return "(가격 스냅샷 미확보)"
            except Exception:
                return match.group(0)

        # 손절/익절/목표 등 절대값 → % 강제 (스냅샷 없을 때)
        if not mkt_ok:
            text = re.sub(r"(목표가|목표)\s*[:：]?\s*([0-9][0-9,]{2,})\s*원", r"\1: +15~20% (스냅샷 없음→%)", text)
            text = re.sub(r"(손절|손절가|스탑|STOP)\s*[:：]?\s*([0-9][0-9,]{2,})\s*원", r"\1: -7~10% (스냅샷 없음→%)", text)
            text = re.sub(r"(익절|TP)\s*[:：]?\s*([0-9][0-9,]{2,})\s*원", r"\1: +20~25% (스냅샷 없음→%)", text)
            # 큰 지수 절대값 차단 (KOSPI 4800 등)
            text = re.sub(r"(코스피|KOSPI)\s*(지수)?\s*([2-9][0-9]{3})", r"\1 (스냅샷 없음, 수치 미확보)", text)
            text = re.sub(r"(코스닥|KOSDAQ)\s*(지수)?\s*([0-9]{3,4})", r"\1 (스냅샷 없음, 수치 미확보)", text)

        return text
        # Common markers
        markers = ["검증 리포트", "GO_SCHEMA:", "Sentinel v", "validation error for IdeaCard"]
        # If marker exists, drop everything from the first marker occurrence.
        for mk in markers:
            idx = text.find(mk)
            if idx != -1:
                return text[:idx].rstrip()
        return text

    def _clean_response(self, response: str, is_analysis: bool = False) -> str:
        """
        응답 정제 (v4.0 - 3중 방어막)
        
        변경사항:
        - [NEW] 금지 문구 강제 제거 (최후의 보루)
        - 길이 제한 완화 (1000  5000, 분석 시 무제한)
        - 겸손/한계 문구 제거 로직 축소 (날짜 관련만 유지)
        """
        import re
        
        # [FIX v17.1] None 방어 - response가 None이면 빈 응답 반환
        if response is None:
            return "알겠어요! 🤔"
        if not isinstance(response, str):
            response = str(response)
        if not response.strip():
            return "알겠어요! 🤔"
        
        # ============================================
        #  0. 금지 문구 강제 제거 (3중 방어막 - 최후의 보루)
        # AI가 뭔 짓을 해도 이 문구는 절대 출력 안 됨
        # ============================================
        BANNED_PATTERNS = [
            # 기존 패턴
            r"사용자가\s*이전에\s*말한\s*정보.*?답변할\s*것[.!?]*",
            r"\[기억:.*?\]",
            r"\[사용자\s*이름:.*?\]",
            r"\[사용자가\s*좋아하는\s*것:.*?\]",
            r"\[과거\s*대화:.*?\]",
            r"반드시\s*참고하여\s*답변",
            r"참고하여\s*답변할\s*것",
            # NEW: 컨텍스트 노출 차단 (v4.0)
            r"이\s*사용자의\s*이름은.*?입니다\.?",
            r"사용자가\s*좋아하는\s*것은.*?입니다\.?",
            r"사용자가\s*싫어하는\s*것은.*?입니다\.?",
            r"이전에\s*사용자가\s*말한\s*내용:.*",
            r"과거에\s*한\s*말:.*",
            r"\(참고\s*정보.*?\)",
            r"\(참고:.*?\)",
            # NEW v4.3: API 에러 메시지 제거 (Gemini quota 등)
            r"❌\s*Gemini 오류:.*?(?=\n\n|\Z)",
            r"429 You exceeded your current quota.*?(?=\n\n|\Z)",
            r"Quota exceeded for metric:.*?(?=\n\n|\Z)",
            r"quota_metric:.*?(?=\n\n|\Z)",
            r"quota_id:.*?(?=\n\n|\Z)",
            r"quota_dimensions\s*\{.*?\}",
            r"violations\s*\{.*?\}",
            r"Please retry in \d+.*?(?=\n|\Z)",
            r"\[links\s*\{.*?\}\]",
            r"retry_delay\s*\{.*?\}",
            r"https?://ai\.google\.dev[^\s]*",
            r"generativelanguage\.googleapis\.com[^\s]*",
            # NEW v4.4: DeepSeek <think> 태그 및 환각 방지
            r"<think>.*?</think>",
            r"이again\.\s*seriously\.\s*😉",
            r"seriously\.\s*😉",
            r"Wait,\s*I\s*need\s*to\s*check",
            r"Let\s*me\s*think",
        ]
        
        cleaned = response
        for pattern in BANNED_PATTERNS:
            cleaned = re.sub(pattern, "", cleaned, flags=re.IGNORECASE | re.DOTALL)
        
        # 1. 날짜 관련 패턴만 정리 (학습 한계 언급 제거)
        date_patterns = [
            r"[^\n]*2024년[^\n]*제 학습[^\n]*[.\n]",
            r"[^\n]*학습 데이터가 [^\n]*년[^\n]*[.\n]",
        ]
        for pattern in date_patterns:
            cleaned = re.sub(pattern, "", cleaned, flags=re.MULTILINE)
            
        # 2. 이모지 과다 사용 억제 (연속된 이모지 2개로 축소)
        cleaned = re.sub(r'([^\w\s,.\?!]){3,}', r'\1\1', cleaned)

        # 3. 빈 줄 정리 (3줄 이상 빈칸 -> 2줄)
        cleaned = re.sub(r'\n{3,}', '\n\n', cleaned).strip()
        
        # === v4.1: 마크다운 포맷팅 개선 ===
        # 코드블록 정리 (중첩된 코드블록 방지)
        cleaned = re.sub(r'```\s*```', '', cleaned)
        
        # 섹션 헤더 앞에 빈줄 추가 (가독성)
        cleaned = re.sub(r'([^\n])\n(#{1,3}\s)', r'\1\n\n\2', cleaned)
        
        # 리스트 항목 사이 불필요한 빈줄 제거
        cleaned = re.sub(r'(\n- [^\n]+)\n\n(- )', r'\1\n\2', cleaned)
        
        # 4. 무한 반복 패턴 감지 및 차단
        sentences = cleaned.split('.')
        if len(sentences) > 10:
            seen_count = {}
            unique_sentences = []
            for s in sentences:
                s = s.strip()
                if not s:
                    continue
                seen_count[s] = seen_count.get(s, 0) + 1
                if seen_count[s] <= 2:
                    unique_sentences.append(s)
            cleaned = '. '.join(unique_sentences)
            if unique_sentences:
                cleaned += '.'
        
        # 5. 길이 제한 (분석 요청이면 무제한, 아니면 5000자)
        max_length = 50000 if is_analysis else 5000
        if len(cleaned) > max_length:
            cleaned = cleaned[:max_length].rsplit(' ', 1)[0] + "..."
        
        # 6. 내용 증발 시 복구
        if not cleaned or len(cleaned) < 5:
            return "알겠어요! "
            
        return cleaned

        return "알 수 없는 엔진"


if __name__ == "__main__":
    print("Maestro v2.0 Loaded - Full Integration")
    m = Maestro()
    print(f"Status: {m.get_status()}")
