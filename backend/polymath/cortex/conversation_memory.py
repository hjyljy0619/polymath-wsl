"""
Polymath - 초학문적 천재 AI
Conversation Memory: 멀티턴 기억 강화
"""

import json
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Optional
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
            project_root = Path(__file__).parent.parent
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
                print(f"🧠 Recovered {len(messages)} memories from active storage.")
            except Exception as e:
                print(f"⚠️ Memory recovery failed: {e}")
    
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
            print(f"⚠️ Failed to save active memory: {e}")
    
    def _extract_important_info(self, turn: Dict):
        """중요 정보 추출 및 장기 기억에 저장"""
        user_input = turn["user"]
        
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
                    print(f"💖 Soul updated with user value: {content[:30]}...")
        except Exception as e:
            print(f"⚠️ Failed to update soul: {e}")
    
    def get_context(self, n_recent: int = 5) -> str:
        """대화 맥락 생성"""
        context_parts = []
        
        # 단기 기억에서 최근 대화
        recent_turns = list(self.short_term)[-n_recent:]
        if recent_turns:
            context_parts.append("## 최근 대화")
            for turn in recent_turns:
                context_parts.append(f"User: {turn['user'][:200]}")
                context_parts.append(f"AI: {turn['ai'][:200]}")
                context_parts.append("---")
        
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
        for turn in self.short_term:
            messages.append({"role": "user", "content": turn["user"]})
            messages.append({"role": "assistant", "content": turn["ai"]})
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
    print("🧠 Conversation Memory 테스트")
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
    print("\n📝 현재 맥락:")
    print(memory.get_context())
    
    # 통계
    stats = memory.get_stats()
    print(f"\n📊 통계:")
    print(f"  - 단기 기억: {stats['short_term_turns']}개 턴")
    print(f"  - 세션 ID: {stats['current_session']}")
