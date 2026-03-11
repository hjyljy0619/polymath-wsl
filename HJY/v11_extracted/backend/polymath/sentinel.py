# -*- coding: utf-8 -*-
"""
Polymath - 초학문적 천재 AI
Sentinel: 검증 에이전트 (파수꾼) v2.0

변경사항:
- oracle_getter 패턴 적용 (역할 기반 엔진 선택)
"""

import json
import re
from pathlib import Path
from typing import List, Dict, Optional, Callable, Any

try:
    from .local_oracle import LocalOracle
except ImportError:
    from local_oracle import LocalOracle

# 웹 검색 도구 임포트 시도
try:
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from arsenal.telescope import Telescope
    TELESCOPE_AVAILABLE = True
except ImportError:
    TELESCOPE_AVAILABLE = False


class Sentinel:
    """
    파수꾼 - 진실을 지키는 검증 에이전트
    
    역할:
    - 주장/가설의 근거 확인
    - 반론/반례 탐색
    - 출처 교차 검증
    - 유지/수정/폐기 판정
    - 할루시네이션 감지
    
    v2.0 변경:
    - oracle_getter: 역할에 맞는 엔진 동적 선택
    """
    
    def __init__(
        self, 
        oracle: LocalOracle = None, 
        oracle_getter: Callable[[str], Any] = None,
        humility_rules: Dict = None
    ):
        """
        Args:
            oracle: (Deprecated) 기존 호환용 오라클
            oracle_getter: 역할 기반 오라클 getter
            humility_rules: 겸손 규칙
        """
        self._oracle_getter = oracle_getter
        self._legacy_oracle = oracle or LocalOracle()
        self.humility_rules = humility_rules or self._load_humility_rules()
        self.telescope = Telescope() if TELESCOPE_AVAILABLE else None
    
    def _get_oracle(self, role: str = "verifier") -> Any:
        """역할에 맞는 오라클 반환"""
        if self._oracle_getter:
            return self._oracle_getter(role)
        return self._legacy_oracle
    
    @property
    def oracle(self) -> Any:
        """기존 코드 호환용 property"""
        return self._get_oracle("verifier")
    
    def _load_humility_rules(self) -> Dict:
        """겸손 규칙 로드"""
        project_root = Path(__file__).parent.parent
        rules_path = project_root / "dna" / "humility_rules.json"
        
        if rules_path.exists():
            return json.loads(rules_path.read_text(encoding="utf-8"))
        
        # 기본값
        return {
            "abstain_rules": [
                {"condition": "출처가 2개 미만", "action": "'추정' 표기"},
                {"condition": "검색 결과 없음", "action": "모름 응답"}
            ],
            "never_do": ["출처 지어내기", "수치 날조"]
        }
    
    def verify_claim(self, claim: str) -> Dict:
        """
        주장 검증
        
        Args:
            claim: 검증할 주장
            
        Returns:
            {
                "claim": 원본 주장,
                "verdict": "유지" | "수정" | "폐기",
                "confidence": 0.0-1.0,
                "supporting_evidence": [...],
                "counter_evidence": [...],
                "reasoning": 판단 근거
            }
        """
        result = {
            "claim": claim,
            "verdict": "검증 중",
            "confidence": 0.0,
            "supporting_evidence": [],
            "counter_evidence": [],
            "reasoning": ""
        }
        
        # 1. 웹 검색으로 근거/반론 수집
        if self.telescope and self.telescope.is_available():
            evidence = self.telescope.search_for_evidence(claim, n_sources=3)
            result["supporting_evidence"] = evidence.get("supporting", [])
            result["counter_evidence"] = evidence.get("opposing", [])
        
        # 2. LLM으로 판정
        if self.oracle.is_available():
            evidence_text = self._format_evidence(result["supporting_evidence"], result["counter_evidence"])
            
            prompt = f"""
주장: {claim}

수집된 증거:
{evidence_text}

위 증거를 바탕으로 이 주장을 평가하세요:

1. **판정**: ✅ 유지 / 🔄 수정 / ❌ 폐기
2. **신뢰도**: 0.0 ~ 1.0 (소수점 한 자리)
3. **판단 근거**: 2-3문장
4. **수정 제안**: (수정 판정 시) 더 정확한 버전

판정 기준:
- 유지: 근거 > 반론, 검증 가능, 신뢰도 0.7 이상
- 수정: 부분적 반례 존재, 조건부 유효, 신뢰도 0.4-0.7
- 폐기: 반례가 근거 압도, 검증 불가, 신뢰도 0.4 미만

JSON 형식으로 답변:
{{"verdict": "유지|수정|폐기", "confidence": 0.X, "reasoning": "...", "revision": "..."}}
"""
            
            response = self.oracle.generate(prompt, temperature=0.2)
            
            # JSON 파싱 시도
            try:
                # JSON 부분 추출
                json_start = response.find("{")
                json_end = response.rfind("}") + 1
                if json_start != -1 and json_end > json_start:
                    parsed = json.loads(response[json_start:json_end])
                    result["verdict"] = parsed.get("verdict", "수정")
                    result["confidence"] = parsed.get("confidence", 0.5)
                    result["reasoning"] = parsed.get("reasoning", response)
                    result["revision"] = parsed.get("revision", "")
                else:
                    result["reasoning"] = response
            except json.JSONDecodeError:
                result["reasoning"] = response
        else:
            result["reasoning"] = "[Ollama 연결 필요]"
        
        return result
    
    def _format_evidence(self, supporting: List, opposing: List) -> str:
        """증거 포맷팅"""
        text = "**지지 증거:**\n"
        for i, s in enumerate(supporting[:3], 1):
            text += f"{i}. {s.get('title', 'N/A')}: {s.get('snippet', '')[:100]}...\n"
        
        text += "\n**반론 증거:**\n"
        for i, o in enumerate(opposing[:3], 1):
            text += f"{i}. {o.get('title', 'N/A')}: {o.get('snippet', '')[:100]}...\n"
        
        if not supporting and not opposing:
            text = "(웹 검색 결과 없음)"
        
        return text
    
    def find_counterarguments(self, claim: str, n_counters: int = 5) -> List[str]:
        """반론 탐색"""
        prompt = f"""
주장: {claim}

이 주장에 대한 강력한 반론 {n_counters}개를 생성하세요.

각 반론은:
1. 구체적 증거나 논리에 기반
2. 주장의 약점을 정확히 공격
3. 검증 가능한 형태

번호를 붙여 나열하세요.
"""
        
        if self.oracle.is_available():
            response = self.oracle.generate(prompt, temperature=0.4)
            return [response]
        else:
            return ["[Ollama 연결 필요]"]
    
    def check_for_hallucination(self, text: str) -> Dict:
        """
        텍스트에서 할루시네이션 감지
        
        Returns:
            {
                "has_potential_hallucination": bool,
                "suspicious_claims": [...],
                "recommendations": [...]
            }
        """
        prompt = f"""
다음 텍스트에서 잠재적 할루시네이션(근거 없는 주장)을 찾아주세요:

텍스트:
{text[:2000]}

다음을 확인:
1. 구체적 수치나 통계 (출처 없는 경우)
2. "연구에 따르면", "전문가들은" 같은 모호한 인용
3. 존재하지 않을 수 있는 논문/책/기관 언급
4. 지나치게 확신적인 미래 예측
5. 검증하기 어려운 절대적 주장

JSON 형식으로 답변:
{{
  "has_potential_hallucination": true/false,
  "suspicious_claims": ["의심스러운 주장 1", "..."],
  "recommendations": ["권장 사항 1", "..."]
}}
"""
        
        result = {
            "has_potential_hallucination": False,
            "suspicious_claims": [],
            "recommendations": []
        }
        
        if self.oracle.is_available():
            response = self.oracle.generate(prompt, temperature=0.2)
            
            try:
                json_start = response.find("{")
                json_end = response.rfind("}") + 1
                if json_start != -1 and json_end > json_start:
                    parsed = json.loads(response[json_start:json_end])
                    result.update(parsed)
            except json.JSONDecodeError:
                result["recommendations"] = [response]
        
        return result
    
    def cross_verify(self, claim: str, n_sources: int = 3) -> Dict:
        """
        교차 검증: 여러 출처에서 동일 주장 확인
        
        Returns:
            {
                "claim": 원본 주장,
                "sources": [...],
                "agreement_level": "높음" | "중간" | "낮음" | "상충",
                "summary": 요약
            }
        """
        result = {
            "claim": claim,
            "sources": [],
            "agreement_level": "확인 불가",
            "summary": ""
        }
        
        if self.telescope and self.telescope.is_available():
            sources = self.telescope.search(claim, max_results=n_sources)
            result["sources"] = sources
            
            if len(sources) >= 2:
                # LLM으로 일치 수준 평가
                if self.oracle.is_available():
                    sources_text = "\n".join([
                        f"- {s.get('title', '')}: {s.get('snippet', '')}"
                        for s in sources
                    ])
                    
                    prompt = f"""
주장: {claim}

발견된 출처:
{sources_text}

이 출처들이 주장을 얼마나 지지하는지 평가:
- 높음: 대부분 일치
- 중간: 부분 일치
- 낮음: 약한 지지
- 상충: 출처 간 모순

한 줄로 답변: "일치 수준: [높음/중간/낮음/상충]. [이유]"
"""
                    response = self.oracle.generate(prompt, temperature=0.2)
                    result["summary"] = response
                    
                    if "높음" in response:
                        result["agreement_level"] = "높음"
                    elif "중간" in response:
                        result["agreement_level"] = "중간"
                    elif "낮음" in response:
                        result["agreement_level"] = "낮음"
                    elif "상충" in response:
                        result["agreement_level"] = "상충"
        
        return result
    
    def apply_abstain_policy(self, confidence: float, n_sources: int) -> str:
        """
        겸손 정책 적용: 답변을 거부해야 하는지 확인
        
        Returns:
            "" (빈 문자열 = 답변 가능) 또는 거부 메시지
        """
        for rule in self.humility_rules.get("abstain_rules", []):
            condition = rule.get("condition", "")
            action = rule.get("action", "")
            
            if "출처가 2개 미만" in condition and n_sources < 2:
                return f"⚠️ {action}: 신뢰할 수 있는 출처가 부족합니다."
            
            if "검색 결과 없음" in condition and n_sources == 0:
                return "❓ 이 주제에 대한 정보를 찾을 수 없습니다. 다른 방식으로 질문해주세요."
        
        if confidence < 0.3:
            return "⚠️ 이 주장의 신뢰도가 낮습니다. 추가 검증이 필요합니다."
        
        return ""  # 답변 가능

    def verify_response(self, response: str, user_query: str = None, context: str = None) -> Dict:
        """
        응답 전체 검증 및 신뢰도 점수 반환 (v2.1)

        Maestro가 호출하는 verify_response/format_verification_footer가 누락되어
        검증 단계가 사실상 비활성화되는 문제를 복구한다.

        Args:
            response: AI가 생성한 응답
            user_query: 사용자 질문 (선택)
            context: 컨텍스트 정보 (선택)

        Returns:
            {
                "confidence": 0.0-1.0,
                "verified": bool,
                "warnings": [...],
                "suggestions": [...],
                "should_abstain": bool
            }
        """
        result = {
            "confidence": 0.8,
            "verified": True,
            "warnings": [],
            "suggestions": [],
            "should_abstain": False,
        }

        # 너무 짧은 응답은 검증 스킵
        if not response or len(response) < 50:
            return result

        confidence_penalty = 0.0

        # 1) 모호한 인용 패턴 감지
        vague_citation_patterns = [
            r"연구에 따르면",
            r"전문가들은",
            r"통계에 의하면",
            r"보고서에 따르면",
            r"일부 연구",
            r"많은 전문가",
        ]
        vague_citations = 0
        for pattern in vague_citation_patterns:
            vague_citations += len(re.findall(pattern, response))
        if vague_citations > 0:
            confidence_penalty += 0.05 * vague_citations
            result["warnings"].append(f"모호한 인용 {vague_citations}건 감지 (출처 명시 권장)")

        # 2) 구체적 수치(출처 없는 수치) 다수 포함
        number_patterns = re.findall(
            r"\d+(?:\.\d+)?%|\d{1,3}(?:,\d{3})*(?:\.\d+)?(?:\s*(?:억|만|달러|원|명|건))",
            response,
        )
        if len(number_patterns) > 3:
            confidence_penalty += 0.1
            result["warnings"].append(f"검증 필요한 수치 {len(number_patterns)}개 포함")

        # 3) 확신적 미래 예측
        future_patterns = [
            r"반드시.*될 것",
            r"확실히.*할 것",
            r"틀림없이",
            r"100%",
            r"절대로.*않을 것",
        ]
        future_predictions = sum(1 for p in future_patterns if re.search(p, response))
        if future_predictions > 0:
            confidence_penalty += 0.1 * future_predictions
            result["warnings"].append("확신적 미래 예측 포함 (주의 필요)")

        if len(response) > 2000:
            confidence_penalty += 0.05
            result["suggestions"].append("긴 응답은 핵심만 요약하는 것을 권장")

        # 6) [New] Freshness Gate Assessment (Fail-Closed)
        from .freshness_gate import enforce_freshness_gate
        result = enforce_freshness_gate(result, response=response, user_query=user_query, context=context)

        # 7) LLM 기반 심층 검사 (300자 이상일 때만)
        if len(response) > 300 and self.oracle.is_available():
            try:
                hal_check = self.check_for_hallucination(response)
                if hal_check.get("has_potential_hallucination"):
                    suspicious = hal_check.get("suspicious_claims", [])
                    confidence_penalty += 0.15 * min(len(suspicious), 3)
                    result["warnings"].extend(suspicious[:3])
            except Exception as e:
                print(f"[Sentinel] 할루시네이션 검사 오류: {e}")

        # 최종 신뢰도 조정 (Gate에서 조정된 내용 반영)
        if result.get("adjusted_response"):
             # Optional: handle auto-adjustment or force abstain
             pass

        result["confidence"] = max(0.0, 0.9 - confidence_penalty)

        if result["confidence"] < 0.5:
            result["verified"] = False
            result["suggestions"].append("응답에 출처를 추가하거나 표현을 완화하세요")

        if result["confidence"] < 0.3:
            result["should_abstain"] = True

        return result

    def format_verification_footer(self, verification_result: Dict) -> str:
        """
        검증 결과를 응답 하단에 추가할 포맷으로 변환.
        - 경고가 없거나 신뢰도 70% 이상이면 표시하지 않음.
        """
        if not verification_result or not verification_result.get("warnings"):
            return ""

        confidence = verification_result.get("confidence", 0.8)
        warnings = verification_result.get("warnings", [])

        if confidence >= 0.7:
            return ""

        footer_parts = ["\n---"]
        if confidence >= 0.5:
            footer_parts.append(f"📊 **응답 신뢰도**: {confidence:.0%} (일부 내용 확인 필요)")
        else:
            footer_parts.append(f"⚠️ **응답 신뢰도**: {confidence:.0%} (추가 검증 권장)")

        if warnings:
            footer_parts.append("- " + "\n- ".join(warnings[:2]))

        return "\n".join(footer_parts)


# 테스트
if __name__ == "__main__":
    print("=" * 50)
    print("🛡️ Sentinel 테스트")
    print("=" * 50)
    
    sentinel = Sentinel()
    
    # 주장 검증 테스트
    test_claim = "AI 에이전트 시장은 2025년 450억 달러 규모다"
    print(f"\n🔍 검증 중: '{test_claim}'")
    
    result = sentinel.verify_claim(test_claim)
    print(f"\n판정: {result['verdict']}")
    print(f"신뢰도: {result['confidence']}")
    print(f"근거: {result['reasoning'][:200]}...")
    
    # 할루시네이션 체크
    print("\n🔬 할루시네이션 체크...")
    hal_check = sentinel.check_for_hallucination(
        "여러 연구에 따르면 AI는 2030년까지 GDP의 25%를 차지할 것이다."
    )
    print(f"잠재적 할루시네이션: {hal_check['has_potential_hallucination']}")
