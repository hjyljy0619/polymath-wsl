---
description: Evolution Engine 운영 가이드 - AI 위원회 기반 진화
---

# Evolution Engine 운영 가이드

## 1. 진화 실행 방법 (3가지)

### 방법 1: 기본 랜덤 변이

```python
from evolution_engine import EvolutionEngine
engine = EvolutionEngine()
candidates = engine.generate_candidates(5)
```

- 가장 단순하고 빠름
- AI 없이 tunable_params 내에서 랜덤 변이

### 방법 2: LLM 단일 제안

```python
candidates = engine.generate_candidates_llm(5)
```

- LLM이 JSON Patch 형태로 제안
- 부족하면 랜덤으로 채움

### 방법 3: AI 위원회 (권장)

```python
candidates = engine.generate_candidates_committee(5)
```

- 6+1 전문가 브레인스토밍
- 레드팀 반박 + 의장 합성
- 가장 고품질 후보 생성

---

## 2. 위원회 트리거 조건

위원회는 비용이 높으므로 **아래 조건일 때만** 소집:

// turbo

```bash
# 자동 소집 조건 확인
python -c "from evolution_engine import EvolutionEngine; e = EvolutionEngine(); print(e.should_use_committee())"
```

자동 소집 조건:

- Gate 연속 3회 이상 실패
- 성과 드리프트 (Sharpe 30%+ 하락)
- 비용 급증 (슬리피지 2x 이상)
- 레짐 급변 (1주 내 2회 이상 전환)

---

## 3. 예산 설정

| 항목 | 권장값 | 설명 |
|------|--------|------|
| `n_candidates` | 5~8 | 후보 수 |
| `change_budget` | 2 | 제안당 최대 변경 파라미터 수 |
| `top_k_to_gate` | 3 | Gate에 투입할 상위 후보 수 |
| 월간 진화 횟수 | 2회 | 과도한 진화 방지 |

---

## 4. Gate 통과 확인

// turbo

```bash
# Gate 결과 확인
python -c "import json; print(json.load(open('gate_results.json', encoding='utf-8'))[-1])"
```

Gate 순서:

1. Gate 0: 스키마 검증
2. Gate 1: 비용 조정 Sharpe
3. Gate 2: OOS 성과
4. Gate 3: 스트레스 테스트
5. Gate 4: Frozen Eval

---

## 5. 레드팀 강화 규칙

"좋아 보이는 후보"일수록 더 강하게 반박:

```python
from ai_red_team import AIRedTeam
red_team = AIRedTeam()
review = red_team.review_candidate(candidate, backtest_result)

if review.recommendation == 'REJECT':
    print("❌ 재설계 필요")
elif review.recommendation == 'CONDITIONAL_PASS':
    print("⚠️ 모니터링 강화 필요")
```

---

## 6. Shadow → Live 확대

// turbo

```bash
# 현재 스테이지 확인
python -c "from shadow_holdout import ShadowHoldout; s = ShadowHoldout(); print(s.get_current_stage('champion_v1'))"
```

스테이지 순서:

1. canary (5%) - 7일
2. shadow_verify (0%) - 14일
3. mini_live (10%) - 14일
4. scale_1 (25%) - 21일
5. scale_2 (50%) - 30일
6. full (100%) - 수동 승인 필요

---

## 7. 긴급 중단

// turbo

```bash
# 진화 즉시 중단
echo '{"expires": "2099-01-01T00:00:00", "reason": "emergency"}' > evolution_halt.json
```

// turbo

```bash
# 중단 해제
del evolution_halt.json
```

---

## 8. 일일 체크리스트

// turbo

```bash
# 1. 운영 상태 확인
python -c "from ai_ops_monitor import AIOpsMonitor; print(AIOpsMonitor().check_all().summary)"
```

// turbo

```bash
# 2. 데이터 품질 확인
python -c "from ai_data_quality import AIDataQualityMonitor; print(AIDataQualityMonitor().get_trading_restrictions())"
```

// turbo

```bash
# 3. 사이징 권고 확인
python -c "from ai_sizing_advisor import AISizingAdvisor; r = AISizingAdvisor().recommend_sizing(); print(f'Cash: {r.cash_reserve*100:.0f}%')"
```
