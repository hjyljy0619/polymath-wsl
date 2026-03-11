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
            try:
                raw = json.loads(prisms_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict) and isinstance(raw.get("lenses"), list) and len(raw.get("lenses", [])) > 0:
                    return raw
                print("[WARN] prisms.json is empty/invalid (no lenses); falling back to built-in default lenses")
            except Exception as e:
                print(f"[WARN] prisms.json parse failed ({e}); falling back to built-in default lenses")
        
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
    
    def analyze_with_lens(self, topic: str, lens_id: str, depth_mode: str = "quick") -> Dict:
        """
        특정 렌즈로 주제 분석 (v4.1 - 깊이 모드 지원)
        
        Args:
            topic: 분석 주제
            lens_id: 사용할 렌즈 ID
            depth_mode: "quick" (2-3문장) 또는 "deep" (200-300단어)
        """
        lens = None
        for l in self.prisms.get("lenses", []):
            if l["id"] == lens_id:
                lens = l
                break
        
        if not lens:
            return {"error": f"렌즈 '{lens_id}'를 찾을 수 없습니다."}
        
        # v4.1: 깊이 모드별 프롬프트
        if depth_mode == "deep":
            prompt = f"""
주제: {topic}

{lens['name']} 렌즈로 **심층 분석**해주세요.
핵심 질문: {lens['key_question']}

다음을 포함해서 **상세하게** 답변 (200-300단어):
1. 🔬 이 렌즈에서 본 핵심 원리 5개 (각 원리 2-3문장 설명)
2. 📚 핵심 개념들 (키워드 + 정의)
3. 🔍 이 렌즈가 드러내는 숨겨진 역학 (구체적 분석)
4. 💡 실용적 시사점

학술적이면서도 이해하기 쉽게 작성하세요.
"""
        else:  # quick mode
            prompt = f"""
주제: {topic}

{lens['name']} 렌즈로 분석해주세요.
핵심 질문: {lens['key_question']}

**간결하게 (각 항목 2-3문장)**:
1. 핵심 원리 3개
2. 핵심 키워드 3개
3. 숨겨진 역학 1개

핵심만 빠르게 답변하세요.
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
            
    def analyze_deep_thought(self, topic: str, context: str = None) -> str:
        """
        사고의 천리안: 5-Whys & 통섭적 융합 분석 (v2.1 - 컨텍스트 강화)

        1. 5-Whys 기법으로 현상의 본질(Root Cause) 도출
        2. 서로 다른 학문(렌즈)을 무작위로 섞어서 창발적(Emergent) 통찰 생성

        Args:
            topic: 분석 주제
            context: 배경 컨텍스트 (선택)
        """
        if not self.oracle.is_available():
            return "❌ Brain(Oracle)이 비활성 상태입니다."

        try:
            print(f"🧠 Deep Thinking Request: {topic}")
        except:
            print(f"Deep Thinking Request: {topic}")

        # 1. 5-Whys Analysis (Deep Reasoning)
        context_section = f"[컨텍스트]\n{context}\n\n" if context else ""
        prompt_5why = f"""
{context_section}주제: {topic}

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
        # 결정적 렌즈 선택 (주제 기반, 재현성 보장)
        # 렌즈가 없으면 로드
        if not self.prisms or "lenses" not in self.prisms:
             self.prisms = self._load_default_prisms()

        lenses = self.prisms.get("lenses", [])
        # 주제 기반 결정적 선택 (카테고리별 다양성 확보)
        selected_lenses = _select_lenses_for_deep_thought(topic, lenses, n=3)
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
    
    def cross_lens_analysis(
        self,
        topic: str,
        background: str = None,
        constraints: str = None,
        max_lenses: int = 5
    ) -> Dict:
        """
        Frame Selector 기반 교차 분석 (v2.1 - 컨텍스트 강화)

        1. Frame Selector로 문제에 맞는 Top 3-7 렌즈 선택
        2. 선택된 렌즈로 Specialist 분석 수행
        3. 결과 통합(Integrate) + Black Swan 감지

        Args:
            topic: 분석 주제
            background: 배경 정보 (선택)
            constraints: 제약 조건 (선택)
            max_lenses: 최대 렌즈 수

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
{f"배경 정보: {background}" if background else ""}

사용 가능한 학문 목록 (27개):
{lens_list}

선택 기준 (중요도 순):
1. 핵심 학문 (3-4개): 이 주제의 본질을 직접적으로 다루는 학문
2. 연결 학문 (2개): 핵심 학문과 시너지를 내며 숨겨진 패턴을 드러낼 학문
3. 와일드카드 (1-2개): 전혀 관련 없어 보이지만 예상치 못한 통찰을 줄 학문
   - 예: 경제 이슈에 음악/무용, 기술 이슈에 명리학/종교학 등
   - 와일드카드는 "창발적 연결"의 핵심!

반드시 {max_lenses}개를 선택하고, 와일드카드를 1-2개 포함하세요.

응답 형식 (JSON만, 설명 없이):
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
                    if selected_ids:
                        results["selected_lenses"] = selected_ids
                        try:
                            print(f"🎯 Frame Selector: {selected_ids}")
                        except:
                            print(f"Frame Selector: {selected_ids}")
            except Exception as e:
                try:
                    print(f"⚠️ Frame Selector JSON 파싱 실패: {e}")
                except:
                    print("Frame Selector JSON parsing failed")

        # 2차: 키워드 기반 Fallback
        if not results["selected_lenses"]:
            try:
                selected = _select_lenses_by_keywords(topic, all_lenses, max_lenses)
                results["selected_lenses"] = selected
                print(f"🔄 Fallback - 키워드 기반: {selected}")
            except:
                print("Fallback - keyword-based selection")

        # 3차: 해시 기반 결정적 선택
        if not results["selected_lenses"]:
            hash_val = sum(ord(c) for c in topic) % len(all_lenses)
            default_ids = [all_lenses[(hash_val + i*3) % len(all_lenses)]["id"] for i in range(max_lenses)]
            results["selected_lenses"] = default_ids
            try:
                print(f"⚙️ 기본 렌즈 (해시): {default_ids}")
            except:
                print(f"Default lenses (hash): {default_ids}")
        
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
    
    def generate_hypotheses(self, topic: str, n: int = 10) -> List[Dict]:
        """가설 생성"""
        prompt = f"""
主題: {topic}

6개 렌즈(물리/경제/심리/철학/예술/비즈니스)를 교차하여 {n}개의 혁신적 가설을 생성하세요.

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


# === Helper Functions ===

def _select_lenses_by_keywords(topic: str, lenses: List[Dict], n: int = 5) -> List[str]:
    """
    키워드 기반 렌즈 선택 (Fallback for Frame Selector)

    Args:
        topic: 분석 주제
        lenses: 사용 가능한 렌즈 목록
        n: 선택할 렌즈 수

    Returns:
        선택된 렌즈 ID 목록
    """
    topic_lower = topic.lower()

    # 키워드 - 렌즈 매핑
    keyword_map = {
        "비즈니스|사업|수익|돈|투자|시장": ["business", "economics", "accounting"],
        "기술|코드|프로그래밍|AI|소프트웨어|컴퓨터": ["computer_science", "math", "physics"],
        "사람|심리|감정|행동|문화|사회": ["psychology", "sociology", "anthropology"],
        "과학|실험|물리|화학|생물": ["physics", "chemistry", "biology"],
        "예술|음악|영화|문학|미술|디자인": ["art", "music", "film", "literature"],
        "정치|법|행정|정책|사회": ["law", "admin", "sociology"],
        "운동|건강|신체|스포츠|의학": ["pe", "biology", "psychology"],
        "철학|윤리|본질|존재|종교": ["philosophy", "religion"],
    }

    # 렌즈별 점수 계산
    scores = {lens["id"]: 0 for lens in lenses}

    for keywords, mapped_lenses in keyword_map.items():
        if any(kw in topic_lower for kw in keywords.split("|")):
            for lens_id in mapped_lenses:
                if lens_id in scores:
                    scores[lens_id] += 3

    # 상위 N개 선택 (동점 시 알파벳 순)
    sorted_lenses = sorted(scores.items(), key=lambda x: (-x[1], x[0]))
    selected = [lid for lid, score in sorted_lenses[:n] if score > 0]

    # 부족하면 기본값으로 채우기
    default = ["physics", "economics", "psychology", "business", "philosophy"]
    while len(selected) < n:
        for d in default:
            if d not in selected:
                selected.append(d)
                break
        if len(selected) >= n:
            break

    return selected[:n]


def _select_lenses_for_deep_thought(topic: str, lenses: List[Dict], n: int = 3) -> List[Dict]:
    """
    Deep Thought용 결정적 렌즈 선택 (논리/인간/창의 카테고리별)

    랜덤 선택 대신 주제와 카테고리 기반으로 결정적으로 선택하여 재현성 보장

    Args:
        topic: 분석 주제
        lenses: 사용 가능한 렌즈 목록
        n: 선택할 렌즈 수 (기본 3)

    Returns:
        선택된 렌즈 객체 목록
    """
    # 카테고리별 렌즈 분류
    logical = ["physics", "math", "computer_science", "chemistry"]
    human = ["psychology", "sociology", "philosophy", "anthropology"]
    creative = ["art", "music", "film", "literature"]
    business = ["business", "economics", "accounting"]

    topic_lower = topic.lower()
    selected = []

    # 비즈니스 주제면 비즈니스 렌즈 우선
    if any(kw in topic_lower for kw in ["비즈니스", "사업", "수익", "돈", "투자", "시장"]):
        biz = next((l for l in lenses if l["id"] in business), None)
        if biz:
            selected.append(biz)

    # 기술 주제면 컴퓨터과학 우선
    if len(selected) < n and any(kw in topic_lower for kw in ["기술", "AI", "코드", "프로그래밍", "소프트웨어"]):
        cs = next((l for l in lenses if l["id"] == "computer_science" and l not in selected), None)
        if cs:
            selected.append(cs)

    # 논리적 렌즈 1개 (아직 없으면)
    if len(selected) < n:
        logical_lens = next((l for l in lenses if l["id"] in logical and l not in selected), None)
        if logical_lens:
            selected.append(logical_lens)

    # 인간/사회적 렌즈 1개
    if len(selected) < n:
        human_lens = next((l for l in lenses if l["id"] in human and l not in selected), None)
        if human_lens:
            selected.append(human_lens)

    # 창의적 렌즈 1개 (다양성 확보)
    if len(selected) < n:
        creative_lens = next((l for l in lenses if l["id"] in creative and l not in selected), None)
        if creative_lens:
            selected.append(creative_lens)

    # 부족하면 해시 기반 결정적 선택 (재현성 보장)
    while len(selected) < n and len(lenses) > 0:
        remaining = [l for l in lenses if l not in selected]
        if not remaining:
            break

        hash_val = sum(ord(c) for c in topic)
        idx = hash_val % len(remaining)
        selected.append(remaining[idx])

    return selected[:n]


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
