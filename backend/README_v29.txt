polymath_patch_v29_emergence_sharpener.zip

What’s new in v29 (built on v28):
- CONTRARIAN card 강화: 비합의 가설 A/B/C + 각 가설 트리거 2개 필수
- 2차/3차 효과 맵 강화: 전이 경로(Transmission Path) 3단계 명시 강제(없으면 rewrite 유도)
- HEDGE_MACRO 카드: 최소 2개 헤지/완충 수단 제시(가능하면 EVIDENCE hedge_candidates 활용)
- v34 후보가 없을 때( NO_FILE / STALE / NO_CANDIDATES ):
  - KR/US 카드는 '워치리스트' 톤 강제(강한 매수 주장/OPEN status 방지)
  - status는 WATCH 유지하도록 guard
- 근거(Evidence) 품질 향상:
  - 근거 태그 형식 유지 + 링크(가능하면 URL) 포함 유도
  - CONTRARIAN 카드 근거는 최소 2개 권역(KR/US/JP/CN/EU) 분산 강제
- 테마 중복 감지 개선(정규화 기준)

Apply:
1) unzip
2) copy backend/ into your project root (merge/overwrite)
3) restart backend
