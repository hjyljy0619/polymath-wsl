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
- DeepSeekOracle 추가 (추론/가설 생성)
- EngineRouter 추가 (4역할 분리: Reasoner/Synthesizer/Fast/Local)
- oracle_getter 패턴 적용 (Alchemist/Sentinel)
- Frame Selector 통합 (문제별 Top 3-7 렌즈 선택)
"""

import json
import os
import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any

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
from .deepseek_oracle import DeepSeekOracle  # NEW!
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
from .agents import ChatAgent, AnalysisAgent, TranslationAgent  # NEW v4.0!
from .idea_store import IdeaStore
from .contracts import IdeaCard, EvidenceBundle, EvidenceItem
from .gates_v35 import ValidatedGatePipeline, EvidenceBundleV1, IdeaCardV1
from .diversity_matcher import select_pairs
from .feedback_learner import FeedbackLearner
from .prompt_improver import PromptImprover

# VaultDB (persistent memory/evidence)
try:
    from .vault_db import vault
except Exception:
    vault = None



class Maestro:
    """
    마에스트로 v3.0 - 초학문적 천재 AI 오케스트라 지휘자
    
    4역할 엔진 구조:
    - DeepSeek (Reasoner): 추론/가설 생성
    - Gemini (Synthesizer): 최종 종합/리포트
    - Groq (Fast): 빠른 응답
    - Ollama Llama (Local): 백업/오프라인
    """
    
    def __init__(self, project_root: Path = None):
        if project_root is None:
            project_root = Path(__file__).parent.parent
        
        self.project_root = project_root
        self.dna_path = project_root / "dna"
        self.spells_path = project_root / "spells"
        
        # === 1. LLM 엔진 초기화 (4종) ===
        print("[DEBUG] Maestro: Init Oracles...")
        self.local_oracle = LocalOracle()
        self.cloud_oracle = CloudOracle()
        self.groq_oracle = GroqOracle()
        self.deepseek_oracle = DeepSeekOracle()  # NEW: 추론 전용
        self.logic = LogicCore()
        
        # Engine Router 초기화 (역할 기반 라우팅)
        self.engine_router = EngineRouter(
            deepseek=self.deepseek_oracle,
            cloud=self.cloud_oracle,
            flash=self.groq_oracle,
            local=self.local_oracle
        )
        
        # oracle_getter 생성 (Alchemist/Sentinel용)
        # create_oracle_getter는 Dict[str, Oracle]을 받아야 함
        self._oracle_getter = create_oracle_getter({
            "reasoner": self.deepseek_oracle,
            "verifier": self.cloud_oracle,
            "synth": self.cloud_oracle,
            "fast": self.groq_oracle,
            "local": self.local_oracle
        })
        
        # 기본 활성 엔진 설정 (Groq > Cloud > Local)
        self.active_engine = "local"
        if self.groq_oracle.is_available():
            self.active_engine = "flash"
        elif self.cloud_oracle.is_available():
            self.active_engine = "cloud"
        
        # DeepSeek 상태 출력
        if self.deepseek_oracle.is_available():
            print(f" DeepSeek Reasoner: {self.deepseek_oracle.model}")
        else:
            print(" DeepSeek 미설치. 'ollama pull deepseek-r1:1.5b' 실행 권장")
        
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
        # ChatAgent: 빠른 클라우드 엔진 우선 (Groq > Gemini > Local)
        print(f"[DEBUG] Groq available: {self.groq_oracle.is_available()}")
        print(f"[DEBUG] Gemini available: {self.cloud_oracle.is_available()}")
        print(f"[DEBUG] Local available: {self.local_oracle.is_available()}")
        
        chat_oracle = self.groq_oracle if self.groq_oracle.is_available() else (
            self.cloud_oracle if self.cloud_oracle.is_available() else self.local_oracle
        )
        print(f"[DEBUG] Selected chat_oracle: {type(chat_oracle).__name__}")
        
        self.chat_agent = ChatAgent(oracle=chat_oracle, memory=self.conversation)
        self.analysis_agent = AnalysisAgent(oracle=self._get_active_oracle())
        self.translation_agent = TranslationAgent(oracle=chat_oracle)
        
        # === 7. Emergence Pipeline (v6.0 Modular) ===
        self.emergence = EmergencePipeline(self)
        
        print("[OK] Best Practice Router v4.0 initialized")
        
        # 현재 모드
        self.current_mode = "chat"
        
        # === NEW v4.1: 분석 깊이 모드 (기본값: Quick) ===
        self.analysis_depth = "quick"
        
        # 엔진 상태 출력
        status = self.engine_router.get_status()
        available = [k for k, v in status["engines"].items() if v["available"]]
        print(f"[OK] Available engines: {available}")

    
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
    
    
    # =========================
    # Quality / Freshness guards
    # =========================
    def _is_time_sensitive(self, text: str) -> bool:
        t = (text or "").lower()
        keywords = [
            "오늘", "지금", "현재", "방금", "실시간", "latest",
            "코스피", "코스닥", "s&p", "sp500", "나스닥", "dow",
            "환율", "금리", "채권금리", "yield", "usdkrw", "달러",
            "가격", "시세", "몇이야", "얼마", "몇이냐"
        ]
        if any(k in t for k in keywords):
            return True
        # explicit year/month/day patterns
        if re.search(r"20\d{2}[\./년\s]+\d{1,2}[\./월\s]+\d{1,2}", t):
            return True
        return False

    def _context_has_snapshot(self, ctx: str) -> bool:
        c = (ctx or "")
        return ("[시장스냅샷]" in c) or ("market_snap" in c) or ("captured_at" in c) or ("snapshot_id" in c)

    def _strip_bad_meta(self, text: str) -> str:
        if not text:
            return text
        bad_patterns = [
            r"현재 제가 가지고 있는 정보는\s*20\d{2}년\s*\d{1,2}월.*?\.",
            r"제 지식은\s*20\d{2}년.*?까지",
            r"학습\s*데이터.*?까지",
            r"제가\s*인터넷\s*접근이\s*없어서.*?\.",
        ]
        out = text
        for pat in bad_patterns:
            out = re.sub(pat, "", out, flags=re.IGNORECASE | re.DOTALL)
        # trim excessive whitespace
        out = re.sub(r"\n{3,}", "\n\n", out).strip()
        return out

    def _llm_generate_best_effort(self, prompt: str, temperature: float = 0.3) -> Optional[str]:
        # Prefer fast for rewrite, then cloud, then local
        for oracle in [getattr(self, "groq_oracle", None), getattr(self, "cloud_oracle", None), getattr(self, "local_oracle", None)]:
            try:
                if oracle and hasattr(oracle, "is_available") and oracle.is_available():
                    return oracle.generate(prompt, temperature=temperature)
            except Exception:
                continue
        return None

    def _rewrite_natural(self, draft: str, user_input: str, ctx: str) -> str:
        prompt = f"""당신은 한국어 대화 품질 개선 편집자입니다.
사용자 질문: {user_input}

컨텍스트(요약):
{(ctx or '')[:800]}

아래 초안을 더 자연스럽고 맥락에 맞게 고치세요.
규칙:
- '정말이지요', '그건 맞습니다' 같은 기계적 표현 금지
- '학습/지식 제한' 같은 메타 언급 금지
- 시간/시세/지표가 필요한 질문인데 확실한 근거가 없으면 '확정 불가' + 다음 행동(스냅샷 갱신/필요 데이터)을 안내
- 길이: 2~6문장

초안:
{draft}

개선된 답변만 출력:
"""
        rewritten = self._llm_generate_best_effort(prompt, temperature=0.2)
        return (rewritten or draft).strip()

    def _apply_dialogue_guardrails(self, response: str, user_input: str, full_context: str) -> str:
        resp = (response or "").strip()
        resp = self._strip_bad_meta(resp)

        # Time-sensitive 질문인데 스냅샷 근거가 없으면 "확정 금지"
        if self._is_time_sensitive(user_input) and not self._context_has_snapshot(full_context):
            guidance = (
                "지금 질문은 '현재 시세/지표'가 필요한 유형이라, 제 답변이 정확하려면 **시장 스냅샷(지표/환율/지수)**이 필요합니다.\n\n"
                "가능한 다음 행동 중 하나를 해주세요.\n"
                "1) Polymath Pro에서 **시장 스냅샷 갱신**(KR/US) 실행\n"
                "2) 또는 현재 수치(예: 코스피/환율/금리)를 한 줄로 붙여주면 그 값 기준으로 바로 해석/전략화하겠습니다."
            )
            return guidance

        # 어색한 말투/메타 패턴 감지 시 1회 리라이트
        awkward = any(p in resp for p in ["정말이지요", "그건 맞습니다", "알겠습니다. 수정하여 기억", "제가 가지고 있는 정보는"])
        if awkward or ("2023" in resp and "코스피" in user_input):
            resp = self._rewrite_natural(resp, user_input, full_context)

        return resp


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
    
    def _build_system_prompt(self, depth_mode: str = "quick") -> str:
        """시스템 프롬프트 구성 (명확한 지시)"""
        prompt = """너는 Polymath, 친근하고 예의 바른 AI야.

규칙:
1. 항상 **해요체(존댓말)**로 답해.
2. **간단한 대화는 1~2문장**으로 짧게 답해. 이모지는 1개만.
3. **단순 정보(예: "나 밥 먹었어")에는 "알겠어요"라고 하되, 명령이나 요청("분석해", "수정해")에는 절대 "알겠어요"만 하지 말고 바로 작업을 수행해.**
4. **확인 질문 ("맞지?", "그렇지?", "맞아?")**에는 무조건 동의하지 마. 대신: (1) 요지 재진술 ("~라고 말씀하시는 거죠?"), (2) 근거/전제 확인 ("이건 ~를 가정한 건가요?"). 틀리면 정정해.
5. **"또?", "더?", "뭐가 더 있어?" 같은 후속 질문은 "더 있는지 물어보는 것"이다. 기억을 확인해서 답해.**
6. **주어 혼동 금지**: "나/내"는 AI(폴리매스), "너/네"는 사용자. 절대 헷갈리지 마.
7. **피드백 감지**: "이상해", "자연스럽지 않아" 같은 말은 사용자 피드백이다. "죄송해요, 어떤 부분이 이상했나요?"라고 물어봐.
8. **설명/분석 요청**: "분석해", "어떤 로직이야?" 같은 요청에는 **상세하고 깊이 있게** 설명하라. 2번 규칙(짧게)을 무시해.
9. **파일 분석**: 파일을 읽었으면 반드시 그 내용을 바탕으로 답하라. 절대 지어내지(Hallucination) 마.
10. **포맷 엄수**: 프롬프트에 제시된 "분석 포맷"이나 "수정 지시"가 있다면 **토씨 하나 틀리지 말고 그 형식을 그대로 따라라.** 서론/본론/결론 덧붙이지 마.
11. ** [필수] 한국어 전용**: 모든 응답은 **100% 한국어**로 작성해. 파일명, 함수명, 변수명은 원본 그대로 쓰되, **설명과 분석 내용은 절대 영어로 쓰지 마.** 예: "data fetching"  "데이터 가져오기", "defense logics"  "방어 로직".
12. ** [필수] 의견 제시**: 분석 요청 시 단순 구조 나열만 하지 말고, 반드시 **"내 의견"** 섹션에서 **장점, 단점, 개선 제안**을 제시해.
13. **메타 코멘트 금지**: "과거 대화를 다시 살펴봤습니다", "이전에 말씀하셨습니다", "기억하겠습니다" 같은 말은 쓰지 마.
14. **인용/복붙 금지**: 사용자의 말을 그대로 인용하거나 문장 구조를 뒤집어 반복하지 마.

예시:
- "초콜릿 좋아해" (정보)  "네, 알겠어요! 기억할게요 "
- "뭘 좋아해?" (질문)  "초콜릿과 생크림케익 좋아하신다고 하셨어요! "
- "너 학습해?" (질문)  "네, 대화를 통해 배우고 기억해요! "
- "너 진화하는거 맞지?" (확인)  "네, 맞아요! "
- "이 폴더 분석해줘" (분석 요청)  파일을 읽고 상세하게 설명 (여러 문장 가능)
- "내가 무슨 작업하는지 설명해봐" (설명 요청)  파일을 분석하고 상세하게 설명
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
        context_parts = []
        
        # 1. 대화 맥락 (최근 3턴)
        conv_context = self.conversation.get_context(n_recent=3)
        if conv_context:
            context_parts.append(conv_context)
        
        # 2. 벡터 DB 장기 기억 (학습 & 진화 기능) - 초기화 후 재활성화
        if self.memory.is_available():
            rag_context = self.memory.get_relevant_context(query)
            if rag_context:
                # 길이 제한 (500자로 확대)
                rag_context = rag_context[:500]
                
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
                        context_parts.append(f"\n{ds_ctx[:1200]}\n")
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
        # 핵심 주제 추출
        topic = query[:100] if len(query) < 100 else query[:100] + "..."

        # 배경 정보 수집
        background_parts = []
        if file_context:
            background_parts.append(f"[파일] {file_context[:300]}")
        if search_context:
            background_parts.append(f"[웹검색] {search_context[:300]}")
        if logic_context:
            background_parts.append(f"[규칙추론] {logic_context[:200]}")

        # 메모리 검색
        if self.memory.is_available():
            memory_hits = self.memory.get_relevant_context(query)
            if memory_hits:
                background_parts.append(f"[과거기억] {memory_hits[:200]}")
            # 내부 공식 자료(데이터셋) 검색
            if hasattr(self.memory, "search_datasets"):
                try:
                    ds_hits = self.memory.search_datasets(query, max_results=2)
                    if ds_hits:
                        background_parts.append(f"[내부자료] {ds_hits[:400]}")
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
        
        # === 0. 대기 중인 파일 수정 승인 처리 ===
        pending_proposals = self.file_writer.get_pending_proposals()
        if pending_proposals:
            last_proposal = pending_proposals[-1]
            pid = last_proposal['id']
            
            # 긍정 응답 감지 (수정 승인)
            approval_keywords = ["yes", "ok", "go", "approve", "confirm"]
            if any(k == user_input.strip().lower() or user_input.startswith(k) for k in approval_keywords):
                success, msg = self.file_writer.apply_modification(pid)
                return msg + "\n\nModification approved! "
            
            # 부정 응답 감지 (취소)
            cancel_keywords = ["no", "cancel", "stop", "reject"]
            if any(k == user_input.strip().lower() for k in cancel_keywords):
                success, msg = self.file_writer.cancel_modification(pid)
                return "Cancelled modification. "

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
        
        # [Refactor v6.1] MEMORY_* 및 CHAT 의도 통합 처리
        # 기존의 Fast-Path MEMORY 처리를 제거하고, 모든 기억 관련 질문을
        # 맥락 기반(Context-Aware) 로직으로 통합하여 유연성 확보함
        
        chat_related_intents = ["CHAT", "POSITIVE_FEEDBACK", "MEMORY_NAME", "MEMORY_LIKES", "MEMORY_CORRECTION"]
        # MEMORY_로 시작하거나 위 리스트에 포함되면 처리
        is_chat_intent = (intent in chat_related_intents) or intent.startswith("MEMORY_")

        if is_chat_intent and not file_content:
            # 프로필 정보 가져오기 (두 메모리 합침)
            conv_profile = self.conversation.get_user_profile()
            mem_profile = self.memory.get_user_profile()
            name = conv_profile.get("name") or mem_profile.get("name")
            
            # likes 병합 (중복 제거, 조사 정리)
            all_likes = []
            for item in (conv_profile.get("likes", []) + mem_profile.get("likes", [])):
                # 조사 제거 시 최소 2글자 유지 (포도→포 방지)
                clean_item = item.rstrip("을를이가은는")
                # '도'는 단독 조사로 쓰이므로, 결과가 2글자 이상일 때만 제거
                if len(clean_item) > 2 and clean_item.endswith("도"):
                    clean_item = clean_item[:-1]
                if clean_item and clean_item not in all_likes:
                    all_likes.append(clean_item)
            likes = all_likes
            
            # === v6.0: 기억 질문만 고정 응답, 나머지는 LLM에게 맥락 전달 ===
            # 명확한 기억 질문 패턴만 체크 (이름/좋아하는것)
            text_lower = user_input.lower()
            
            # 이름 질문
            if any(kw in text_lower for kw in ["내 이름", "내가 누구", "나 누구", "날 뭐라고"]) and name:
                response = f"{name}님이시잖아요! 기억하고 있어요."
                self.conversation.add_turn(user_input, response)
                return response
            
            # 좋아하는것 질문 (v4.2 - 패턴 대폭 확장)
            like_question_patterns = [
                # 직접 질문
                "뭐 좋아", "뭘 좋아", "무엇을 좋아", "무엇 좋아",
                "좋아하는 거", "좋아하는 것", "좋아하는거", "좋아하는것",
                "좋아하는 게", "좋아하는게",
                # 기억 확인
                "뭐라고 했", "말했지", "말했어", "기억해", "기억나",
                "좋아한다고", "좋아한다",
                # 구체적 질문
                "좋아하는 음식", "좋아하는 과일",
            ]
            if any(kw in text_lower for kw in like_question_patterns):
                if likes:
                    likes_text = ", ".join(likes[:5])
                    response = f"{likes_text} 좋아하신다고 하셨어요!"
                    self.conversation.add_turn(user_input, response)
                    return response
                else:
                    # 아직 말해준 적 없는 경우
                    response = "아직 좋아하시는 것에 대해 말씀해주신 적이 없어요. 알려주시면 기억할게요!"
                    self.conversation.add_turn(user_input, response)
                    return response
            
            # === 나머지는 LLM에게 맥락 포함하여 위임 ===
            # (패턴 매칭 제거 - LLM이 맥락 보고 자연스럽게 응답)

            # [FIX v4.0] 이름 언급 필요 여부 확인 (물어보지 않았으면 프로필에서 제외)
            should_mention_name = any(kw in text_lower for kw in ["내 이름", "내가 누구", "나 누구", "날 뭐라고", "이름", "누구"])

            # [FIX v2.2] 대화 맥락 + 장기 기억 통합
            context_parts = []

            # 0. 사용자 프로필 주입 (v4.0 - 이름 언급 필요할 때만)
            merged_profile_parts = []
            if name and should_mention_name:
                merged_profile_parts.append(f"이름: {name}")
            if likes:
                merged_profile_parts.append(f"좋아하는 것: {', '.join(likes)}")
            
            if merged_profile_parts:
                context_parts.append("[사용자 프로필]\n" + "\n".join(merged_profile_parts))

            # 1. 최근 대화 기록 (최근 5턴) - 맥락 이해 핵심!
            conv_context = self.conversation.get_context(n_recent=5)
            if conv_context:
                context_parts.append(f"[최근 대화]\n{conv_context}")

            # 2. 장기 기억 (MemoryPalace)
            memory_context = self.memory.get_relevant_context(user_input)
            if memory_context:
                context_parts.append(f"[기억된 정보]\n{memory_context[:300]}")

            full_context = "\n\n".join(context_parts)

            # [NEW v4.2] 응답 생성 전에 이름/선호도 먼저 추출!
            # 이렇게 해야 "내 이름은 한정윤이야"라고 말한 같은 턴에 "한정윤님"으로 불러줄 수 있음
            self.conversation._extract_user_profile(user_input)
            if hasattr(self.memory, '_extract_info'):
                self.memory._extract_info(user_input)
            
            # [NEW v3.0] 메모리 시스템 동기화 - ConversationMemory와 MemoryPalace 프로필 동기화
            try:
                conv_profile = self.conversation.get_user_profile()
                mem_profile = self.memory.get_user_profile()
                
                # ConversationMemory -> MemoryPalace 동기화
                if conv_profile.get("name") and not mem_profile.get("name"):
                    if hasattr(self.memory, '_extracted_facts'):
                        self.memory._extracted_facts["이름"] = conv_profile["name"]
                        self.memory._save_facts()
                
                # MemoryPalace -> ConversationMemory 동기화
                if mem_profile.get("name") and not conv_profile.get("name"):
                    if "user_preferences" not in self.conversation.long_term:
                        self.conversation.long_term["user_preferences"] = {}
                    self.conversation.long_term["user_preferences"]["name"] = mem_profile["name"]
                    self.conversation._save_long_term()
                
                # 좋아하는 것 동기화
                conv_likes = conv_profile.get("likes", [])
                mem_likes = mem_profile.get("likes", [])
                if isinstance(mem_likes, str):
                    mem_likes = [mem_likes]
                
                # 합치고 중복 제거
                all_likes = list(set(conv_likes + mem_likes))
                if all_likes:
                    if hasattr(self.memory, '_extracted_facts'):
                        self.memory._extracted_facts["좋아하는것"] = all_likes
                        self.memory._save_facts()
                    if "user_preferences" not in self.conversation.long_term:
                        self.conversation.long_term["user_preferences"] = {}
                    self.conversation.long_term["user_preferences"]["likes"] = all_likes
                    self.conversation._save_long_term()
            except Exception as e:
                print(f"[WARN] Memory sync failed: {e}")

            # ChatAgent로 응답 생성
            response = self.chat_agent.run(user_input, full_context)

            # Quality/Freshness guardrails (v11)
            response = self._apply_dialogue_guardrails(response, user_input, full_context)


            # [NEW] 응답 저장 BEFORE return (대화 기록 유지)
            self.conversation.add_turn(user_input, response)
            if vault:
                try:
                    vault.save_chat_turn(session_id=session_id or 'default', user_message=user_input, assistant_message=response, meta={'intent': intent})
                except Exception:
                    pass
            if self.memory.is_available():
                self.memory.add_dialogue(user_input, response)
            
            # [NEW v3.0] 피드백 학습 시스템 연동
            try:
                feedback = self.feedback_learner.detect_feedback(user_input)
                if feedback:
                    self.feedback_learner.learn_from_feedback(
                        user_input=user_input,
                        ai_response=response,
                        feedback_type=feedback["type"]
                    )
            except Exception as e:
                print(f"[WARN] Feedback learning failed: {e}")

            return self._clean_response(response)
        
        # TRANSLATION: 번역  TranslationAgent
        if intent == "TRANSLATION":
            response = self.translation_agent.run(user_input)
            return self._clean_response(response)
        
        # === EMERGENT_IDEA: 창발적 아이디어 생성 (v4.2) ===
        if intent == "EMERGENT_IDEA":
            response = self.emergence.generate(user_input)
            return self._clean_response(response)
        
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
        
        # 파일 내용 처리
        file_context = ""
        block_reason = None
        is_analysis_request = False  # 분석 요청 여부
        
        # === 폴더/파일 분석/수정 요청 강화 감지 ===
        analysis_keywords = ["분석", "설명", "보고", "읽어", "열어", "뭐하", "작업"]
        modification_keywords = ["수정", "바꿔", "고쳐", "변경", "업데이트"]
        
        is_modification_request = False
        target_file_for_mod = None
        
        if any(kw in user_input for kw in analysis_keywords + modification_keywords):
            if any(kw in user_input for kw in modification_keywords):
                is_modification_request = True
            
            is_analysis_request = True # 수정도 분석이 선행되어야 함
            
            # 경로 추출 시 한글 조사 정리 (에서, 의, 에 등)
            import re
            path_match = re.search(r'([a-zA-Z]:[\\\/][^\s]+)', user_input)
            if path_match:
                raw_path = path_match.group(1)
                # 한글 조사 및 명사(폴더, 파일, 디렉토리) 제거 (반복 허용 +)
                # 예: v34폴더의 -> v34, v34내의 -> v34
                cleaned_path = re.sub(r'(폴더|디렉토리|파일|에서|에다가|에다|에|의|을|를|이|가|은|는|내|안|속|로|으로|까지|도|만)+$', '', raw_path)
                cleaned_path = cleaned_path.rstrip('.,')
                
                # 유사 경로 검색: 경로가 없으면 e:\temp\ 하위에서 찾기
                actual_path = None
                if Path(cleaned_path).exists():
                    actual_path = cleaned_path
                else:
                    # e:\v34  e:\temp\v34 시도
                    match = re.match(r'([a-zA-Z]:)[\\/](.+)', cleaned_path)
                    if match:
                        drive, rest = match.groups()
                        alt_path = Path(f"{drive}/temp/{rest}")
                        if alt_path.exists():
                            actual_path = str(alt_path)
                            print(f" 경로 보정: {cleaned_path}  {actual_path}")
                
                if actual_path:
                    if is_modification_request:
                         target_file_for_mod = actual_path

                    if Path(actual_path).is_dir():
                        success, result = self.file_reader.read_directory(actual_path)
                        if success:
                            file_context = result
                        else:
                            return f" 폴더 읽기 실패: {actual_path}\n이유: {result}"
                    else:
                        success, result = self.file_reader.read_file(actual_path)
                        if success:
                            file_context = result
                        else:
                            return f" 파일 읽기 실패: {actual_path}\n이유: {result}"
                else:
                     return f" 경로를 찾을 수 없습니다: {cleaned_path}\n(로컬 PC의 실제 경로인지 확인해주세요)"

        if file_content:
            file_context = file_content

        # 파일 컨텍스트가 없는데 파일 분석/수정 요청인 경우 방어 (단, EMERGENT_ANALYSIS는 제외)
        if (is_analysis_request or is_modification_request) and not file_context and intent != "EMERGENT_ANALYSIS":
            return " 분석할 파일 내용을 읽어오지 못했습니다. 경로가 정확한지 확인해주세요."
        elif not file_context:  # 위에서 이미 처리 안 됐으면
            detected_path, is_sensitive = self.file_reader.detect_file_request(user_input)
            
            if detected_path:
                if is_sensitive:
                    block_reason = f"보안 알림: 감지된 파일(`{Path(detected_path).name}`)에 민감한 정보가 포함될 수 있습니다. 내용을 읽어도 될까요?"
                else:
                    path_obj = Path(detected_path)
                    if path_obj.is_dir():
                         success, result = self.file_reader.read_directory(detected_path)
                    else:
                         success, result = self.file_reader.read_file(detected_path)
                    
                    if success:
                        file_context = result
                    else:
                        file_context = f"\n[파일 읽기 실패] {result}"

        if block_reason:
            return block_reason

        # === NEW: 웹 검색 결과 확보 ===
        current_time_str = datetime.datetime.now().strftime("%Y-%m-%d")
        date_context = f" [기준 날짜: {current_time_str}]"

        # [V7] Market Snapshot Injection for Chat Context
        mkt_snapshot_text = ""
        try:
            from polymath.market_scope import get_markets_from_env
            from polymath.market_snapshot import create_market_snapshot, build_market_snapshot_text
            
            # v4.x logic for chat - keep context light but informative
            markets = get_markets_from_env(default=("KR", "US"))
            mkt_snap = create_market_snapshot(markets=markets) 
            mkt_snapshot_text = build_market_snapshot_text(mkt_snap)
            # [V8] Explicit tag for Sentinel to anchor on
            date_context += f"\n[MARKET SNAPSHOT]\n{mkt_snapshot_text}\n"
        except Exception as e:
            print(f"[V7] Market Snapshot injection failed for chat: {e}")
        
        search_context = ""
        # 파일이 없을 때만 검색 (파일 분석 집중을 위해)
        # 검색 트리거 키워드 확장
        search_triggers = ["뉴스", "소식", "근황", "요약", "타임즈", "저널", "기사", "보도", "동향"]
        should_search = self._detect_search_intent(user_input) or any(kw in user_input for kw in search_triggers)
        
        if not file_content and should_search:
            try:
                # 검색어 추출 (간단히 전체 쿼리 사용)
                search_query = user_input
                # 뉴스 요청이면 '뉴스' 키워드 붙여서 검색 강화
                if any(kw in user_input for kw in ["뉴스", "소식", "타임즈", "저널"]) and "뉴스" not in search_query:
                    search_query += " 뉴스"
                
                # 검색 수행
                search_result = self.search_tool.search(search_query)
                if search_result and "검색 결과가 없습니다" not in search_result:
                    search_context = f"\n\n{search_result}\n"
            except Exception as e:
                print(f"Search error: {e}")

        # === NEW: Logic Core Calculation (Calculator) ===
        logic_context = ""
        try:
            # 1. 명리학/사주 분석 트리거
            if any(kw in user_input for kw in ["명리", "사주", "운세", "관점"]):
                target_date = "2026-01-08" # Default
                if "미국" in user_input and "건국" in user_input:
                    target_date = "1776-07-04"
                myeongri_result = self.logic.get_myeongri_analysis(target_date)
                logic_context += f"{myeongri_result}\n"
            
            # 2. 회계/경제 분석 트리거
            if any(kw in user_input for kw in ["회계", "재무", "경제", "GDP"]):
                target_entity = "Unknown"
                if "미국" in user_input: target_entity = "미국"
                elif "애플" in user_input: target_entity = "애플"
                
                if target_entity != "Unknown":
                    finance_result = self.logic.get_financial_analysis(target_entity)
                    logic_context += f"{finance_result}\n"
            
            # 3. 수학 계산 트리거
            if any(kw in user_input for kw in ["계산", "풀어", "x=", "방정식", "+", "-", "*", "/"]):
                math_result = self.logic.calculate_math(user_input)
                if "오류" not in math_result:
                    logic_context += f"{math_result}\n"
            
            # 4. 물리학 계산 트리거
            if any(kw in user_input for kw in ["시속", "km/h", "거리", "속력", "에너지", "질량", "F=ma", "힘"]):
                physics_result = self.logic.calculate_physics(user_input)
                if "인식된 물리 공식이 없습니다" not in physics_result:
                    logic_context += f"{physics_result}\n"
            
            # 5. 통계 트리거
            if any(kw in user_input for kw in ["평균", "표준편차", "통계", "분산"]):
                stats_result = self.logic.calculate_statistics(user_input)
                if "분석할 숫자 데이터가 없습니다" not in stats_result:
                    logic_context += f"{stats_result}\n"
            
            # 6. 천문학 트리거
            if any(kw in user_input for kw in ["별자리", "천문", "행성", "태양", "운세"]):
                astro_result = self.logic.get_astronomy_info()
                logic_context += f"{astro_result}\n"
            
            # 7. 법률 트리거
            if any(kw in user_input for kw in ["법", "계약", "헌법", "형사", "노동", "법률"]):
                law_result = self.logic.get_law_reference(user_input)
                if "관련 법률 데이터가 없습니다" not in law_result:
                    logic_context += f"{law_result}\n"
            
            # 8. 퀀트/트레이딩 트리거
            if any(kw in user_input for kw in ["퀀트", "샤프", "낙폭", "mdd", "rsi", "레짐", "백테스트", "알파", "베타"]):
                quant_result = self.logic.get_quant_analysis(user_input)
                if "인식된 퀀트 키워드가 없습니다" not in quant_result:
                    logic_context += f"{quant_result}\n"
                    
        except Exception as e:
            print(f"Logic Core Error: {e}")
            
        print(f"DEBUG: Logic Context Size: {len(logic_context)}") # Debug Log
        if logic_context: print(f"DEBUG: Logic Content: {logic_context[:100]}...")

        # === REACTIVATED: Alchemist Cross-Lens Analysis for Emergent Intelligence ===
        alchemist_insight = ""
        # 1. 이전 응답에 이미 창발 분석이 있었는지 확인 (중복 방지)
        # 2. 명확한 요청일 때만 트리거 (트리거 강화)
        # 창발/렌즈 트리거 확장 (오늘/사건/이슈/아이디어/제안 포함)
        alchemist_trigger_keywords = [
            "분석해줘", "관점으로", "어떻게 생각해", "창발", "창발적", "심층 분석", "다각도", "의견",
            "아이디어", "제안", "발견", "사건", "이슈", "동향", "뉴스",
        ]
        is_alchemist_needed = any(kw in user_input for kw in alchemist_trigger_keywords)

        # Intent가 EMERGENT_ANALYSIS면 무조건 발동 (사용자가 기대하는 핵심 기능)
        if intent == "EMERGENT_ANALYSIS":
            is_alchemist_needed = True
        
        # 파일 분석 요청인 경우 무조건 천리안 발동
        if is_analysis_request and file_context:
            is_alchemist_needed = True
        
        # 잡담이나 짧은 질문에는 발동 금지
        if is_alchemist_needed and len(user_input) > 5:
            try:
                print(f" Alchemist Analysis Triggered for: {user_input[:20]}...")

                # 컨텍스트 풍부화
                enriched_ctx = self._build_enriched_context(
                    query=user_input,
                    file_context=file_context,
                    search_context=search_context,
                    logic_context=logic_context
                )

                # 1. Cross-Lens Analysis (풍부한 컨텍스트 전달)
                cross_result = self.alchemist.cross_lens_analysis(
                    topic=enriched_ctx["topic"],
                    background=enriched_ctx["background"]
                )
                if cross_result.get("cross_analysis"):
                    alchemist_insight += f"\n\n##  초학문적 창발 분석\n{cross_result['cross_analysis']}"

                # 2.  천리안: Deep Thought (5-Whys + 학제간 융합)
                if hasattr(self.alchemist, 'analyze_deep_thought'):
                    deep_thought = self.alchemist.analyze_deep_thought(
                        topic=enriched_ctx["topic"],
                        context=enriched_ctx["full_context"]
                    )
                    if deep_thought:
                        alchemist_insight += f"\n\n##  천리안 심층 분석 (Deep Thought)\n{deep_thought}"
                        print(" analyze_deep_thought executed!")
                        
            except Exception as e:
                try:
                    print(f"Alchemist error: {e}")
                except:
                    print("Alchemist error occurred (encoding issue)")
        else:
             # 무조건 트리거되는 문제 해결
             pass

        # 프롬프트 조합 (날짜 정보 + Logic Core + Alchemist 창발 분석)
        if file_context:
            if is_modification_request:
                # 파일 수정 요청인 경우: 코드 작성 지시
                analysis_instruction = """
** 수정 지시:**
위 코드를 사용자의 요청에 맞게 수정하여 **전체 코드**를 새로 작성해주세요.

**규칙:**
1. **전체 코드 반환**: 수정된 부분만 보여주지 말고, 파일 전체 내용을 출력하세요.
2. **코드 블록**: 반드시 ```언어 ... ``` 형식으로 감싸주세요.
3. **주석 보존**: 기존 주석이나 중요한 로직을 함부로 삭제하지 마세요.
4. **설명 생략**: 코드 블록 외의 설명은 최소화하세요.

지금 바로 수정된 코드를 작성해주세요.
"""
            else:
                # 일반 분석 요청인 경우 (사용자 요청 스타일 반영: 깔끔한 정리, 이모지 활용, 문서 요약 금지)
                analysis_instruction = """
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

            full_prompt = f"{context}\n{file_context}\n{analysis_instruction}\n사용자 질문: {user_input}{date_context}"
        elif search_context or logic_context or alchemist_insight:
            full_prompt = f"{context}\n"
            if search_context:
                full_prompt += f"\n{search_context}\n"
            if logic_context:
                full_prompt += f"\n[ 규칙 기반 추정 (Heuristic)] [검증필요]\n이 정보는 템플릿/규칙 기반으로 계산된 참고 자료입니다. 실제 값과 다를 수 있으니 비판적으로 해석하세요.\n{logic_context}\n"
            if alchemist_insight:
                full_prompt += f"\n{alchemist_insight}\n"
            
            full_prompt += f"\n[지시] 제공된 [MARKET SNAPSHOT] 수치를 최우선 근거로 사용하여 답변하라.\n사용자 질문: {user_input}{date_context}\n\n(위 정보와 창발적 분석을 종합하여 답변해 주세요.)"
        else:
            full_prompt = f"{context}\n[지시] 제공된 [MARKET SNAPSHOT] 수치를 최우선 근거로 사용하여 답변하라.\n사용자 질문: {user_input}{date_context}\n\n(기준 날짜: {current_time_str}. 만약 사용자가 최신 정보를 묻는다면 학습 데이터의 한계를 인정하고 보수적으로 답변하십시오.)"
        
        # 엔진 우선순위: Cloud(Gemini) -> Flash(Groq) -> Local (한국어 처리 품질 우선)
        engines_to_try = []
        if self.cloud_oracle.is_available(): engines_to_try.append("cloud")  # Gemini 우선
        if self.groq_oracle.is_available(): engines_to_try.append("flash")
        engines_to_try.append("local")
        
        response = "모든 엔진이 실패했습니다."

        # system_prompt 생성 (v4.1: 깊이 모드 적용)
        system_prompt = self._build_system_prompt(self.analysis_depth)

        for engine in engines_to_try:
            try:
                current_oracle = None
                if engine == "flash": current_oracle = self.groq_oracle
                elif engine == "cloud": current_oracle = self.cloud_oracle
                elif engine == "local": current_oracle = self.local_oracle

                if not current_oracle or not current_oracle.is_available():
                    continue

                kwargs = {
                    "prompt": full_prompt,
                    "system_prompt": system_prompt,
                    "temperature": 0.3 if self.current_mode == "검증" else 0.7
                }
                
                if engine == "cloud" and image_path:
                    kwargs["image_path"] = image_path
                
                response = current_oracle.generate(**kwargs)

                # 에러 응답 감지 (v4.3 - 강화: API 에러 포함)
                if not response:
                    continue
                
                # API 에러 패턴 체크 (Gemini quota 등)
                error_patterns = ["오류", "Error", "❌", "429", "quota exceeded", "Quota exceeded", 
                                  "violations", "quota_metric", "rate-limit", "retry in"]
                has_error = any(err in response for err in error_patterns)
                
                if has_error:
                    print(f"[Engine {engine}] API 에러 감지, 다음 엔진 시도...")
                    continue

                self.active_engine = engine
                break
                
            except Exception as e:
                print(f"Engine {engine} error: {e}")
                continue
        else:
            response = self._generate_placeholder_response(user_input)
        
                # v11: strip meta / apply freshness guardrails when possible
        try:
            response = self._strip_bad_meta(response)
        except Exception:
            pass

        # === v4.1: Sentinel 응답 검증 강화 ===
        if len(response) > 300:
            try:
                verification = self.sentinel.verify_response(response, user_input)
                verification_footer = self.sentinel.format_verification_footer(verification)
                if verification_footer:
                    response += verification_footer
                    print(f" Sentinel: 신뢰도 {verification['confidence']:.0%}")
            except Exception as e:
                print(f"[Sentinel] 검증 오류: {e}")
        
        # Alchemist 인사이트 추가 (LLM이 이미 반영했는지 확인)
        if alchemist_insight:
            if "초학문적 창발 분석" not in response and "천리안 심층 분석" not in response:
                response += alchemist_insight
        
        # 메모리 저장
        if self.memory.is_available():
            self.memory.add_dialogue(user_input, response)
        
        # 대화 기억 저장
        self.conversation.add_turn(user_input, response)
        
        # === 자가 진화: 자동 통찰 추출 (백그라운드) ===
        try:
            insights_saved = self.insight_extractor.process_dialogue(user_input, response)
            if insights_saved > 0:
                print(f" {insights_saved}개 통찰 학습 완료")
        except Exception as e:
            print(f"[Evolution] 통찰 추출 오류: {e}")
        
        # === 파일 수정 제안 생성 (수정 요청일 경우) ===
        if is_modification_request and target_file_for_mod:
            import re
            # 코드 블록 추출 (```python ... ```)
            code_match = re.search(r'```(?:\w+)?\s*(.*?)```', response, re.DOTALL)
            if code_match:
                new_code = code_match.group(1).strip()
                # 수정 제안 생성
                proposal = self.file_writer.propose_modification(
                    target_file_for_mod,
                    new_code,
                    reason=f"사용자 요청: {user_input}"
                )
                
                # 응답을 제안 미리보기로 대체
                response = proposal['preview']
            else:
                response += "\n\n 수정할 코드를 생성하지 못했습니다. 다시 시도해주세요."

        return self._clean_response(response)
    
    def _generate_placeholder_response(self, user_input: str) -> str:
        lenses = [lens['name'] for lens in self.prisms.get('lenses', [])]
        return f"[WARNING] Ollama 연결 필요. 'ollama serve'를 실행해주세요."
    
    def set_mode(self, mode: str) -> str:
        valid_modes = ["대화", "발상", "검증"]
        if mode in valid_modes:
            self.current_mode = mode
            return f"[{mode}] 모드로 전환되었습니다."
        return f"유효하지 않은 모드입니다."
    
    def get_lenses_info(self) -> str:
        """렌즈 정보 반환 (강화)"""
        info_parts = ["##  Polymath 7개 렌즈\n"]
        for lens in self.prisms.get("lenses", []):
            info_parts.append(f"### {lens['name']}")
            info_parts.append(f"- 핵심 질문: {lens['key_question']}")
            concepts = lens.get('core_concepts', [])
            if concepts:
                info_parts.append(f"- 핵심 개념: {', '.join(concepts)}")
            info_parts.append("")
        return "\n".join(info_parts)
    
    def get_status(self) -> Dict:
        return {
            "mode": self.current_mode,
            "active_engine": self.active_engine,
            "oracle_available": self._get_active_oracle().is_available(),
            "memory_available": self.memory.is_available() if hasattr(self, 'memory') else False,
            "alchemist_ready": hasattr(self, 'alchemist'),
            "sentinel_ready": hasattr(self, 'sentinel'),
            "lenses_count": len(self.prisms.get("lenses", []))
        }

    def _get_active_oracle(self):
        if self.active_engine == "cloud": return self.cloud_oracle
        elif self.active_engine == "flash": return self.groq_oracle
        return self.local_oracle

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


    def _clean_response(self, response: str, is_analysis: bool = False) -> str:
        """
        응답 정제 (v4.0 - 3중 방어막)
        
        변경사항:
        - [NEW] 금지 문구 강제 제거 (최후의 보루)
        - 길이 제한 완화 (1000  5000, 분석 시 무제한)
        - 겸손/한계 문구 제거 로직 축소 (날짜 관련만 유지)
        """
        import re
        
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



    # =========================
    # Daily Emergence (KR+US) v11
    # =========================
    def run_daily_emergence(self, focus: str = "투자/자산", include_v34: bool = True, markets: Optional[List[str]] = None) -> Dict[str, Any]:
        """하루 1회 '창발 아이디어'를 구조화된 카드로 생성하고 Vault에 저장한다.
        - markets: 예) ["KR","US"]
        - include_v34: v34 스크리너 스냅샷을 증거로 포함
        """
        import uuid as _uuid
        run_id = str(_uuid.uuid4())[:8]
        mk = markets or [m.strip().upper() for m in (os.getenv("DAILY_IDEA_MARKETS", "KR,US").split(",")) if m.strip()]
        mk = mk or ["KR","US"]

        # Evidence: market snapshot (best-effort)
        market_snap = None
        if vault:
            try:
                market_snap = vault.get_latest_market_snapshot(markets=mk)
            except Exception:
                market_snap = None

        v34_snap = None
        v34_cards = []
        if include_v34:
            try:
                from .adapters.screener_adapter import ScreenerAdapter
                adapter = ScreenerAdapter()
                v34_snap = adapter.get_snapshot()
                v34_cards = adapter.fetch_top_picks_as_cards(limit=3)
            except Exception:
                v34_snap = None
                v34_cards = []

        def _make_prompt(market_code: str) -> str:
            snap_text = json.dumps(market_snap, ensure_ascii=False)[:1800] if market_snap else ""
            v34_text = json.dumps(v34_snap, ensure_ascii=False)[:1200] if v34_snap else ""
            return f"""너는 '투자 아이디어를 현실적으로 실행'하는 초학문적 전략가다.
목표: {focus}
대상 시장: {market_code}

[증거: 시장 스냅샷(있으면)]
{snap_text}

[증거: v34 스크리너 스냅샷(있으면)]
{v34_text}

출력은 반드시 JSON 한 개로.
필수 필드:
- id, market, asset_class, title
- thesis (3~6문장, 구체적 인과 메커니즘 포함)
- action_plan: {{horizon, entry, add, trim, stop, sizing, checklist[]}}
- risk_plan: {{key_risks[], invalidation_triggers[], what_would_change_my_mind}}
- verification: {{metrics_to_track[], update_cadence, data_needs[]}}
- confidence (0~1), status (PROPOSED|ABSTAIN)

규칙:
- '현재 수치'가 필요하면 data_needs에 명시하고 status=ABSTAIN로.
- 최소 2개 이상의 invalidation_triggers를 반드시 포함.
- 실행 가능한 숫자/조건(예: -7% stop, 2주 확인 등)을 최소 3개 포함.
"""

        def _parse_json(text: str) -> Optional[Dict[str, Any]]:
            if not text:
                return None
            # extract first {...}
            m = re.search(r"\{[\s\S]*\}", text)
            if not m:
                return None
            try:
                return json.loads(m.group(0))
            except Exception:
                return None

        def _gate(idea: Dict[str, Any]) -> Dict[str, Any]:
            report = {"passed": True, "score": 100, "reasons": []}
            if not idea:
                return {"passed": False, "score": 0, "reasons": ["empty"]}
            ap = idea.get("action_plan") or {}
            rp = idea.get("risk_plan") or {}
            ver = idea.get("verification") or {}
            if not idea.get("title"):
                report["passed"] = False; report["score"] -= 30; report["reasons"].append("missing_title")
            if not idea.get("thesis"):
                report["passed"] = False; report["score"] -= 30; report["reasons"].append("missing_thesis")
            if len((rp.get("invalidation_triggers") or [])) < 2:
                report["passed"] = False; report["score"] -= 25; report["reasons"].append("invalidation<2")
            if len((ver.get("metrics_to_track") or [])) < 1:
                report["passed"] = False; report["score"] -= 15; report["reasons"].append("metrics<1")
            if len((ap.get("checklist") or [])) < 3:
                report["passed"] = False; report["score"] -= 10; report["reasons"].append("checklist<3")
            if idea.get("status") == "ABSTAIN":
                report["passed"] = False; report["reasons"].append("abstain_due_to_data")
            report["score"] = max(0, min(100, report["score"]))
            return report

        ideas = []
        for market_code in mk:
            prompt = _make_prompt(market_code)
            raw = self._llm_generate_best_effort(prompt, temperature=0.4)
            idea = _parse_json(raw)
            if not idea:
                idea = {
                    "id": f"idea_{market_code}_{run_id}",
                    "market": market_code,
                    "asset_class": "multi",
                    "title": f"{market_code} - 데이터 부족으로 보류",
                    "thesis": "시장 스냅샷/뉴스/지표가 없어서 확정적인 아이디어를 생성할 수 없습니다.",
                    "action_plan": {"horizon": "N/A", "checklist": []},
                    "risk_plan": {"key_risks": [], "invalidation_triggers": [], "what_would_change_my_mind": "스냅샷 제공"},
                    "verification": {"metrics_to_track": [], "update_cadence": "daily", "data_needs": ["시장 스냅샷(KR/US 지수/환율/금리)"]},
                    "confidence": 0.0,
                    "status": "ABSTAIN"
                }
            # normalize
            idea.setdefault("id", f"idea_{market_code}_{run_id}")
            idea.setdefault("market", market_code)
            idea.setdefault("status", "PROPOSED")

            gate = _gate(idea)
            ideas.append({"idea": idea, "gate": gate, "raw": raw})

            # Save to vault best-effort
            if vault:
                try:
                    vault.save_run(run_id, focus=f"{focus}:{','.join(mk)}")
                    vault.save_idea(idea, run_id=run_id)
                    vault.save_gate(idea.get("id"), gate["passed"], gate["score"], gate)
                except Exception:
                    pass

        return {
            "run_id": run_id,
            "markets": mk,
            "market_snapshot_present": bool(market_snap),
            "v34_snapshot_present": bool(v34_snap),
            "v34_cards": v34_cards[:3],
            "ideas": [{"id": x["idea"].get("id"), "market": x["idea"].get("market"), "title": x["idea"].get("title"), "passed": x["gate"]["passed"], "score": x["gate"]["score"], "reasons": x["gate"]["reasons"]} for x in ideas]
        }
