README v31 — Market-aware News Impact Ranking

What’s new vs v30:
1) Market-move aware impact ranking
   - Uses MarketSnapshot deltas (when available) for VIX/DXY/10Y/USDKRW/USDJPY/Gold/Oil + regional indices.
   - Headlines aligned with actual movers (rates/FX/energy/volatility) get boosted.
   - Adds regime tag: RISK_OFF / RISK_ON / NEUTRAL (heuristic).

2) Anchor symbols extended
   - Adds ^TNX (US 10Y yield) and ^IRX (13-week T-bill proxy) to anchors.
   - Ticker selection is now priority-based so anchors are less likely to get dropped under the 25-symbol limit:
     v34 candidates (<=10) → watchlist (<=5) → anchors (fill to 25)

3) Evidence Status now shows MarketMoves summary line
   - Example: MarketMoves: VIX +3.2% / DXY +0.4% / 10Y +1.1% ... (regime=RISK_OFF)

Install:
- Unzip and merge the included backend/ folder into your project root (where your existing backend/ lives),
  overwriting files.
- Restart the backend process.

Files touched:
- backend/polymath/emergence/pipeline.py
