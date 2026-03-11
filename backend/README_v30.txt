polymath_patch_v30_news_impact_theme_outcome.zip

Goal (v30):
- News → Dedupe → Region Top3 impact ranking (heuristic, link-preserving)
- Theme clustering: optional ThemeClusterer + deterministic fallback clusters
- Preface shows News Impact Top3 per region so the user can sanity-check evidence exists
- Persist evidence bundle per run: vault/evidence_bundle_<run_id>.json (v34 + ranked news + themes + outcomes)

Files:
- backend/polymath/emergence/pipeline.py (updated)

Apply:
1) Unzip
2) Copy 'backend/' onto your project root (merge/overwrite)
3) Restart backend

Notes:
- This patch is best-effort and backward-compatible: it uses optional modules if present.
- It does not require extra uploads.
Generated: 2026-02-02T05:18:10
