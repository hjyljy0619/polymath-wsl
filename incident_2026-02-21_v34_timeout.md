# Incident Report: v34 Linked Emergence Timeout

- Date: 2026-02-21 (Sat), 18:21 KST
- Severity: Medium-High
- Status: Open

## Summary
`v34 연동 창발 아이디어` 실행 시 장시간 대기 후 결과가 표시되지 않고 프론트에서 타임아웃 에러가 발생함.

## Observed Symptoms
- Assistant UI message:
  - `요청 처리 중 오류가 발생했습니다.`
  - `요청 시간 초과(600초): 처리 대상이 많아 지연 중입니다.`
- User perception: "오래 돌다가 결과물 없이 종료"

## Evidence
- Screenshot:
  - `/mnt/c/Users/hjylj/OneDrive/Desktop/화면 캡처 2026-02-21 182144.png`
- Related code:
  - Front timeout handling: `frontend/app/chat/page.tsx:64`, `frontend/app/chat/page.tsx:82`
  - Emergence API request: `frontend/app/chat/page.tsx:238`
  - context_mode payload: `frontend/app/chat/page.tsx:241`
  - Backend emergence pipeline entry: `backend/api/polymathpro_router.py:537`

## Reproduction Context
- Trigger button: `v34 연동 창발 아이디어`
- Front timeout already extended from 180s to 600s, but still timeout observed.

## Suspected Causes (Priority)
1. Backend emergence pipeline exceeds 600s (slow or stalled stage).
2. Overlapping requests (previous run still active while new run starts).
3. Model response/parsing path produces effectively empty output.

## Impact
- Core flow reliability degraded for `v34`-linked idea generation.
- User receives failure-like outcome despite long runtime.

## Monday Action Checklist
1. Ensure single backend process (no duplicate server workers).
2. Add/verify per-request stage timing logs for `/api/emergence/run`:
   - harvest
   - map-reduce
   - reasoner
   - builder
   - auditor
3. Validate `context_mode=v34_linked` path and actual data volume at each stage.
4. Move long-running emergence to job/poll style to avoid frontend timeout/result-loss coupling.
5. Add guard against duplicate in-flight emergence requests from UI.

## Recent Changes Already Applied
- Added context routing modes:
  - `news_stock`
  - `v34_linked`
- Front timeout increased and button-specific `context_mode` wiring added.
- `v34_ingest` snapshot timestamp (`generated_ts`) normalization added.

