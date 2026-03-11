# -*- coding: utf-8 -*-
"""
Polymath - 초학문적 천재 AI
Alchemist: 초학문적 융합 에이전트 (v2.0 - Frame Selector)

변경사항:
- oracle_getter 패턴 적용 (역할 기반 엔진 선택)
- Frame Selector 추가 (문제별 Top 3-7 렌즈만 호출)
- DeepSeek(추론) + Gemini(종합) 역할 분리
"""

import json
import random
from pathlib import Path
from typing import List, Dict, Optional, Callable, Any

try:
    from .local_oracle import LocalOracle
except ImportError:
    from local_oracle import LocalOracle


class Alchemist:
    """
    연금술사 - 지식을 융합하여 새로운 가설을 생성
    
    역할:
    - Frame Selector로 문제에 맞는 Top 3-7 렌즈 선택
    - 선택된 렌즈로 Specialist 분석 수행
    - 결과 통합(Integrate) + 검증(Verify)
    - 비약적 연결과 은유 생성
    
    v2.0 변경:
    - oracle_getter: 역할에 맞는 엔진 동적 선택
    - Frame Selector: 27개 전체 대신 Top-N만 호출
    """
    
    def __init__(
        self, 
        oracle: LocalOracle = None, 
        oracle_getter: Callable[[str], Any] = None,
        prisms: Dict = None
    ):
        """
        Args:
            oracle: (Deprecated) 기존 호환용 오라클
            oracle_getter: 역할 기반 오라클 getter - oracle_getter("reasoner")
            prisms: 렌즈 설정
        """
        # oracle_getter 우선, 없으면 기존 oracle 사용
        self._oracle_getter = oracle_getter
        self._legacy_oracle = oracle or LocalOracle()
        self.prisms = prisms or self._load_default_prisms()
    
    def _get_oracle(self, role: str = "reasoner") -> Any:
        """역할에 맞는 오라클 반환"""
        if self._oracle_getter:
            return self._oracle_getter(role)
        return self._legacy_oracle
    
    @property
    def oracle(self) -> Any:
        """기존 코드 호환용 property"""
        return self._get_oracle("reasoner")
    
    def _load_default_prisms(self) -> Dict:
        """기본 렌즈 로드"""
        project_root = Path(__file__).parent.parent
        prisms_path = project_root / "dna" / "prisms.json"
        
        if prisms_path.exists():
            return json.loads(prisms_path.read_text(encoding="utf-8"))
        
        # 기본값
        return {
            "lenses": [
                {"id": "physics", "name": "🔬 물리학", "key_question": "시스템의 평형 상태와 작용하는 힘은?"},
                {"id": "economics", "name": "💰 경제학", "key_question": "누가 어떤 동기로 움직이며, 비용과 효용은?"},
                {"id": "psychology", "name": "🧠 심리학", "key_question": "어떤 인지적 기제와 욕망이 작동하나?"},
                {"id": "philosophy", "name": "📜 철학", "key_question": "이 현상의 본질과 윤리적 함의는?"},
                {"id": "art", "name": "🎨 예술/미술", "key_question": "어떤 미적 가치와 감정적 공명이 있나?"},
                {"id": "business", "name": "💼 비즈니스", "key_question": "어떻게 가치를 창출하고 수익화하나?"},
                {"id": "computer_science", "name": "💻 전산학/코딩", "key_question": "알고리즘적 논리와 시스템 구조는?"},
                {"id": "accounting", "name": "📊 회계학", "key_question": "숫자로 증명되는 재무적 실체는?"},
                {"id": "music", "name": "🎵 음악", "key_question": "리듬, 선율, 조화가 주는 시사점은?"},
                {"id": "pe", "name": "🏃 체육", "key_question": "신체적 역학, 훈련, 경쟁의 원리는?"},
                {"id": "admin", "name": "🏛️ 행정학", "key_question": "조직의 효율성과 공공의 이익은?"},
                {"id": "sociology", "name": "👥 사회학", "key_question": "집단 행동과 사회적 구조의 영향은?"},
                {"id": "myeongri", "name": "🔮 명리학", "key_question": "운명의 흐름과 음양오행의 조화는?"},
                {"id": "occult", "name": "👻 심령학", "key_question": "보이지 않는 정신적, 영적 차원의 작용은?"},
                {"id": "biology", "name": "🧬 생물학", "key_question": "진화적 생존 전략과 생명 현상은?"},
                {"id": "earth_science", "name": "🌍 지구과학", "key_question": "거시적 환경 변화와 자연의 순환은?"},
                {"id": "religion", "name": "🙏 종교학", "key_question": "믿음, 의례, 초월적 가치의 의미는?"},
                {"id": "anthropology", "name": "🗿 인류학", "key_question": "인간 문화의 다양성과 보편적 행동 양식은?"},
                {"id": "dance", "name": "💃 무용", "key_question": "움직임의 언어와 신체적 표현은?"},
                {"id": "theater", "name": "🎭 연극", "key_question": "역할 연기, 서사, 무대 위의 갈등은?"},
                {"id": "chemistry", "name": "🧪 화학", "key_question": "물질의 변화, 반응, 결합의 원리는?"},
                {"id": "math", "name": "📐 수학", "key_question": "패턴, 구조, 논리적 정합성은?"},
                {"id": "astronomy", "name": "🌌 천문학", "key_question": "우주적 관점과 절대적 시간/공간은?"},
                {"id": "literature", "name": "📚 문학", "key_question": "서사, 은유, 인간 조건에 대한 비평은?"},
                {"id": "linguistics", "name": "🗣️ 언어학", "key_question": "소통의 구조, 의미 전달, 기호의 작용은?"},
                {"id": "law", "name": "⚖️ 법학", "key_question": "규범, 권리, 정의의 기준은?"},
                {"id": "film", "name": "🎬 영화", "key_question": "시각적 스토리텔링과 몽타주의 효과는?"}
            ]
        }
    
    def analyze_with_lens(self, topic: str, lens_id: str) -> Dict:
        """특정 렌즈로 주제 분석"""
        lens = None
        for l in self.prisms.get("lenses", []):
            if l["id"] == lens_id:
                lens = l
                break
        
        if not lens:
            return {"error": f"렌즈 '{lens_id}'를 찾을 수 없습니다."}
        
        prompt = f"""
주제: {topic}

{lens['name']} 렌즈로 분석해주세요.
핵심 질문: {lens['key_question']}

다음을 포함해서 답변:
1. 이 렌즈에서 본 핵심 원리 5개
2. 핵심 개념들 (키워드)
3. 이 렌즈가 드러내는 숨겨진 역학

간결하게, 핵심만 답변하세요.
"""
        
        if self.oracle.is_available():
            response = self.oracle.generate(prompt, temperature=0.5)
            return {
                "lens": lens["name"],
                "analysis": response
            }
        else:
            return {
                "lens": lens["name"],
                "analysis": f"[Ollama 연결 필요] {lens['key_question']}"
            }
            
    def analyze_deep_thought(self, topic: str) -> str:
        """
        사고의 천리안: 5-Whys & 통섭적 융합 분석
        
        1. 5-Whys 기법으로 현상의 본질(Root Cause) 도출
        2. 서로 다른 학문(렌즈)을 무작위로 섞어서 창발적(Emergent) 통찰 생성
        """
        if not self.oracle.is_available():
            return "❌ Brain(Oracle)이 비활성 상태입니다."
            
        print(f"🧠 Deep Thinking Request: {topic}")
        
        # 1. 5-Whys Analysis (Deep Reasoning)
        prompt_5why = f"""
주제: {topic}

이 주제의 근본적인 원인을 파헤치기 위해 '5-Whys(다섯 번 왜라고 묻기)' 기법을 사용하여 분석해주세요.
표면적인 현상이 아닌, 가장 기저에 있는 본질적인 동기나 원리를 찾아내야 합니다.

출력 형식:
- 1️⃣ 1st Why: ...
- 2️⃣ 2nd Why: ...
- 3️⃣ 3rd Why: ...
- 4️⃣ 4th Why: ...
- 5️⃣ 5th Why: ...
- 🎯 Root Cause(본질): ...
"""
        root_cause_analysis = self.oracle.generate(prompt_5why, temperature=0.6)

        # 2. Transdisciplinary Fusion (통섭적 융합)
        # 랜덤 렌즈 3개 선택 (예: 생물학, 물리학, 경제학)
        import random
        # 렌즈가 없으면 로드
        if not self.prisms or "lenses" not in self.prisms:
             self.prisms = self._load_default_prisms()
             
        lenses = self.prisms.get("lenses", [])
        # 중복 없이 3개 선택
        selected_lenses = random.sample(lenses, min(3, len(lenses)))
        lens_names = ", ".join([l['name'] for l in selected_lenses])
        
        prompt_fusion = f"""
주제: {topic}
분석된 본질: {root_cause_analysis}

이제 이 주제를 다음 3가지 학문의 관점에서 '통섭적으로 융합'하여 해석해보세요: [{lens_names}]

목표: 서로 다른 학문적 원리를 연결하여 창의적이고 충격적인 통찰을 도출할 것.
(예: 주식 시장의 붕괴를 '생물학적 대멸종'이나 '물리학적 상전이' 관점에서 설명)

작성 형식:
- 🧬 융합점 1: [학문A + 학문B] 관점에서의 해석
- 🧬 융합점 2: [학문B + 학문C] 관점에서의 해석
- 💡 초학문적 결론 (Insight)
"""
        fusion_insight = self.oracle.generate(prompt_fusion, temperature=0.8)
        
        return f"### 🧠 사고의 천리안 (Deep Thought)\n\n#### 1. 5-Whys 본질 탐구\n{root_cause_analysis}\n\n#### 2. {lens_names} 통섭적 융합\n{fusion_insight}"
    
    def cross_lens_analysis(self, topic: str, max_lenses: int = 5) -> Dict:
        """
        Frame Selector 기반 교차 분석 (v2.0)
        
        1. Frame Selector로 문제에 맞는 Top 3-7 렌즈 선택
        2. 선택된 렌즈로 Specialist 분석 수행
        3. 결과 통합(Integrate) + Black Swan 감지
        
        이 방식으로 27개 전체 학문을 "라이브러리"로 유지하면서
        문제마다 필요한 렌즈만 호출하여 폭주 방지
        """
        results = {
            "topic": topic,
            "selected_lenses": [],
            "lens_analyses": [],
            "common_mechanisms": [],
            "conflict_points": [],
            "hypotheses": [],
            "synergy_score": 0,
            "black_swan_alert": False
        }
        
        # === 1. Frame Selector: 문제에 맞는 Top-N 렌즈 선택 ===
        all_lenses = self.prisms.get("lenses", [])
        lens_list = ", ".join([f"{l['id']}({l['name']})" for l in all_lenses])
        
        # Fast 엔진으로 빠르게 렌즈 선택 (Groq)
        selector_oracle = self._get_oracle("fast")
        if not selector_oracle or not selector_oracle.is_available():
            selector_oracle = self._get_oracle("local")
        
        if selector_oracle and selector_oracle.is_available():
            selector_prompt = f"""
[Frame Selector] 다음 주제를 분석하기에 가장 적합한 학문 {max_lenses}개를 선택하세요.

주제: {topic}

사용 가능한 학문 목록:
{lens_list}

선택 기준:
1. 이 주제의 본질을 가장 잘 드러내는 학문
2. 서로 다른 관점에서 시너지를 낼 수 있는 조합
3. 예상치 못한 통찰을 줄 수 있는 "와일드카드" 학문 1개

응답 형식 (JSON):
{{"selected": ["physics", "economics", "psychology", ...]}}
"""
            try:
                response = selector_oracle.generate(selector_prompt, temperature=0.3)
                # JSON 파싱
                import re
                json_match = re.search(r'\{.*\}', response, re.DOTALL)
                if json_match:
                    parsed = json.loads(json_match.group())
                    selected_ids = parsed.get("selected", [])[:max_lenses]
                    results["selected_lenses"] = selected_ids
                    print(f"🎯 Frame Selector: {selected_ids}")
            except Exception as e:
                print(f"Frame Selector error: {e}")
        
        # 선택된 렌즈가 없으면 기본값 사용
        if not results["selected_lenses"]:
            results["selected_lenses"] = ["physics", "economics", "psychology", "biology", "philosophy"]
        
        # === 2. Specialist 분석: 선택된 렌즈로만 분석 ===
        reasoner = self._get_oracle("reasoner")  # DeepSeek
        if not reasoner or not reasoner.is_available():
            reasoner = self._get_oracle("local")
        
        for lens_id in results["selected_lenses"]:
            lens = next((l for l in all_lenses if l["id"] == lens_id), None)
            if lens and reasoner and reasoner.is_available():
                # 각 렌즈별 짧은 분석 (증거/메커니즘/반례)
                specialist_prompt = f"""
주제: {topic}
렌즈: {lens['name']}
핵심 질문: {lens['key_question']}

이 렌즈로 분석하고 다음을 제공하세요 (각 2-3문장):
1. 🔍 핵심 메커니즘
2. 📊 증거/근거
3. ⚠️ 반례/한계점
"""
                analysis = reasoner.generate(specialist_prompt, temperature=0.5)
                results["lens_analyses"].append({
                    "lens": lens["name"],
                    "lens_id": lens_id,
                    "analysis": analysis
                })
        
        # === 3. 통합(Integrate) + 검증(Verify) ===
        synthesizer = self._get_oracle("synthesizer")  # Gemini
        if not synthesizer or not synthesizer.is_available():
            synthesizer = self._get_oracle("local")
        
        if synthesizer and synthesizer.is_available():
            analyses_text = "\n\n".join([
                f"### {a['lens']}\n{a['analysis']}" 
                for a in results["lens_analyses"]
            ])
            
            integrate_prompt = f"""
[초학문적 통합 분석]

주제: {topic}

{len(results["lens_analyses"])}개 학문의 분석 결과:
{analyses_text}

위 분석을 종합하여:

1. **공통 메커니즘**: 여러 학문에서 동시에 발견되는 패턴
2. **충돌 지점**: 학문 간 상반되는 해석
3. **창발적 통찰**: 교차점에서만 보이는 새로운 시각
4. **Black Swan 감지**: 3개 이상 학문이 같은 방향 경고 시 알림
5. **액션 제안**: 이 분석을 바탕으로 취해야 할 행동

핵심만 간결하게 답변하세요.
"""
            cross_analysis = synthesizer.generate(integrate_prompt, temperature=0.6)
            results["cross_analysis"] = cross_analysis
            
            # Black Swan 키워드 감지
            if "BLACK SWAN" in cross_analysis.upper() or "블랙스완" in cross_analysis or "경고" in cross_analysis:
                warning_keywords = ["경고", "위험", "주의", "하락", "위기", "alert", "risk", "warning"]
                warning_count = sum(1 for kw in warning_keywords if kw in cross_analysis.lower())
                results["synergy_score"] = min(warning_count, 5)
                if warning_count >= 3:
                    results["black_swan_alert"] = True
        
        return results
    
    def generate_hypotheses(self, topic: str, n_hypotheses: int = 10) -> List[Dict]:
        """가설 생성"""
        prompt = f"""
주제: {topic}

6개 렌즈(물리/경제/심리/철학/예술/비즈니스)를 교차하여 {n_hypotheses}개의 혁신적 가설을 생성하세요.

각 가설 형식:
1. [렌즈 조합] 가설 제목
   - 핵심 주장: 한 문장
   - 관측 신호: 이 가설이 맞다면 보여야 할 증거
   - 반례 조건: 이 가설이 틀릴 조건
   - 💼 비즈니스 기회: 가치 창출 방법
   - 🔍 탐색 키워드: 추가 조사 키워드 3개

창의적이고 비약적인 연결을 허용하되, 검증 가능한 형태로 제시하세요.
"""
        
        if self.oracle.is_available():
            response = self.oracle.generate(prompt, temperature=0.8)
            return [{"raw_response": response}]
        else:
            return [{"error": "Ollama 연결 필요"}]
    
    def find_business_opportunities(self, topic: str) -> str:
        """비즈니스 기회 발굴"""
        prompt = f"""
주제: {topic}

💼 비즈니스 렌즈로 심층 분석:

1. **시장 기회** 3개
   - 기회 설명
   - TAM/SAM/SOM 추정 힌트
   - 경쟁 상황

2. **진입 전략** 3개
   - 전략 설명
   - 필요 자원
   - 리스크

3. **레버리지 포인트** 3개
   - 작은 노력으로 큰 효과를 낼 수 있는 지점
   - 스케일링 가능성

4. **숨겨진 가치**
   - 다른 사람들이 놓치고 있는 기회

실용적이고 실행 가능한 관점에서 답변하세요.
"""
        
        if self.oracle.is_available():
            return self.oracle.generate(prompt, temperature=0.6)
        else:
            return "[Ollama 연결 필요] 비즈니스 기회 분석을 위해 LLM이 필요합니다."
    
    def create_metaphor(self, concept_a: str, concept_b: str) -> str:
        """두 개념 사이의 창의적 은유 생성"""
        prompt = f"""
'{concept_a}'와 '{concept_b}' 사이의 깊은 연결고리를 찾아 창의적 은유를 만드세요.

1. **표면적 유사성**: 눈에 보이는 공통점
2. **구조적 유사성**: 숨겨진 메커니즘의 공통점
3. **생성적 은유**: 새로운 통찰을 만드는 비유
4. **실용적 적용**: 이 은유로 얻을 수 있는 아이디어

시적이면서도 통찰력 있게 답변하세요.
"""
        
        if self.oracle.is_available():
            return self.oracle.generate(prompt, temperature=0.9)
        else:
            return f"[은유] '{concept_a}'는 '{concept_b}'와 같다... (Ollama 연결 필요)"


# 테스트
if __name__ == "__main__":
    print("=" * 50)
    print("🎨 Alchemist 테스트")
    print("=" * 50)
    
    alchemist = Alchemist()
    
    # 단일 렌즈 분석
    print("\n🔬 물리학 렌즈로 'AI 에이전트' 분석:")
    result = alchemist.analyze_with_lens("AI 에이전트 시장", "physics")
    print(result)
    
    # 비즈니스 기회
    print("\n💼 비즈니스 기회 분석:")
    opportunities = alchemist.find_business_opportunities("AI 에이전트 시장")
    print(opportunities[:500] + "..." if len(opportunities) > 500 else opportunities)
