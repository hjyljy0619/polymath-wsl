---
name: polymath-investment-ops
description: Operate and validate Polymath Pro investment-emergence logic with regression-safe edits. Use when updating or debugging backend/polymath/emergence/investment_pipeline.py, backend/polymath/maestro.py, or backend/main.py; tuning risk regime logic (risk_on/neutral/risk_off), BUY/WATCH/HEDGE status rules, acceleration filters, KR/US fixed-7 + Top Pick selection, fallback_stock_pack payloads, or v34 result endpoints (/v34/run, /v34/run/latest, /results/latest, /results/open).
---

# Polymath Investment Ops

## Overview

Keep investment logic changes localized, preserve output contracts, and verify that operational endpoints and report text remain aligned.
Use deterministic checks first, then optional runtime checks when backend is running.

## Workflow Decision Tree

- For logic/selection changes in `investment_pipeline.py`, read `references/contracts.md` and run `scripts/verify_investment_targets.sh`.
- For report rendering changes in `maestro.py`, verify section text and key fields from `fallback_stock_pack`.
- For operational API changes in `main.py`, keep request/response shape stable for `/v34/run*` and `/results/*`.
- For mixed changes touching more than one layer, edit in this order: `investment_pipeline.py` -> `maestro.py` -> `main.py`.

## Core Workflow

### 1) Pin the target behavior
- Define expected market regime behavior before editing:
- `risk_off`: disable Top Pick, avoid new equity BUY, allow defensive HEDGE.
- `neutral`: allow selective BUY with stricter acceleration/composite thresholds.
- `risk_on`: allow BUY with baseline thresholds.
- Define expected output fields for `fallback_stock_pack` before code changes.

### 2) Edit the minimum surface
- Prefer updating one decision function at a time (`_assess_market_gate`, scoring, status assignment, top-pick selection).
- Keep formulas and thresholds explicit in code and report output.
- Keep backward-compatible keys in payloads unless the user explicitly asks to break contract.

### 3) Preserve report/API coupling
- Keep `fallback_stock_pack` keys aligned with report rendering in `maestro.py`.
- Keep `/results/latest` output format stable when adding new result types.
- Keep `/results/open?kind=...` allowlist synchronized with payload keys.

### 4) Run deterministic validation
- Run:
```bash
bash skills/polymath-investment-ops/scripts/verify_investment_targets.sh
python3 skills/polymath-investment-ops/scripts/replay_fallback_stock_pack.py
```
- If a file fails compile or key markers disappear, fix before runtime testing.

### 4.5) Tune fallback thresholds (optional, Optuna-ready)
- Tune `risk_on/neutral/risk_off` and BUY/WATCH/HEDGE cutoffs from replay fixtures:
```bash
python3 backend/scripts/tune_investment_thresholds.py --trials 80
```
- Output:
  - `backend/data/investment_thresholds.json` (runtime-loaded threshold profile)
  - `skills/polymath-investment-ops/tmp/threshold_tuning_report.json` (fixture-level loss report)

### 5) Run optional runtime smoke checks
- If backend is running on `127.0.0.1:8000`, run:
```bash
curl -s http://127.0.0.1:8000/results/latest
curl -s -X POST http://127.0.0.1:8000/v34/run -H 'content-type: application/json' -d '{"slot":"manual"}'
curl -s http://127.0.0.1:8000/v34/run/latest
python3 skills/polymath-investment-ops/scripts/api_snapshot_regression.py capture-compare \
  --base-url http://127.0.0.1:8000 \
  --golden skills/polymath-investment-ops/fixtures/api_snapshot.golden.json \
  --candidate skills/polymath-investment-ops/tmp/api_snapshot.current.json \
  --bootstrap-golden
```
- Confirm latest payload is present and v34 job transitions `queued/running/completed|failed`.

## Guardrails

- Do not force BUY recommendations in `risk_off`.
- Do not emit Top Pick when `top_pick_enabled` is false.
- Do not remove KR/US fixed-7 structure unless explicitly requested.
- Do not change `fallback_stock_pack` key names without updating report and consumers.
- Do not introduce placeholders when a ticker pool can be sourced from vault/deep-dive outputs.

## Resources

- `scripts/verify_investment_targets.sh`: compile and key-marker checks for the three core files.
- `scripts/replay_fallback_stock_pack.py`: fixture replay for `fallback_stock_pack` and market regime/top-pick regression.
- `scripts/api_snapshot_regression.py`: normalized snapshot capture/compare for `/results/latest` and `/v34/run/latest`.
- `scripts/run_investment_regression_suite.sh`: one-shot wrapper (`verify` + `replay` + optional API snapshot compare).
- `backend/scripts/tune_investment_thresholds.py`: Optuna/random-search tuner that writes runtime threshold profile.
- `references/contracts.md`: output and endpoint contract that must remain stable during edits.
