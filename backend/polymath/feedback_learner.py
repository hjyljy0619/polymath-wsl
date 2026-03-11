# -*- coding: utf-8 -*-
"""
FeedbackLearner - 사용자 피드백 학습 모듈

기능:
- 긍정/부정 피드백 감지
- 응답 품질 개선 패턴 학습
- 선호도 업데이트
"""
from typing import Dict, List, Any, Optional
import re
import time
import json
from pathlib import Path


class FeedbackLearner:
    """
    사용자 피드백을 학습하여 응답 품질을 개선하는 모듈
    
    학습하는 것들:
    - 긍정적 피드백 (좋은 응답 패턴)
    - 부정적 피드백 (피해야 할 패턴)
    - 사용자 선호 스타일
    """
    
    def __init__(self):
        # 저장 경로
        project_root = Path(__file__).parent.parent
        self.feedback_path = project_root / "vault" / "feedback"
        self.feedback_path.mkdir(parents=True, exist_ok=True)
        self.feedback_file = self.feedback_path / "feedback_history.json"
        
        # 피드백 저장소
        self._positive_feedbacks: List[Dict] = []
        self._negative_feedbacks: List[Dict] = []
        self._style_preferences: Dict[str, int] = {
            "간결함": 0,
            "상세함": 0,
            "기술적": 0,
            "친근함": 0,
        }
        
        # 팩트 저장소 (메모리) 경로
        self.memory_facts_path = project_root / "vault" / "memory" / "extracted_facts.json"
        
        self._load_feedback()
    
    def _load_feedback(self):
        """저장된 피드백 로드"""
        if self.feedback_file.exists():
            try:
                data = json.loads(self.feedback_file.read_text(encoding="utf-8"))
                self._positive_feedbacks = data.get("positive", [])
                self._negative_feedbacks = data.get("negative", [])
                self._style_preferences = data.get("style_preferences", self._style_preferences)
            except:
                pass
    
    def _save_feedback(self):
        """피드백 저장"""
        try:
            data = {
                "last_updated": time.strftime("%Y-%m-%d %H:%M:%S"),
                "positive": self._positive_feedbacks[-50:],
                "negative": self._negative_feedbacks[-50:],
                "style_preferences": self._style_preferences
            }
            self.feedback_file.write_text(
                json.dumps(data, ensure_ascii=False, indent=2),
                encoding="utf-8"
            )
        except Exception as e:
            print(f"⚠️ Feedback save failed: {e}")
    
    def detect_feedback(self, user_input: str) -> Optional[Dict]:
        """사용자 입력에서 피드백 감지"""
        input_lower = user_input.lower()
        
        # 긍정적 피드백 패턴
        positive_patterns = [
            r"(?:좋아|좋네|좋았어|훌륭|잘했|최고|대박|완벽)",
            r"(?:고마워|감사|ㄱㅅ|ㅋㅋ)",
            r"(?:맞아|정확|옳아|그래|응)",
        ]
        
        # 부정적 피드백 패턴
        negative_patterns = [
            r"(?:싫어|별로|이상해|어색|부자연)",
            r"(?:틀렸|잘못|아닌데|아니야)",
            r"(?:뭔소리|무슨말|이해.*안)",
            r"(?:다시.*해|고쳐|수정)",
        ]
        
        # 피드백 감지
        for pattern in positive_patterns:
            if re.search(pattern, input_lower):
                return {"type": "positive", "content": user_input}
        
        for pattern in negative_patterns:
            if re.search(pattern, input_lower):
                return {"type": "negative", "content": user_input}
        
        return None
    
    def record(self, feedback: str, context: Dict = None) -> bool:
        """피드백 기록"""
        detected = self.detect_feedback(feedback)
        
        if detected:
            feedback_record = {
                "content": feedback,
                "type": detected["type"],
                "ts": time.time(),
                "context": context or {}
            }
            
            if detected["type"] == "positive":
                self._positive_feedbacks.append(feedback_record)
                print(f"👍 긍정 피드백 기록: {feedback[:30]}...")
            else:
                self._negative_feedbacks.append(feedback_record)
                print(f"👎 부정 피드백 기록: {feedback[:30]}...")
            
            self._save_feedback()
            return True
        
        return False
    
    def update_style_preference(self, style: str, delta: int = 1):
        """스타일 선호도 업데이트"""
        if style in self._style_preferences:
            self._style_preferences[style] += delta
            self._save_feedback()
    
    def get_preferred_style(self) -> str:
        """가장 선호하는 스타일 반환"""
        if not self._style_preferences:
            return "친근함"
        return max(self._style_preferences.items(), key=lambda x: x[1])[0]
    
    def get_improvement_suggestions(self) -> List[str]:
        """개선 제안 생성 (최근 부정 피드백 기반)"""
        suggestions = []
        
        recent_negative = self._negative_feedbacks[-5:]
        for fb in recent_negative:
            content = fb.get("content", "").lower()
            
            if "길어" in content or "장황" in content:
                suggestions.append("응답을 더 간결하게")
            if "짧아" in content or "부족" in content:
                suggestions.append("더 상세한 설명 추가")
            if "어려워" in content or "복잡" in content:
                suggestions.append("쉬운 용어로 설명")
            if "이상" in content or "부자연" in content:
                suggestions.append("자연스러운 표현 사용")
        
        return list(set(suggestions))
    
    def learn_from_feedback(self, user_input: str, ai_response: str, feedback_type: str):
        """피드백으로부터 학습"""
        feedback_record = {
            "user_input": user_input,
            "ai_response": ai_response,
            "type": feedback_type,
            "ts": time.time()
        }
        
        if feedback_type == "positive":
            self._positive_feedbacks.append(feedback_record)
            print(f"👍 긍정 피드백 학습: {user_input[:30]}...")
        else:
            self._negative_feedbacks.append(feedback_record)
            print(f"👎 부정 피드백 학습: {user_input[:30]}...")
        
        self._save_feedback()
    
    def get_stats(self) -> Dict:
        """통계"""
        return {
            "positive_count": len(self._positive_feedbacks),
            "negative_count": len(self._negative_feedbacks),
            "preferred_style": self.get_preferred_style(),
            "recent_suggestions": self.get_improvement_suggestions()
        }


    def learn_fact_correction(self, user_input: str) -> Optional[str]:
        """
        사용자 입력에서 팩트 수정 요청을 감지하고 메모리에 반영
        예: "코스피 지수는 4900이야" -> extracted_facts.json 업데이트
        """
        # 감지 패턴: "A는 B다", "A가 아니라 B", "지금 A는 B"
        correction_patterns = [
            r"(코스피|지수|주가|금리|환율).*?(\d{3,5}).*?(이야|야|맞어|맞아|임)",
            r"(코스피|지수|주가|금리|환율).*?지금.*?(\d{3,5})",
            r"(\d{3,5}).*?넘었어",
        ]
        
        detected_value = None
        detected_key = "코스피"  # 기본값 (현재 문맥상 코스피가 주 이슈)
        
        for pattern in correction_patterns:
            match = re.search(pattern, user_input)
            if match:
                # 숫자 추출
                groups = match.groups()
                for g in groups:
                    if g and g.isdigit():
                        detected_value = g
                        break
                
                # 키워드 추출 (있으면)
                if "금리" in user_input: detected_key = "금리"
                elif "환율" in user_input: detected_key = "환율"
                elif "나스닥" in user_input: detected_key = "나스닥"
                
                if detected_value:
                    break
        
        if detected_value:
            self._update_fact_memory("주요지표", detected_key, f"{detected_value} (사용자 정정)")
            print(f"[Self-Correction] 팩트 수정 학습: {detected_key} -> {detected_value}")
            return f"네, 알겠습니다. {detected_key} 정보를 '{detected_value}'(으)로 수정하여 기억하겠습니다."
            
        return None

    def _update_fact_memory(self, category: str, key: str, value: Any):
        """extracted_facts.json 파일 직접 업데이트"""
        try:
            if self.memory_facts_path.exists():
                data = json.loads(self.memory_facts_path.read_text(encoding="utf-8"))
            else:
                data = {}
            
            if category not in data:
                data[category] = {}
            
            data[category][key] = value
            
            self.memory_facts_path.write_text(
                json.dumps(data, ensure_ascii=False, indent=2),
                encoding="utf-8"
            )
        except Exception as e:
            print(f"⚠️ Fact update failed: {e}")
