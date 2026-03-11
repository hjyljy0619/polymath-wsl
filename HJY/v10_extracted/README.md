# Polymath Patch v10 — Dialogue + Memory + Emergence Quality

## What this patch fixes
1) CHAT path now injects MARKET SNAPSHOT (previously missing), so current-data questions can be answered only when snapshot exists.
2) Sentinel verification is applied to CHAT + EMERGENT responses (freshness fail-closed).
3) Persistent conversation memory via SQLite:
   - chat_turns table (session-scoped)
   - memory_facts table (key/value)
4) Dialogue naturalness rewrite pass (only when bad patterns are detected).
5) main.py: missing 'threading' import fixed; optional session_id accepted.

## How to apply
- Copy these files into your repo:
  backend/main.py
  backend/polymath/maestro.py
  backend/polymath/vault_db.py

(If you already modified these files, merge carefully.)

## Optional
Frontend can send `session_id` with each /chat request. If omitted, backend uses "default".
