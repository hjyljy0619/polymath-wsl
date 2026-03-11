import re
import json
import datetime
from typing import Dict, List, Optional, Any
from .vault_db import vault
from .context_distiller import distiller

DEEP_MODE_KEYWORDS = [
    "분석", "심층", "상세", "기술", "멀티", "종합", "비교", "lens", "cross",
    "deep", "detailed", "in-depth", "thorough"
]

class DialogueManager:
    """
    V12: Dialogue & Memory Orchestrator.
    Handles context building, guardrails, and natural language refinement.
    Extracted from Maestro to ensure modular stability and memory safety.
    """
    
    def __init__(self, engine_router, sentinel, conversation, memory):
        self.engine_router = engine_router
        self.sentinel = sentinel
        self.conversation = conversation
        self.memory = memory
        self.analysis_depth = "quick" # Default

    def set_depth(self, depth: str):
        self.analysis_depth = depth

    def detect_depth_mode(self, user_input: str) -> str:
        """
        Detects analysis depth mode from user input (v4.1)
        Returns: "deep" if deep mode keywords detected, else "quick"
        """
        input_lower = user_input.lower()
        for keyword in DEEP_MODE_KEYWORDS:
            if keyword in input_lower:
                return "deep"
        return "quick"

    # === Guardrails & Utilities ===
    
    def is_time_sensitive(self, text: str) -> bool:
        t = (text or "").lower()
        keywords = [
            "오늘", "지금", "현재", "방금", "실시간", "latest",
            "코스피", "코스닥", "s&p", "sp500", "나스닥", "dow",
            "환율", "금리", "채권금리", "yield", "usdkrw", "달러",
            "가격", "시세", "몇이야", "얼마", "몇이냐"
        ]
        if any(k in t for k in keywords):
            return True
        if re.search(r"20\d{2}[\./년\s]+\d{1,2}[\./월\s]+\d{1,2}", t):
            return True
        return False

    def has_snapshot(self, ctx: str) -> bool:
        c = (ctx or "")
        return ("[시장스냅샷]" in c) or ("market_snap" in c) or ("captured_at" in c) or ("snapshot_id" in c) or ("[MARKET DATA]" in c)

    def strip_bad_meta(self, text: str) -> str:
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
        out = re.sub(r"\n{3,}", "\n\n", out).strip()
        return out

    def rewrite_natural(self, draft: str, user_input: str, ctx: str) -> str:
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
        rewritten = self._generate_best_effort(prompt, temperature=0.2)
        return (rewritten or draft).strip()

    def apply_guardrails(self, response: str, user_input: str, full_context: str) -> str:
        resp = (response or "").strip()
        resp = self.strip_bad_meta(resp)

        if self.is_time_sensitive(user_input) and not self.has_snapshot(full_context):
            return (
                "지금 질문은 '현재 시세/지표'가 필요한 유형이라, 제 답변이 정확하려면 **시장 스냅샷(지표/환율/지수)**이 필요합니다.\n\n"
                "가능한 다음 행동 중 하나를 해주세요.\n"
                "1) Polymath Pro에서 **시장 스냅샷 갱신**(KR/US) 실행\n"
                "2) 또는 현재 수치(예: 코스피/환율/금리)를 한 줄로 붙여주면 그 값 기준으로 바로 해석/전략화하겠습니다."
            )

        awkward = any(p in resp for p in ["정말이지요", "그건 맞습니다", "알겠습니다. 수정하여 기억", "제가 가지고 있는 정보는"])
        if awkward or ("2023" in resp and "코스피" in user_input):
            resp = self.rewrite_natural(resp, user_input, full_context)

        return resp

    # === Context Building (V10.2 Optimized) ===

    def build_chat_context(self, user_input: str, base_context: str, session_id: str) -> str:
        is_deep = self.analysis_depth == "deep"
        parts = []
        if base_context:
            parts.append(base_context)

        # 1. Vault Retrieval via Distiller
        if vault:
            try:
                recent = vault.get_recent_turns(session_id=session_id, limit=12)
                relevant = vault.search_turns(user_input, session_id=session_id, limit=6)
                memory_txt = distiller.distill_history(recent, relevant)
                if memory_txt:
                    parts.append(memory_txt)
            except Exception as e:
                print(f"[Dialogue] Vault retrieval failed: {e}")

        # 2. Market Snapshot via Distiller
        try:
            from .market_scope import get_markets_from_env
            from .market_snapshot import create_market_snapshot, build_market_snapshot_text
            markets = get_markets_from_env(default=("KR", "US"))
            snap = create_market_snapshot(markets=markets)
            snap_txt = build_market_snapshot_text(snap)
            
            snap_txt = distiller.condense_market_snapshot(snap_txt, is_deep_requested=is_deep)
            if snap_txt:
                parts.append("[MARKET DATA]\n" + snap_txt)
        except Exception as e:
            print(f"[Dialogue] Market Snapshot injection failed: {e}")

        full_ctx = "\n\n".join([p for p in parts if p])
        return distiller.enforce_limit(full_ctx)

    def apply_verification(self, response: str, user_input: str, context: str) -> str:
        try:
            ver = self.sentinel.verify_response(response, user_query=user_input, context=context)
            if isinstance(ver, dict) and ver.get("adjusted_response"):
                response = ver["adjusted_response"]
            elif isinstance(ver, dict) and ver.get("should_abstain"):
                response = "현재 보유한 로컬 컨텍스트/스냅샷만으로는 확정할 수 없습니다.\n\n- 가능한 해결: MARKET SNAPSHOT(갱신)을 실행하거나, 확인하려는 지표/종목(티커)을 정확히 지정해 주세요."
            
            footer = self.sentinel.format_verification_footer(ver) if isinstance(ver, dict) else ""
            if footer:
                response = response.rstrip() + footer
        except Exception as e:
            print(f"[Dialogue] Verification failed: {e}")
        return response

    def _generate_best_effort(self, prompt: str, temperature: float = 0.3) -> Optional[str]:
        # Tries oracles in priority
        for name in ["synth", "fast", "local"]:
            try:
                oracle = self.engine_router.get_oracle(name)
                if oracle and oracle.is_available():
                    return oracle.generate(prompt, temperature=temperature)
            except Exception:
                continue
        return None
