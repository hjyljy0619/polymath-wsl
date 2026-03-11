# Polymath Pro vNext Patch Bundle (IdeaCard + Gates + Local Store)

## 목표
- Notion 없이도 "매일 창발 아이디어"를 **구조화(JSON)** 해서 저장
- 아이디어 품질을 **게이트(통과/탈락 사유)** 로 기록
- Tauri 앱(PC 로컬)에서 대화하며 학습/진화하는 흐름에 자연스럽게 결합

---

## 1) 파일 추가 (신규)
아래 5개 파일을 `backend/polymath/` 폴더에 추가하세요.

- `idea_contracts.py`
- `idea_gates.py`
- `idea_store.py`
- `idea_builder.py`
- `idea_pipeline.py`

(폴더 구조가 다르면, `polymath/` 패키지 내부에 넣는 것이 핵심입니다.)

---

## 2) Maestro 수정 (필수 2곳)
### (A) ChatAgent 메모리 주입 버그 수정(가장 중요)
`ChatAgent`를 만들 때 `MemoryPalace`가 아니라 `ConversationMemory`를 주입해야,
최근 대화 맥락이 제대로 들어갑니다.

**Before**
```python
self.chat_agent = ChatAgent(oracle=chat_oracle, memory=self.memory)
```

**After**
```python
self.chat_agent = ChatAgent(oracle=chat_oracle, memory=self.conversation)
```

### (B) EMERGENT_IDEA 처리 시 IdeaPipeline 호출 추가
Maestro.__init__에서 `IdeaPipeline` 초기화:

```python
from .idea_pipeline import IdeaPipeline

# ... __init__ 안
self.idea_pipeline = IdeaPipeline(
    text_generator=self._generate_emergent_idea,   # 기존 창발 생성기 재사용
    synth_oracle=self.cloud,                       # JSON 구조화는 cloud/gemini 권장
    fixer_oracle=self.groq,                        # 2차 교정은 빠른 엔진
)
```

그리고 `process()`에서 intent == "EMERGENT_IDEA" 부분을 다음으로 변경:

```python
if intent == "EMERGENT_IDEA":
    pack = self.idea_pipeline.run(
        user_prompt=user_input,
        domain_hint="investing",
        context_summary="",     # 있으면 넣기
        lenses_used=[],         # 27학문 렌즈 목록(있으면 넣기)
    )
    # 사용자에게는 보기 좋은 raw_text를 반환
    return self._clean_response(pack["raw_text"])
```

---

## 3) FastAPI 엔드포인트 추가(선택)
Tauri 프론트에서 "오늘의 아이디어 카드"를 별도로 불러오려면 추천.

`backend/main.py` (혹은 FastAPI app 파일)에 아래 추가:

```python
from pydantic import BaseModel

class IdeaReq(BaseModel):
    prompt: str

@app.post("/idea/generate")
def idea_generate(req: IdeaReq):
    pack = maestro.idea_pipeline.run(req.prompt, domain_hint="investing")
    return pack
```

---

## 4) 저장 위치
자동 저장 경로:
- `%POLYMATH_HOME%/data/ideas/YYYY-MM-DD/idea_*.json`
- `%POLYMATH_HOME%/data/ideas/YYYY-MM-DD/idea_*.gates.json`
- `%POLYMATH_HOME%/data/ideas/YYYY-MM-DD/index.jsonl`

Tauri가 이미 `POLYMATH_HOME`을 세팅하므로, 기본적으로 PC 사용자 폴더 아래에 저장됩니다.

---

## 5) 정상 동작 체크
1) 앱에서 "창발적 아이디어 줘" 입력  
2) 응답이 나오면, 다음 폴더에 파일 생성 확인  
   - `POLYMATH_HOME/data/ideas/오늘날짜/`
3) `.gates.json`에서 FAIL/WARN 이유 확인  
4) action_plan / verification_plan / risks가 비어있으면 다음 개선 대상으로 분류됩니다.
