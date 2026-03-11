# -*- coding: utf-8 -*-
"""
Polymath Lesson Engine
======================
Extracts lessons from past resolved outcomes and formats them for prompt injection.
Ensures the system avoids past mistakes and doubles down on successful patterns.
"""
from typing import List, Dict
from polymath.vault_db import vault

class LessonEngine:
    def __init__(self):
        self.db = vault

    def extract_lessons(self, limit: int = 5) -> str:
        """
        Retrieves the most recent WIN/LOSS outcomes and formats them into a lesson string.
        """
        outcomes = self.db.get_recent_outcomes(limit=limit)
        
        if not outcomes:
            return ""

        wins = [o for o in outcomes if o.get('result') == 'WIN']
        losses = [o for o in outcomes if o.get('result') == 'LOSS']

        lesson_parts = ["### [과거 학습 기반 교훈 (Lessons Learned)]"]
        
        if wins:
            lesson_parts.append("\n✅ 성공했던 패턴 (Double Down):")
            for w in wins[:3]:
                reason = w.get('reason', 'N/A')
                lesson_parts.append(f"- {reason}")
                
        if losses:
            lesson_parts.append("\n❌ 실패했던 패턴 (Avoidance):")
            for l in losses[:3]:
                reason = l.get('reason', 'N/A')
                lesson_parts.append(f"- {reason}")

        if len(lesson_parts) == 1:
            return ""

        return "\n".join(lesson_parts)

    def get_prompt_injection(self) -> str:
        """Convenience method for pipeline integration."""
        lessons = self.extract_lessons()
        if not lessons:
            return ""
        
        return f"\n\n[SYSTEM] 과거 성과 데이터를 바탕으로 한 지침:\n{lessons}\n이 교훈들을 바탕으로 현재 아이디어의 리스크 관리 및 무효화 조건을 강화하세요."

# Singleton
lesson_engine = LessonEngine()
