# -*- coding: utf-8 -*-
"""
InsightExtractor - 대화에서 통찰 자동 추출

기능:
- 대화에서 핵심 통찰 추출
- 패턴 인식 (사용자 성향, 관심사)
- 학습 포인트 저장
"""
from typing import Dict, List, Any, Optional
import re
import time
import json
from pathlib import Path


class InsightExtractor:
    """
    대화에서 통찰을 자동 추출하는 모듈
    
    추출하는 것들:
    - 사용자 관심사
    - 의사 결정 패턴
    - 가치관/철학
    - 반복되는 주제
    """
    
    def __init__(self, oracle=None, memory_palace=None):
        self.oracle = oracle
        self.memory = memory_palace
        
        # 저장 경로
        project_root = Path(__file__).parent.parent
        self.insights_path = project_root / "vault" / "insights"
        self.insights_path.mkdir(parents=True, exist_ok=True)
        self.insights_file = self.insights_path / "extracted_insights.json"
        
        # 통찰 저장소
        self._insights: List[Dict] = []
        self._topic_counts: Dict[str, int] = {}  # 주제 빈도
        
        self._load_insights()
    
    def _load_insights(self):
        """저장된 통찰 로드"""
        if self.insights_file.exists():
            try:
                data = json.loads(self.insights_file.read_text(encoding="utf-8"))
                self._insights = data.get("insights", [])
                self._topic_counts = data.get("topic_counts", {})
            except:
                pass
    
    def _save_insights(self):
        """통찰 저장"""
        try:
            data = {
                "last_updated": time.strftime("%Y-%m-%d %H:%M:%S"),
                "insights": self._insights[-100:],  # 최근 100개
                "topic_counts": self._topic_counts
            }
            self.insights_file.write_text(
                json.dumps(data, ensure_ascii=False, indent=2),
                encoding="utf-8"
            )
        except Exception as e:
            print(f"⚠️ Insights save failed: {e}")
    
    def extract(self, text: str) -> Dict[str, Any]:
        """텍스트에서 통찰 추출"""
        insights = []
        
        # 1. 가치관/철학 감지
        value_keywords = ["중요", "본질", "핵심", "원칙", "가치", "철학", "믿", "생각"]
        if any(kw in text for kw in value_keywords):
            insights.append({
                "type": "가치관",
                "content": text[:200],
                "ts": time.time()
            })
        
        # 2. 의사결정 감지
        decision_keywords = ["결정", "선택", "하기로", "해야", "할까"]
        if any(kw in text for kw in decision_keywords):
            insights.append({
                "type": "의사결정",
                "content": text[:200],
                "ts": time.time()
            })
        
        # 3. 관심사 감지
        interest_patterns = [
            r"관심(?:이\s*있|을\s*갖)",
            r"(?:좋아|싫어|선호)(?:해|함)",
            r"(?:배우고|공부하고)\s*싶",
        ]
        for pattern in interest_patterns:
            if re.search(pattern, text):
                insights.append({
                    "type": "관심사",
                    "content": text[:200],
                    "ts": time.time()
                })
                break
        
        # 4. 주제 빈도 업데이트
        topics = self._extract_topics(text)
        for topic in topics:
            self._topic_counts[topic] = self._topic_counts.get(topic, 0) + 1
        
        return {
            "insights": insights,
            "topics": topics,
            "has_insights": len(insights) > 0
        }
    
    def _extract_topics(self, text: str) -> List[str]:
        """텍스트에서 주제 추출 (간단한 키워드 기반)"""
        # 주요 주제 키워드
        topic_keywords = {
            "투자": ["주식", "투자", "펀드", "채권", "비트코인", "코인", "수익률"],
            "기술": ["AI", "인공지능", "코딩", "프로그래밍", "개발", "앱", "소프트웨어"],
            "경제": ["경제", "GDP", "인플레이션", "금리", "환율", "시장"],
            "건강": ["건강", "운동", "다이어트", "영양", "수면"],
            "학습": ["공부", "학습", "책", "강의", "교육"],
            "창업": ["창업", "사업", "스타트업", "비즈니스"],
        }
        
        found_topics = []
        text_lower = text.lower()
        
        for topic, keywords in topic_keywords.items():
            if any(kw in text_lower for kw in keywords):
                found_topics.append(topic)
        
        return found_topics
    
    def process_dialogue(self, user_input: str, ai_response: str) -> int:
        """대화에서 통찰 추출 및 저장"""
        # 사용자 입력에서 추출
        result = self.extract(user_input)
        
        if result["has_insights"]:
            for insight in result["insights"]:
                self._insights.append(insight)
            self._save_insights()
            return len(result["insights"])
        
        return 0
    
    def get_top_topics(self, n: int = 5) -> List[tuple]:
        """상위 N개 관심 주제 반환"""
        sorted_topics = sorted(
            self._topic_counts.items(),
            key=lambda x: x[1],
            reverse=True
        )
        return sorted_topics[:n]
    
    def get_recent_insights(self, n: int = 10) -> List[Dict]:
        """최근 N개 통찰 반환"""
        return self._insights[-n:]
    
    def get_stats(self) -> Dict:
        """통계"""
        return {
            "total_insights": len(self._insights),
            "top_topics": self.get_top_topics(3),
            "topic_count": len(self._topic_counts)
        }
