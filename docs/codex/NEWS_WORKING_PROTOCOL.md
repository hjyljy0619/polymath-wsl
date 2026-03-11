# News Working Protocol

이 문서는 뉴스요약 관련 작업 지시를 안정적으로 운영하기 위한 실무 규칙입니다.
핵심은 다음 두 가지입니다.

1. 기준 문서는 고정한다.
2. 매 작업 지시는 짧고 범위 중심으로 준다.

## 1) 적용 범위
아래 작업에는 반드시 `docs/codex/NEWS_PIPELINE_MASTER_SPEC.md`를 최우선 기준으로 적용합니다.

- 뉴스요약/뉴스브리핑 로직
- core/watch_only/degraded/fail_closed 모드
- binding/contract invariants
- regression fixtures/tests
- renderer 계약
- release/rollback gate

아래 작업은 이 문서를 전면 적용하지 않습니다.

- UI 색상/레이아웃/폰트 수정
- DB 경로, 배치 스크립트, 인프라 유틸
- 뉴스 파이프라인과 무관한 일반 기능 추가

## 2) 기본 운영 원칙
- 뉴스 작업 시: 마스터 스펙을 먼저 읽고 준수합니다.
- 스펙은 고정 자산으로 운용하며, 명시 요청 없이는 변경하지 않습니다.
- 이번 작업 범위는 짧게 지정합니다.
- 최소 수정 원칙을 유지합니다.
- 문장 미화보다 계약 정합성을 우선합니다.

## 2-1) 강제 적용 규칙
- 뉴스 관련 수정이 들어오면, 요청 문구 형태와 무관하게 반드시 `docs/codex/NEWS_PIPELINE_MASTER_SPEC.md`를 먼저 참조합니다.
- 사용자가 긴 지시문을 다시 붙여도, 기준은 저장된 마스터 스펙 문서로 고정합니다.
- 마스터 스펙과 충돌하는 단기 지시는 바로 구현하지 않고, 먼저 스펙 업데이트 여부를 확인합니다.
- 즉, 뉴스 작업은 항상 "마스터 스펙 기준 + 이번 작업 범위 최소 수정" 원칙으로 수행합니다.

## 3) 권장 지시 템플릿
아래 템플릿을 복사해 빈칸만 채워 사용합니다.

```text
이번 작업은 docs/codex/NEWS_PIPELINE_MASTER_SPEC.md를 최우선 기준으로 따른다.
그 스펙은 변경하지 말고, 아래 수정만 수행해라.

[이번에 할 일]
- ...
- ...

[수정 범위]
- ...
- ...

[검증]
- venv_wsl/bin/pytest -q ...

[출력]
- 추가/수정 파일 목록
- 변경 이유
- unified diff 요약
- 남은 리스크
```

## 4) 빠른 체크리스트
뉴스 작업 시작 전:

- [ ] selected/structured/rendered 이벤트 일치 검증이 있는가?
- [ ] semantic_core_cards=0일 때 core 섹션이 차단되는가?
- [ ] slot/contract 실패 시 fail_closed 또는 watch_only 강등이 되는가?
- [ ] fixture regression 기준으로 합격/실패를 판단하는가?
- [ ] live 뉴스는 shadow 평가로만 사용하고 있는가?

## 5) 문서 관계
- 헌법(기준): `docs/codex/NEWS_PIPELINE_MASTER_SPEC.md`
- 운영 가이드(현재 문서): `docs/codex/NEWS_WORKING_PROTOCOL.md`

즉, 마스터 스펙은 \"무엇을 지켜야 하는가\"를 정의하고,
운영 가이드는 \"어떻게 지시하고 실행할 것인가\"를 정의합니다.
