# Polymath Patch v9 — KR+US Daily Champions

## 이 패치가 해결하는 것
- "미국주식도 원해" → Daily Loop에서 KR/US 각각 Champion 1개씩 생성
- "현재정보가 23년에 머무름" → Market Snapshot(Evidence) + Freshness Gate(근거 없으면 ABSTAIN)로 강제
- "구체성 부족" → 출력 포맷을 강하게 고정(실행/리스크/검증 루틴 포함)

## 주요 변경
1) `/emergent/daily` 동작 변경:
- 기존: 스케줄러 스레드 트리거만 하고 끝
- 변경: (기본) 동기 실행으로 시장별 Champion 생성 + 저장
- `async_run=true`면 예전처럼 백그라운드 실행

2) Market Snapshot 모듈 추가:
- KR/US 대표 지수/ETF/채권/원자재/달러/원화 심볼 포함
- yfinance(선택)로 "근거" 확보. 실패 시 error source로 기록

3) v34 티커 시장 매핑 유틸 제공:
- 005930.KS, 440110.KQ, 숫자코드 → KR
- 그 외 → US

## 적용
- zip을 프로젝트 루트에 풀면 `backend/` 아래로 파일이 들어갑니다.
- 기존 파일 백업 권장: `backend/main.py` 등

## 테스트
1) 서버 재시작
2) 스냅샷 확인
   POST http://127.0.0.1:8000/snapshot/market
3) Daily 실행
   POST http://127.0.0.1:8000/emergent/daily
