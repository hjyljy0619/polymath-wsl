# Investment Ops Contracts

## File Map

- `backend/polymath/emergence/investment_pipeline.py`
- `backend/polymath/maestro.py`
- `backend/main.py`

## Logic Contract

- Keep market regime states as `risk_on`, `neutral`, `risk_off`.
- Keep status semantics:
- `BUY`: only when score/liquidity/acceleration thresholds pass and regime allows.
- `WATCH`: default hold/wait state for unmet conditions.
- `HEDGE`: defensive assets or risk-control state.
- Keep Top Pick gating:
- If `top_pick_enabled` is false, return no Top Pick.
- If Top Pick exists, derive from BUY equity candidates sorted by composite score.

## Output Contract

- Keep `fallback_stock_pack` as the report bridge payload.
- Preserve core keys used by report rendering:
- `market_gate`, `selection_formula`
- `kr7`, `us7`
- `items_kr`, `items_us`
- `top_pick_kr`, `top_pick_us`, `top_pick_overall`
- Keep per-item fields needed by report:
- `ticker`, `status`, `composite_score`, `acceleration_score`, `reason`, `action`, `is_replacement`

## API Contract

- Keep operation endpoints stable:
- `POST /v34/run`
- `GET /v34/run/{job_id}`
- `GET /v34/run/latest`
- `GET /results/latest`
- `GET /results/open?kind=...`
- Keep `/results/open` kind allowlist synchronized with payload keys from latest results builder.

## Regression Signals

- `risk_off` should not force new equity BUY.
- `risk_off` should effectively hold Top Pick (null/none).
- Report section for `KR/US 7종 + Top Pick` should still render when stock pack exists.
- Acceleration field should remain visible in report lines (`accel`).
