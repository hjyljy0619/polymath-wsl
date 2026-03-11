"""
Polymath - 초학문적 천재 AI
Conversation Memory: 멀티턴 기억 강화 v2.1

변경사항 v2.1:
- 사용자 프로필 추출 강화 (이름, 선호도)
- 기억 관련 질문 감지 기능 추가
- 맥락 턴 수 기본값 5로 유지
"""

import json
import re
import os
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Optional, Tuple
from collections import deque


class ConversationMemory:
    """
    대화 기억 - 멀티턴 대화 맥락 유지
    
    역할:
    - 단기 기억 (현재 세션)
    - 중기 기억 (최근 N개 대화)
    - 장기 기억 (중요 정보 요약)
    - 맥락 기반 응답 지원
    """
    
    def __init__(
        self, 
        max_short_term: int = 10,
        max_medium_term: int = 50,
        storage_path: Path = None
    ):
        self.max_short_term = max_short_term
        self.max_medium_term = max_medium_term
        
        if storage_path is None:
            home = os.getenv("POLYMATH_HOME")
            project_root = Path(home).resolve() if home else Path(__file__).parent.parent
            storage_path = project_root / "vault" / "conversations"
        
        self.storage_path = storage_path
        self.storage_path.mkdir(parents=True, exist_ok=True)
        
        # 단기 기억 (현재 세션)
        self.short_term: deque = deque(maxlen=max_short_term)
        
        # 중기 기억 (디스크에서 로드)
        self.medium_term: List[Dict] = []
        
        # 장기 기억 (요약된 중요 정보)
        self.long_term_path = self.storage_path / "long_term_summary.json"
        self.long_term = self._load_long_term()
        
        # 활성 기억 저장소 (서버 재시작 시 복구용)
        self.active_memory_path = self.storage_path / "active_memory.json"
        
        # 현재 세션 ID (기존 로직 유지)
        self.session_id = f"session_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        
        # 활성 기억 복구 (기억 상실 방지)
        self._recover_active_memory()
        
        # 중기 기억 로드
        self._load_recent_conversations()

    def _recover_active_memory(self):
        """활성(단기) 기억 복구"""
        if self.active_memory_path.exists():
            try:
                data = json.loads(self.active_memory_path.read_text(encoding="utf-8"))
                messages = data.get("messages", [])
                for msg in messages:
                    self.short_term.append(msg)
                print(f"[MEMORY] Recovered {len(messages)} memories from active storage.")
            except Exception as e:
                print(f"[WARN] Memory recovery failed: {e}")
    
    def _load_long_term(self) -> Dict:
        """장기 기억 로드"""
        if self.long_term_path.exists():
            return json.loads(self.long_term_path.read_text(encoding="utf-8"))
        return {
            "key_facts": [],
            "user_preferences": {},
            "important_decisions": [],
            "recurring_topics": []
        }
    
    def _save_long_term(self):
        """장기 기억 저장"""
        self.long_term_path.write_text(
            json.dumps(self.long_term, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )
    
    def _load_recent_conversations(self):
        """최근 대화 로드"""
        session_files = sorted(
            self.storage_path.glob("session_*.json"),
            reverse=True
        )[:5]  # 최근 5개 세션
        
        for sf in session_files:
            try:
                session_data = json.loads(sf.read_text(encoding="utf-8"))
                self.medium_term.extend(session_data.get("messages", []))
            except:
                continue
        
        # 최대 개수 유지
        self.medium_term = self.medium_term[:self.max_medium_term]
    
    def add_turn(self, user_input: str, ai_response: str, metadata: Dict = None):
        """대화 턴 추가"""
        turn = {
            "timestamp": datetime.now().isoformat(),
            "user": user_input,
            "ai": ai_response,
            "metadata": metadata or {}
        }
        
        # 단기 기억에 추가
        self.short_term.append(turn)
        
        # 활성 기억 즉시 저장 (영구 보존)
        self._save_active_memory()
        
        # 중요한 정보 추출 (간단한 휴리스틱)
        self._extract_important_info(turn)
        
    def _save_active_memory(self):
        """활성 기억 디스크 저장"""
        try:
            data = {
                "last_updated": datetime.now().isoformat(),
                "messages": list(self.short_term)
            }
            self.active_memory_path.write_text(
                json.dumps(data, ensure_ascii=False, indent=2),
                encoding="utf-8"
            )
        except Exception as e:
            print(f"[WARN] Failed to save active memory: {e}")
    
    def _extract_important_info(self, turn: Dict):
        """중요 정보 추출 및 장기 기억에 저장 (v2.1 강화)"""
        user_input = turn["user"]

        # === v2.1: 사용자 프로필 추출 ===
        self._extract_user_profile(user_input)

        # 결정/약속 감지
        decision_keywords = ["결정", "하기로", "할게", "해야겠", "계획"]
        for keyword in decision_keywords:
            if keyword in user_input:
                self.long_term["important_decisions"].append({
                    "content": user_input,
                    "timestamp": turn["timestamp"]
                })
                self.long_term["important_decisions"] = self.long_term["important_decisions"][-10:]
                self._save_long_term()
                break

        # 가치관/철학 감지 (천리안 3단계: 영혼 학습)
        value_keywords = ["철학", "원칙", "중요", "가치", "목표", "꿈", "비전", "본질", "천리안", "통찰"]
        if any(kw in user_input for kw in value_keywords):
            self._update_soul(user_input)

    def _extract_user_profile(self, user_input: str):
        """
        사용자 프로필 정보 추출 (v2.1)

        패턴:
        - "내 이름은 OOO야/이야"
        - "나는 OOO 좋아해/싫어해"
        - "나 OOO살이야"
        """
        # user_preferences 초기화 확인
        if "user_preferences" not in self.long_term:
            self.long_term["user_preferences"] = {}

        # 1. 이름 추출
        name_patterns = [
            r"내\s*이름은?\s*([가-힣a-zA-Z]+)",
            r"나는?\s*([가-힣a-zA-Z]+)\s*(?:이야|야|라고\s*해|입니다)",
            r"([가-힣a-zA-Z]+)\s*(?:이라고\s*불러|라고\s*불러)",
        ]
        for pattern in name_patterns:
            match = re.search(pattern, user_input)
            if match:
                name = match.group(1).strip()
                # 조사 제거
                name = re.sub(r'(이야|야|이라고|라고)$', '', name)
                if len(name) >= 2 and len(name) <= 10:
                    self.long_term["user_preferences"]["name"] = name
                    self._save_long_term()
                    print(f"[MEMORY] 사용자 이름 저장: {name}")
                    break

        # 2. 선호도 추출
        # 불용어 필터 - 의미 없는 단어들이 선호도로 저장되는 것 방지
        STOPWORDS = {"무엇", "무었", "뭐", "어떤", "누구", "언제", "어디", "어떻게", "왜", 
                     "정말", "진짜", "너무", "그냥", "함께", "나", "너", "우리", 
                     "좋아해", "좋아", "것", "거", "게", "걸", "뭘", "내가", "제가"}
        
        like_patterns = [
            r"(?:나는?|난|저는?)\s*([가-힣a-zA-Z0-9\s]+)\s*(?:좋아해|좋아|좋아요|사랑해)",
            r"([가-힣a-zA-Z0-9\s]+)\s*(?:최고야|최고|좋더라)",
        ]
        for pattern in like_patterns:
            match = re.search(pattern, user_input)
            if match:
                item = match.group(1).strip()
                # 조사 제거
                item = re.sub(r'[을를이가은는도]+$', '', item)
                # STOPWORDS 필터링 및 길이 체크
                if item in STOPWORDS or len(item) < 2:
                    continue
                if len(item) <= 20:
                    if "likes" not in self.long_term["user_preferences"]:
                        self.long_term["user_preferences"]["likes"] = []
                    if item not in self.long_term["user_preferences"]["likes"]:
                        self.long_term["user_preferences"]["likes"].append(item)
                        self.long_term["user_preferences"]["likes"] = self.long_term["user_preferences"]["likes"][-10:]
                        self._save_long_term()
                        print(f"[MEMORY] 선호 항목 저장: {item}")
                    break

        # 3. 비선호도 추출
        dislike_patterns = [
            r"(?:나는?|난|저는?)\s*([가-힣a-zA-Z0-9\s]+)\s*(?:싫어해|싫어|별로야|별로)",
        ]
        for pattern in dislike_patterns:
            match = re.search(pattern, user_input)
            if match:
                item = match.group(1).strip()
                if len(item) >= 2 and len(item) <= 20:
                    if "dislikes" not in self.long_term["user_preferences"]:
                        self.long_term["user_preferences"]["dislikes"] = []
                    if item not in self.long_term["user_preferences"]["dislikes"]:
                        self.long_term["user_preferences"]["dislikes"].append(item)
                        self.long_term["user_preferences"]["dislikes"] = self.long_term["user_preferences"]["dislikes"][-10:]
                        self._save_long_term()
                        print(f"[MEMORY] 비선호 항목 저장: {item}")
                    break

    def is_memory_question(self, user_input: str) -> Tuple[bool, str]:
        """
        기억 관련 질문인지 감지 (v2.1)

        Returns:
            (is_memory_question: bool, question_type: str)
            question_type: "name" | "likes" | "dislikes" | "general" | ""
        """
        input_lower = user_input.lower()

        # 이름 질문
        name_patterns = [
            r"내\s*이름이?\s*(?:뭐|뭔|무엇)",
            r"(?:제|내)\s*이름\s*(?:알아|기억해|알고\s*있어)",
            r"나\s*(?:누구|누구야|누구라고)",
            r"내가\s*누구",
        ]
        for pattern in name_patterns:
            if re.search(pattern, user_input):
                return (True, "name")

        # 선호도 질문
        like_patterns = [
            r"(?:내가|제가|나)\s*뭐\s*좋아",
            r"(?:뭘|뭐를|무엇을)\s*좋아한다고",
            r"좋아하는\s*(?:것|거)\s*(?:뭐|뭔|모두|다)",
            r"좋아하는거\s*(?:모두|다)\s*(?:말해|알려)",
            r"또\s*(?:있|뭐|뭔|다른)",  # "또 있는데"
            r"더\s*(?:있|뭐|없)",  # "더 있어"
            r"다른\s*(?:거|것|건)",  # "다른거는"
        ]
        for pattern in like_patterns:
            if re.search(pattern, user_input):
                return (True, "likes")

        # 비선호도 질문
        dislike_patterns = [
            r"(?:내가|제가|나)\s*뭐\s*싫어",
            r"(?:뭘|뭐를|무엇을)\s*싫어한다고",
        ]
        for pattern in dislike_patterns:
            if re.search(pattern, user_input):
                return (True, "dislikes")

        # 피드백/지적 감지
        correction_patterns = [
            r"왜\s*.+만\s*(?:답|말)",
            r"다\s*알면서",
            r"두.+다\s*알",
        ]
        for pattern in correction_patterns:
            if re.search(pattern, user_input):
                return (True, "correction")

        # 일반적인 기억 질문
        general_patterns = [
            r"기억해\s*\?",
            r"기억하고\s*있어",
            r"알고\s*있어\s*\?",
            r"(?:아까|전에|이전에)\s*(?:뭐|무슨)\s*(?:말|얘기)",
        ]
        for pattern in general_patterns:
            if re.search(pattern, user_input):
                return (True, "general")

        return (False, "")

    def get_user_profile(self) -> Dict:
        """
        저장된 사용자 프로필 반환 (v2.1)

        Returns:
            {
                "name": str or None,
                "likes": List[str],
                "dislikes": List[str]
            }
        """
        prefs = self.long_term.get("user_preferences", {})
        return {
            "name": prefs.get("name"),
            "likes": prefs.get("likes", []),
            "dislikes": prefs.get("dislikes", [])
        }

    def get_profile_context(self) -> str:
        """
        사용자 프로필을 컨텍스트 문자열로 반환 (v2.1)

        Returns:
            프로필 정보 문자열 (비어있으면 빈 문자열)
        """
        profile = self.get_user_profile()
        parts = []

        if profile["name"]:
            parts.append(f"사용자 이름: {profile['name']}")

        if profile["likes"]:
            parts.append(f"좋아하는 것: {', '.join(profile['likes'][:5])}")

        if profile["dislikes"]:
            parts.append(f"싫어하는 것: {', '.join(profile['dislikes'][:5])}")

        if parts:
            return "[사용자 프로필]\n" + "\n".join(parts)

        return ""

    def _update_soul(self, content: str):
        """Soul.md에 사용자 가치 기록 (영혼 학습)"""
        try:
            soul_path = self.storage_path.parent.parent / "dna" / "soul.md"
            if soul_path.exists():
                current_soul = soul_path.read_text(encoding="utf-8")
                # 중복 대략 체크 (완벽하진 않음)
                if content.strip() not in current_soul:
                    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
                    append_text = f"\n- **[{timestamp}]** {content}"
                    
                    TARGET_HEADER = "## Learned Values"
                    if TARGET_HEADER not in current_soul:
                        current_soul += f"\n\n{TARGET_HEADER}\n"
                    
                    # Header 밑에 추가하거나 파일 끝에 추가
                    current_soul += append_text
                    soul_path.write_text(current_soul, encoding="utf-8")
                    print(f"[SOUL] Soul updated with user value: {content[:30]}...")
        except Exception as e:
            print(f"[WARN] Failed to update soul: {e}")
    
    def get_context(self, n_recent: int = 5) -> str:
        """대화 맥락 생성"""
        context_parts = []
        
        # 단기 기억에서 최근 대화
        recent_turns = list(self.short_term)[-n_recent:]
        if recent_turns:
            context_parts.append("## 최근 대화(요약)")
            for turn in recent_turns:
                # 모델이 "영문 Role + 메타 말투"를 따라하는 경향이 있어 한국어로 고정
                context_parts.append(f"- 사용자: {str(turn.get('user',''))[:200]}")
                # AI 응답은 그대로 주입 시 나쁜 말투/메타가 증폭될 수 있어 짧게만
                ai_snip = str(turn.get("ai", ""))[:120]
                if ai_snip:
                    context_parts.append(f"  - AI: {ai_snip}")
        
        # 장기 기억에서 중요 정보
        if self.long_term["key_facts"]:
            context_parts.append("\n## 기억해야 할 사실")
            for fact in self.long_term["key_facts"][-5:]:
                context_parts.append(f"- {fact}")
        
        if self.long_term["important_decisions"]:
            context_parts.append("\n## 최근 결정/계획")
            for decision in self.long_term["important_decisions"][-3:]:
                context_parts.append(f"- {decision['content'][:100]}")
        
        return "\n".join(context_parts)
    
    def get_short_term_messages(self) -> List[Dict]:
        """단기 기억 메시지 (LLM 형식)"""
        messages = []
        # 과거 대화/메타/경고성 문구는 모델이 그대로 따라하기 쉬워 필터링
        meta_bad_patterns = [
            r"과거 대화를 다시 살펴",
            r"이전에 말씀",
            r"기억하겠습니다",
            r"\[WARNING\]",
            r"ollama serve",
            r"모든 엔진이 실패",
        ]
        for turn in self.short_term:
            u = str(turn.get("user", ""))
            a = str(turn.get("ai", ""))
            if u:
                messages.append({"role": "user", "content": u})
            if a:
                if any(re.search(p, a, flags=re.IGNORECASE) for p in meta_bad_patterns):
                    continue
                messages.append({"role": "assistant", "content": a})
        return messages
    
    def add_key_fact(self, fact: str):
        """중요 사실 추가"""
        if fact not in self.long_term["key_facts"]:
            self.long_term["key_facts"].append(fact)
            self.long_term["key_facts"] = self.long_term["key_facts"][-20:]
            self._save_long_term()
    
    def save_session(self):
        """현재 세션 저장"""
        session_data = {
            "session_id": self.session_id,
            "started_at": self.session_id.replace("session_", ""),
            "ended_at": datetime.now().isoformat(),
            "messages": list(self.short_term)
        }
        
        session_file = self.storage_path / f"{self.session_id}.json"
        session_file.write_text(
            json.dumps(session_data, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )
    
    def clear_short_term(self):
        """단기 기억 초기화"""
        # 저장 먼저
        if self.short_term:
            self.save_session()
        
        self.short_term.clear()
        self.session_id = f"session_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    
    def search_history(self, query: str, limit: int = 10) -> List[Dict]:
        """대화 기록 검색"""
        results = []
        query_lower = query.lower()
        
        # 단기 기억 검색
        for turn in self.short_term:
            if query_lower in turn["user"].lower() or query_lower in turn["ai"].lower():
                results.append(turn)
        
        # 중기 기억 검색
        for turn in self.medium_term:
            if query_lower in turn.get("user", "").lower() or query_lower in turn.get("ai", "").lower():
                results.append(turn)
        
        return results[:limit]
    
    def get_stats(self) -> Dict:
        """통계"""
        return {
            "short_term_turns": len(self.short_term),
            "medium_term_turns": len(self.medium_term),
            "key_facts_count": len(self.long_term["key_facts"]),
            "decisions_count": len(self.long_term["important_decisions"]),
            "current_session": self.session_id
        }


# 테스트
if __name__ == "__main__":
    print("=" * 50)
    print("[MEMORY] Conversation Memory Test")
    print("=" * 50)
    
    memory = ConversationMemory()
    
    # 대화 추가
    memory.add_turn(
        "AI 시장 분석해줘",
        "AI 시장은 현재 급성장 중입니다..."
    )
    memory.add_turn(
        "비즈니스 기회는?",
        "주요 기회는 다음과 같습니다..."
    )
    
    # 맥락 확인
    print("\n[CONTEXT] Current context:")
    print(memory.get_context())

    # 통계
    stats = memory.get_stats()
    print(f"\n[STATS] Statistics:")
    print(f"  - 단기 기억: {stats['short_term_turns']}개 턴")
    print(f"  - 세션 ID: {stats['current_session']}")
