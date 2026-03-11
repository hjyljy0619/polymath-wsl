# Project AGENTS.md (Polymath Pro)

이 파일은 `/home/hjyljy0619/polymath_wsl` 전용 프로젝트 규칙이다.
전역 규칙은 그대로 유지하고, 아래 항목을 **추가 우선순위**로 적용한다.

## Core Intent Anchor
- 반드시 [`CORE_INTENT.md`](CORE_INTENT.md)를 먼저 확인하고 작업한다.
- 로직/모델/프롬프트/라우팅 변경 시, 변경안이 `CORE_INTENT.md`의 목표와 가드레일을 충족하는지 명시적으로 점검한다.

## Non-Negotiable Product Goal
- 매일 유입되는 정보를 지식저장창고(다학문 메모리) + 스마트렌즈 + 과거 역사/패턴과 연결해 창발적 아이디어를 만든다.
- `v34 종목선정`과 `창발 아이디어`를 분리하지 말고 상호 연결한다.
- `v34`에서 종목선정이 비어도, **그날 정보 기반의 근거 있는 구체 종목/워치리스트**는 반드시 제시한다.
- 단, 억지 연결은 금지한다. 근거가 약하면 “보류/관찰”로 명확히 분류한다.

## Change Review Rule
- 아래 질문에 하나라도 `No`면 설계를 재검토한다.
  1. 오늘 정보와 과거 패턴 연결 근거가 있는가?
  2. 스마트렌즈 매칭 결과가 추론에 실제 반영되는가?
  3. v34와 창발 아이디어가 연결되는가?
  4. v34 실패 시에도 근거 기반 대체 종목/워치리스트가 나오는가?
  5. 억지 매핑 없이 불확실성을 명시하는가?
  6. 결과가 누적 학습/진화에 재사용 가능한 형태로 남는가?

## News Master Spec Anchor
- 뉴스요약/뉴스브리핑/core-watch-fail_closed/binding/regression/release-gate 관련 수정은 반드시 [`docs/codex/NEWS_PIPELINE_MASTER_SPEC.md`](docs/codex/NEWS_PIPELINE_MASTER_SPEC.md)를 최우선 기준으로 따른다.
- 뉴스 관련 변경 시에는 위 스펙의 계약(바인딩/모드/회귀/게이트)을 먼저 확인하고, 문장 스타일 조정보다 계약 정합성 보장을 우선한다.
- 뉴스 작업 지시 방식(고정 기준 + 짧은 작업 지시)은 [`docs/codex/NEWS_WORKING_PROTOCOL.md`](docs/codex/NEWS_WORKING_PROTOCOL.md)를 따른다.
- 뉴스 관련 수정은 사용자 요청이 짧든 길든 예외 없이 위 마스터 스펙을 먼저 참조한 뒤 수행한다.
- 뉴스 관련 요청에서 스펙과 충돌하는 임시/즉흥 지시는 기본적으로 허용하지 않으며, 필요한 경우 스펙 문서 업데이트를 먼저 제안한다.
