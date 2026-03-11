# -*- coding: utf-8 -*-
"""
AdvancedReasoning - 고급 추론 모듈

기능:
- Reflection (자기 검토)
- 가설 생성기
- 패턴 인식기
"""
from typing import Dict, List, Any, Optional, Tuple
import re
import time
import json
from pathlib import Path


class ReflectionModule:
    """
    자기 검토 모듈 - 응답을 분석하고 개선점을 찾음
    """
    
    def __init__(self):
        self._reflection_history: List[Dict] = []
    
    def reflect(self, response: str, context: str = "") -> Dict:
        """응답을 검토하고 개선점 찾기"""
        issues = []
        suggestions = []
        score = 10  # 기본 점수
        
        # 1. 길이 체크
        if len(response) > 3000:
            issues.append("응답이 너무 깁니다")
            suggestions.append("핵심만 간결하게")
            score -= 1
        elif len(response) < 20:
            issues.append("응답이 너무 짧습니다")
            suggestions.append("더 상세한 설명 필요")
            score -= 1
        
        # 2. 반복 체크
        sentences = response.split('.')
        if len(sentences) > 3:
            unique = set(s.strip().lower() for s in sentences if s.strip())
            if len(unique) < len(sentences) * 0.7:
                issues.append("반복되는 내용이 있습니다")
                suggestions.append("중복 제거")
                score -= 2
        
        # 3. 할루시네이션 패턴 체크
        hallucination_patterns = [
            r"확실히.*(?:맞습니다|입니다)",  # 과도한 확신
            r"(?:100%|절대적으로|분명히)",    # 절대적 표현
        ]
        for pattern in hallucination_patterns:
            if re.search(pattern, response):
                issues.append("과도한 확신 표현")
                suggestions.append("조심스러운 표현 사용")
                score -= 1
                break
        
        # 4. 맥락 일치 체크
        if context:
            context_words = set(context.lower().split())
            response_words = set(response.lower().split())
            overlap = len(context_words & response_words) / max(len(context_words), 1)
            if overlap < 0.1:
                issues.append("맥락과 관련성이 낮습니다")
                suggestions.append("질문에 더 집중")
                score -= 2
        
        result = {
            "score": max(1, score),
            "issues": issues,
            "suggestions": suggestions,
            "is_good": len(issues) == 0,
            "ts": time.time()
        }
        
        self._reflection_history.append(result)
        return result
    
    def get_average_score(self) -> float:
        """평균 품질 점수"""
        if not self._reflection_history:
            return 10.0
        scores = [r["score"] for r in self._reflection_history[-20:]]
        return sum(scores) / len(scores)


class HypothesisGenerator:
    """
    가설 생성기 - 새로운 아이디어와 가설 생성
    """
    
    def __init__(self):
        self._hypotheses: List[Dict] = []
    
    def generate(self, topic: str, context: str = "") -> List[Dict]:
        """주제에 대한 가설 생성"""
        hypotheses = []
        
        # 프레임워크 기반 가설 생성
        frameworks = [
            ("원인-결과", f"만약 {topic}이라면, 이것은 무엇 때문일까?"),
            ("대안 탐색", f"{topic}의 대안은 무엇이 있을까?"),
            ("극단 사례", f"{topic}이 극단적으로 증가/감소하면 어떻게 될까?"),
            ("반대 관점", f"{topic}에 반대하는 입장은 무엇일까?"),
            ("연결 탐색", f"{topic}과 연결될 수 있는 다른 분야는?"),
        ]
        
        for framework_name, question in frameworks:
            hypothesis = {
                "framework": framework_name,
                "question": question,
                "topic": topic,
                "ts": time.time()
            }
            hypotheses.append(hypothesis)
        
        self._hypotheses.extend(hypotheses)
        return hypotheses
    
    def get_creative_prompts(self, topic: str) -> List[str]:
        """창의적 사고를 위한 프롬프트"""
        prompts = [
            f"'{topic}'를 반대로 생각하면?",
            f"10년 후 '{topic}'는 어떻게 변해있을까?",
            f"완전히 다른 분야에서 '{topic}'를 본다면?",
            f"'{topic}'의 숨겨진 가정은?",
            f"'{topic}'와 전혀 관련 없어 보이는 것과 연결하면?",
        ]
        return prompts


class PatternRecognizer:
    """
    패턴 인식기 - 사용자 성향 및 대화 패턴 분석
    """
    
    def __init__(self):
        project_root = Path(__file__).parent.parent
        self.pattern_path = project_root / "vault" / "patterns"
        self.pattern_path.mkdir(parents=True, exist_ok=True)
        self.pattern_file = self.pattern_path / "user_patterns.json"
        
        self._patterns: Dict[str, Any] = {
            "communication_style": {},
            "topic_preferences": {},
            "time_patterns": {},
            "question_types": {}
        }
        self._load_patterns()
    
    def _load_patterns(self):
        """패턴 로드"""
        if self.pattern_file.exists():
            try:
                self._patterns = json.loads(
                    self.pattern_file.read_text(encoding="utf-8")
                )
            except:
                pass
    
    def _save_patterns(self):
        """패턴 저장"""
        try:
            self.pattern_file.write_text(
                json.dumps(self._patterns, ensure_ascii=False, indent=2),
                encoding="utf-8"
            )
        except:
            pass
    
    def analyze(self, user_input: str) -> Dict:
        """사용자 입력 패턴 분석"""
        analysis = {}
        
        # 1. 질문 유형 분류
        if "?" in user_input or user_input.endswith("까"):
            if any(kw in user_input for kw in ["왜", "어째서", "이유"]):
                qtype = "why"
            elif any(kw in user_input for kw in ["어떻게", "방법"]):
                qtype = "how"
            elif any(kw in user_input for kw in ["무엇", "뭐", "뭘"]):
                qtype = "what"
            else:
                qtype = "general"
            
            self._patterns["question_types"][qtype] = \
                self._patterns["question_types"].get(qtype, 0) + 1
            analysis["question_type"] = qtype
        
        # 2. 커뮤니케이션 스타일
        if len(user_input) > 100:
            style = "상세형"
        elif len(user_input) < 20:
            style = "간결형"
        else:
            style = "균형형"
        
        self._patterns["communication_style"][style] = \
            self._patterns["communication_style"].get(style, 0) + 1
        analysis["communication_style"] = style
        
        self._save_patterns()
        return analysis
    
    def get_user_profile(self) -> Dict:
        """사용자 프로필 요약"""
        # 가장 많은 질문 유형
        qtypes = self._patterns.get("question_types", {})
        top_qtype = max(qtypes.items(), key=lambda x: x[1])[0] if qtypes else "general"
        
        # 가장 많은 커뮤니케이션 스타일
        styles = self._patterns.get("communication_style", {})
        top_style = max(styles.items(), key=lambda x: x[1])[0] if styles else "균형형"
        
        return {
            "preferred_question_type": top_qtype,
            "communication_style": top_style,
            "patterns": self._patterns
        }


# 통합 클래스
class AdvancedReasoning:
    """고급 추론 기능 통합"""
    
    def __init__(self):
        self.reflection = ReflectionModule()
        self.hypothesis = HypothesisGenerator()
        self.pattern = PatternRecognizer()
    
    def process(self, user_input: str, ai_response: str) -> Dict:
        """모든 고급 추론 기능 실행"""
        # 패턴 분석
        pattern_result = self.pattern.analyze(user_input)
        
        # 응답 검토
        reflection_result = self.reflection.reflect(ai_response, user_input)
        
        return {
            "pattern": pattern_result,
            "reflection": reflection_result,
            "quality_score": reflection_result["score"]
        }
    
    def get_stats(self) -> Dict:
        """통계"""
        return {
            "avg_quality_score": self.reflection.get_average_score(),
            "user_profile": self.pattern.get_user_profile(),
            "total_hypotheses": len(self.hypothesis._hypotheses)
        }
