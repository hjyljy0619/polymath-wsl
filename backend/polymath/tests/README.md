# Tests Directory

이 디렉토리는 **테스트/검증 전용** 스크립트를 포함합니다.
운영 런타임에서 import 되지 않아야 합니다.

## 파일 목록

| 파일 | 용도 |
|------|------|
| verify_2008.py | 2008 금융위기 백테스트 검증 |
| verify_bear.py | 베어마켓 시나리오 검증 |
| verify_meta_policy_system.py | 메타 정책 통합 테스트 |
| verify_output_v37.py | v37 출력 검증 |
| verify_scenarios.py | 시나리오 백테스트 검증 |
| verify_script.py | 일반 스크립트 검증 |

## 실행 방법

```bash
cd d:\temp\v34\tests
python verify_2008.py
```
