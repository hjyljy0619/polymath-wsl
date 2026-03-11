# Polymath News Pipeline Master Spec

이 문서는 Polymath 뉴스요약 파이프라인의 최상위 기준 문서입니다.
목적은 "문장을 더 그럴듯하게"가 아니라 "잘못된 구조의 브리핑이 정상 출력으로 나가지 못하게" 하는 안정화입니다.
뉴스 관련 수정은 반드시 이 문서를 최우선 기준으로 적용하며, 개별 작업 지시는 이 문서와 충돌할 수 없습니다.

## 0. 핵심 목표 (고정)
1. 뉴스 품질이 실시간 뉴스 분포에 따라 흔들리지 않게 한다.
2. 이벤트 선택 오류 / 바인딩 붕괴 / 가짜 fallback / 추상 템플릿 남용을 차단한다.
3. 고정 회귀 테스트 + 계약 테스트 + 모드 전환 + 배포/롤백 게이트를 갖춘다.
4. 실시간 뉴스 땜질이 아니라 고정 기준판으로 회귀를 관리한다.

## 1. 문제 진단 (요약)
- 문제는 문장력이 아니라 파이프라인 결합 불안정이다.
- selected / structured / rendered 불일치가 발생하면 설명 품질은 필연적으로 붕괴한다.
- slot_reference_coverage=0, contract_chain_valid_ratio=0, contract_typed_sentence_ratio=0 상태에서 정상처럼 보이는 출력이 나가면 안 된다.
- fallback 자유서술은 "좋아 보이는 실패"를 만든다.

## 2. 최종 파이프라인
수집 → 이벤트 선택 → `selected_event_ids` 확정 → event_id별 structured slots → 카드 생성 → 바인딩 검증 → slot/contract 검증 → 통과 카드만 렌더링 → 실패 시 watch_only/degraded/fail_closed

핵심:
- `selected_event_ids`는 단일 진실 소스(single source of truth)
- 같은 `event_id`의 제목/사실/인과/체크포인트만 같은 카드에 허용
- 구조 실패는 숨기지 말고 낮은 모드로 강등

## 3. Non-negotiable Principles
A. downstream은 `selected_event_ids`만 기준으로 사용
B. 카드 내부 슬롯은 event_id 1개만 사용
C. `semantic_core_cards == 0`이면 핵심 뉴스 섹션 금지
D. slot/contract 실패 시 자유서술 fallback 금지
E. watch-only는 쉬운 말 + 구체 사실
F. renderer는 검증 통과 카드만 출력
G. 수정 판단은 live가 아니라 fixture regression 우선

## 4. Output Modes
허용 모드: `core`, `watch_only`, `degraded`, `fail_closed`

### core
- semantic_core_cards >= 1
- validated_core_count >= 1
- binding invariant 통과
- slot_reference_coverage >= 0.8
- contract_chain_valid_ratio >= 0.8
- contract_typed_sentence_ratio >= 0.8

### watch_only
- semantic_core_cards == 0
- binding invariant 통과
- validated_watch_count >= 1
- fail_closed 조건은 아님

### degraded
- 일부 구조는 유효하나 정상 브리핑 수준 미달
- 제한 출력만 허용

### fail_closed
- 바인딩 실패 / 엔티티 불일치 / slot/contract hard fail
- 정상 narrative briefing 금지

## 5. Hard Failure
다음 중 하나라도 true면 정상(core) 금지:
- selected_event_ids != structured_event_ids
- final_rendered_event_ids contains anything outside selected_event_ids
- top_summary_anchor_event_id != first final_rendered_event_id
- action_source_event_ids not subset of final_rendered_event_ids
- binding_mismatch_count > 0
- entity_alignment_fail_count > 0
- binding_fail_reasons non-empty
- slot_reference_coverage < 0.8
- contract_chain_valid_ratio < 0.8
- contract_typed_sentence_ratio < 0.8

다음이면 hard fail_closed:
- slot_reference_coverage == 0
- contract_chain_valid_ratio == 0
- contract_typed_sentence_ratio == 0
- binding_mismatch_count > 0
- entity_alignment_fail_count > 0
- binding_fail_reasons non-empty

fail_closed 규칙:
- 긴 설명 금지
- 핵심 뉴스 섹션 금지
- 검증 통과 헤드라인 1~2개
- 액션 최소화

## 6. Binding / Contract Invariants
1) selected_event_ids == structured_event_ids == final_rendered_event_ids (set+order 모두 검증)
2) top_summary_anchor_event_id == final_rendered_event_ids[0]
3) action_source_event_ids subset final_rendered_event_ids
4) 카드 내부: headline/fact/why/path/check/take event_id 일치
5) headline entity와 fact/path/check/take entity 실질 일치
6) selected_event_ids 밖 이벤트 최종 출력 금지

위반 시:
- binding_mismatch_count 증가
- binding_fail_reasons 기록
- normal mode 차단

## 7. Slot Validators
### Fact
- 사실 슬롯은 "실제 발생 사건"만 허용
- reject: "관련 사실이 확인됐습니다", "신호가 포착", "후속 확인이 중요", "충격/대란/패닉" 등
- core fact 통과: 기관/주체 + 수치/조치 + 사건/대상 + 구체 앵커 2개 이상

### Why
- 일반론 금지, 직접 영향 축 필수
- 통과: 변수/업종/정책명 2개 이상 + 직접 연결
- reject: "단일 수치보다", "자금 흐름 변화", "거시 민감 업종 심리"

### Path
- 원인→전달경로→직접영향 인과사슬 필수
- 변수/업종/정책명 2개 이상 + 기사 고유 명사/수치 포함
- reject: "자금 흐름 차별화", "방향 신뢰도", "시장 연결 축", "후속 확인이 더 중요"

### Operator Phrase Blocker
- narrative 슬롯에 운영 문구 금지
- 금지: "확인해 주세요", "보류", "관찰 유지", "같은 방향인지 보세요"
- 운영 문구는 "오늘 체크/오늘 액션"에만 허용

### Entity Alignment
- headline과 fact/path/check/take 주요 엔티티 불일치 시 reject

### Watch-card
- 3줄 형식 고정:
  1) 무슨 일이 있었는지
  2) 왜 시장에 연결될 수 있는지
  3) 무엇을 확인해야 하는지
- 금지 추상어: 정책 수위, 시장 연결 축, 체감도 반영, 거시 민감 업종 심리, 자금 흐름 차별화, 방향 신뢰도

## 8. Renderer Rules
### output_mode == core
- validated_core_cards만 핵심 섹션 출력
- core 최대 2, watch 0~1
- 상단 3줄 앵커는 첫 validated core

### output_mode == watch_only
- 핵심 뉴스 섹션 금지
- 상단 안내문 고정:
  - "오늘은 강한 핵심 뉴스보다 관찰 이슈를 먼저 보셔야 하는 날입니다."
- watch 1~2개, 3줄 형식 출력

### output_mode == degraded
- 제한 제공 안내 + validated cards만 제한 출력
- freeform narrative 금지

### output_mode == fail_closed
- 자동 브리핑 제한 안내
- 검증 통과 헤드라인 1~2개
- 최소 액션
- 긴 설명 금지

공통 금지:
- 카드 수 quota 맞추기용 약한 카드 추가 금지
- watch를 core로 승격 금지
- 구조 실패를 문장으로 덮기 금지

## 9. Fixture Regression (50)
필수 파일:
- `backend/tests/fixtures/news_regression_cases.jsonl`

각 case 필드 필수:
- case_id
- theme
- input_articles
- expected_mode
- expected_card_count_range
- expected_required_entities
- expected_forbidden_entities
- expected_required_phrases
- expected_forbidden_phrases
- expected_priority_order
- expected_top_summary_anchor
- expected_action_entities

## 10. 필수 50 case_id
### A. Geopolitical/Oil/War (10)
1) geo_oil_001 2) geo_oil_002 3) geo_oil_003 4) geo_oil_004 5) geo_oil_005
6) geo_oil_006 7) geo_oil_007 8) geo_oil_008 9) geo_oil_009 10) geo_oil_010

### B. Central Bank/FX/Rates (10)
11) cb_fx_001 12) cb_fx_002 13) cb_fx_003 14) cb_fx_004 15) cb_fx_005
16) cb_fx_006 17) cb_fx_007 18) cb_fx_008 19) cb_fx_009 20) cb_fx_010

### C. Regulation/Enforcement (8)
21) reg_001 22) reg_002 23) reg_003 24) reg_004 25) reg_005 26) reg_006 27) reg_007 28) reg_008

### D. Semiconductor/AI/ETF/Investment (8)
29) semi_ai_001 30) semi_ai_002 31) semi_ai_003 32) semi_ai_004
33) semi_ai_005 34) semi_ai_006 35) semi_ai_007 36) semi_ai_008

### E. Earnings/Fundamentals (5)
37) earn_001 38) earn_002 39) earn_003 40) earn_004 41) earn_005

### F. Hiring/Consumer/Lifestyle/Video/Noise (5)
42) hire_001 43) hire_002 44) click_001 45) click_002 46) click_003

### G. Binding/Contract/Mode Failures (4)
47) bind_001 48) bind_002 49) bind_003 50) bind_004

## 11. Fixture 품질 밸런스
- core >= 12
- watch_only >= 15
- fail_closed >= 10
- entity/binding mismatch-focused >= 6
- low-value consumer/video/lifestyle noise >= 6
- multi-article same-event cluster >= 8

## 12. 필수 테스트 파일
- `backend/tests/test_news_regression.py`
- `backend/tests/test_news_binding.py`
- `backend/tests/test_news_modes.py`

검증 포인트:
- 모드 일치, 카드수 범위, 엔티티/문구 필수·금지, 앵커·액션
- selected/structured/rendered 동치, action subset
- semantic_core=0, slot=0, contract=0의 강제 모드

## 13. Live 운영 원칙
- live 뉴스는 튜닝 기준이 아니라 shadow evaluation 전용
- 비교 로그: binding_fail, entity_alignment_fail, core/watch mode 차이, fact pollution, watch_only misclassification
- 하루 live 한 번 보고 즉시 튜닝 금지

## 14. Release/Rollback Gates
필수 스크립트:
- `backend/release_checks.py`

배포 기준:
A) fixture regression
- overall pass >= 90%
- binding tests 100%
- fail_closed expected에서 normal output = 0
- watch_only expected에서 core output = 0

B) quality metrics
- fact_purity_rate >= 0.90
- operator_leak_rate <= 0.05
- path_specificity_rate >= 0.80
- summary_anchor_alignment >= 0.95

C) shadow live
- 2일 연속 binding_fail = 0
- 2일 연속 entity_alignment_fail = 0
- 수동 샘플 10개 중 8개 이상 합격

롤백 조건:
- binding_fail >= 1
- entity mismatch >= 1
- watch_only day에서 core 생성
- slot_reference 급락
- obvious live failure

## 15. Change Discipline
- 한 번에 한 종류 수정만
- 매 수정마다 fixture regression + binding tests + before/after metrics
- 나빠지면 즉시 되돌림
- multi-category mixed patch 금지

## 16. Logging Required Fields
- selected_event_ids
- structured_event_ids
- final_rendered_event_ids
- top_summary_anchor_event_id
- action_source_event_ids
- binding_mismatch_count
- entity_alignment_fail_count
- binding_fail_reasons
- output_mode
- validated_core_count
- validated_watch_count
- fact_purity_rate
- operator_leak_rate
- path_specificity_rate
- summary_anchor_alignment

## 17. Implementation Style
- 최소 수정 우선
- unified diff 선호
- generic prose template 추가 금지
- style polish보다 contract correctness 우선
- 품질 부족 시 카드 수 축소
- "좋아 보이는 실패" 금지

## 18. Done Criteria
- 50개 고정 fixture regression set 존재
- golden expectations 존재
- binding invariants enforced
- zero-core day에 core section 생성 안 함
- slot/contract failure에서 normal briefing 생성 안 함
- watch-only가 더 쉽고 더 구체적임
- release/rollback gate 존재
- live 배포 전 future regression 가시화

최종 원칙:
- "looks okay"는 성공이 아니다.
- fixture pass + contract integrity + safe rendering이 성공이다.
