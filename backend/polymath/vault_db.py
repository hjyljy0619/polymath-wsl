import sqlite3
import json
import datetime
import os
from pathlib import Path
from typing import Dict, Any, List, Optional

# Load env if possible
try:
    from dotenv import load_dotenv
    _ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
    load_dotenv(dotenv_path=_ENV_PATH, override=False)
except ImportError:
    pass

def get_default_db_path() -> Path:
    poly_home = os.getenv("POLYMATH_HOME")
    if poly_home:
        base = Path(poly_home)
    else:
        # Fallback to backend root (parent of this file's folder)
        base = Path(__file__).parent.parent
    
    return base / "vault" / "polymath.db"

class VaultDB:
    """
    Polymath Central Vault (SQLite MVP).
    Stores: DailyRuns, Ideas, GateReports, Outcomes, V34Snapshots.
    """
    def __init__(self, db_path: Path = None):
        self.db_path = db_path or get_default_db_path()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()
        self._migrate_db()

    def _migrate_db(self):
        """Ensure columns exist for existing tables."""
        with self._get_conn() as conn:
            # Check news_items columns
            try:
                # Naively try to add columns. SQLite will error if they exist, which we catch.
                # Or check pragma table_info.
                cursor = conn.execute("PRAGMA table_info(news_items)")
                columns = [info[1] for info in cursor.fetchall()]
                
                if "full_text" not in columns:
                    conn.execute("ALTER TABLE news_items ADD COLUMN full_text TEXT")
                    print("[VaultDB] Migrated: Added full_text to news_items")
                
                if "raw_content" not in columns:
                    conn.execute("ALTER TABLE news_items ADD COLUMN raw_content TEXT")
                    print("[VaultDB] Migrated: Added raw_content to news_items")
                    
            except Exception as e:
                print(f"[VaultDB] Migration warning: {e}")


    def _init_db(self):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        
        # 1. Runs (Daily Execution)
        c.execute('''CREATE TABLE IF NOT EXISTS runs (
            id TEXT PRIMARY KEY,
            timestamp TEXT,
            focus TEXT,
            status TEXT
        )''')
        
        # 2. Ideas (The Cards)
        c.execute('''CREATE TABLE IF NOT EXISTS ideas (
            id TEXT PRIMARY KEY,
            run_id TEXT,
            title TEXT,
            json_content TEXT,
            created_at TEXT
        )''')
        
        # 3. Gate Reports
        c.execute('''CREATE TABLE IF NOT EXISTS gates (
            idea_id TEXT PRIMARY KEY,
            passed INTEGER,
            score INTEGER,
            report_json TEXT
        )''')
        
        # 4. Outcomes (Evolution Labels) - Enhanced for V5
        c.execute('''CREATE TABLE IF NOT EXISTS outcomes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            idea_id TEXT,
            status TEXT DEFAULT 'PENDING',
            target_date TEXT,
            eval_period INTEGER,
            result TEXT,
            reason TEXT,
            timestamp TEXT,
            metrics_json TEXT
        )''')
        
        # 6. Idea Signatures (Novelty Gate)
        c.execute('''CREATE TABLE IF NOT EXISTS idea_signatures (
            idea_id TEXT PRIMARY KEY,
            signature TEXT,
            created_at TEXT
        )''')
        
        # 5. V34 Snapshots (Evidence Link)
        c.execute('''CREATE TABLE IF NOT EXISTS v34_snapshots (
            run_id TEXT PRIMARY KEY,
            generated_ts TEXT,
            snapshot_json TEXT
        )''')
        
        
        # 7. Chat Turns (Conversation recall with provenance)
        c.execute('''CREATE TABLE IF NOT EXISTS chat_turns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT,
            role TEXT,
            content TEXT,
            created_at TEXT,
            meta_json TEXT
        )''')


        # 8. Memory Facts (explicit, provenance-backed)
        c.execute('''CREATE TABLE IF NOT EXISTS memory_facts (
            key TEXT PRIMARY KEY,
            value TEXT,
            confidence REAL DEFAULT 1.0,
            source_session_id TEXT,
            source_turn_id INTEGER,
            updated_at TEXT
        )''')


        # 9. Market Snapshots (Evidence bundle cache)
        c.execute('''CREATE TABLE IF NOT EXISTS market_snapshots (
            snapshot_id TEXT PRIMARY KEY,
            captured_at TEXT,
            markets TEXT,
            json_content TEXT
        )''')


        # 10. News Items (RSS cache; no API key required)
        c.execute('''CREATE TABLE IF NOT EXISTS news_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            scope TEXT,
            title TEXT,
            link TEXT,
            source TEXT,
            published_at TEXT,
            fetched_at TEXT,
            summary TEXT,
            full_text TEXT,
            raw_content TEXT,
            hash TEXT UNIQUE
        )''')


        # 11. Evidence Bundles (news clusters + market/v34 snapshots)
        c.execute('''CREATE TABLE IF NOT EXISTS evidence_bundles (
            id TEXT PRIMARY KEY,
            run_id TEXT,
            kind TEXT,
            json_content TEXT,
            created_at TEXT
        )''')

        # 12. Training Samples (For Learner QLoRA)
        c.execute('''CREATE TABLE IF NOT EXISTS training_samples (
            id TEXT PRIMARY KEY,
            source TEXT,
            conversations TEXT,  -- JSON string
            metadata TEXT,       -- JSON string
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            status TEXT DEFAULT 'pending' -- pending, approved, rejected
        )''')

        conn.commit()
        conn.close()

    def _get_conn(self):
        return sqlite3.connect(self.db_path)

    def save_run(self, run_id: str, focus: str):
        with self._get_conn() as conn:
            conn.execute("INSERT OR REPLACE INTO runs (id, timestamp, focus, status) VALUES (?, ?, ?, ?)",
                         (run_id, datetime.datetime.now().isoformat(), focus, "COMPLETED"))

    def save_v34_snapshot(self, run_id: str, snapshot: Dict):
        if not snapshot: return
        with self._get_conn() as conn:
            conn.execute("INSERT OR REPLACE INTO v34_snapshots (run_id, generated_ts, snapshot_json) VALUES (?, ?, ?)",
                         (run_id, snapshot.get('generated_ts', ''), json.dumps(snapshot, ensure_ascii=False)))

    def get_v34_snapshot(self, run_id: str):
        """Return the v34 snapshot for a given run_id (if any)."""
        try:
            with self._get_conn() as conn:
                row = conn.execute(
                    "SELECT snapshot_json FROM v34_snapshots WHERE run_id = ? LIMIT 1",
                    (run_id,),
                ).fetchone()
                if not row:
                    return None
                return json.loads(row[0])
        except Exception:
            return None

    def get_latest_v34_snapshot(self):
        """Return the most recent v34 snapshot across runs (if any)."""
        try:
            with self._get_conn() as conn:
                rows = conn.execute(
                    "SELECT rowid, generated_ts, snapshot_json FROM v34_snapshots"
                ).fetchall()
                if not rows:
                    return None

                best_json = None
                best_key = None
                for row in rows:
                    rowid = int(row[0] or 0)
                    generated_ts = str(row[1] or "")
                    snapshot_json = row[2]
                    ts_key = self._parse_v34_generated_ts(generated_ts)
                    key = (ts_key, rowid)
                    if best_key is None or key > best_key:
                        best_key = key
                        best_json = snapshot_json

                if not best_json:
                    return None
                return json.loads(best_json)
        except Exception:
            return None

    @staticmethod
    def _parse_v34_generated_ts(raw_ts: str) -> datetime.datetime:
        raw = str(raw_ts or "").strip()
        if not raw:
            return datetime.datetime.min

        # New snapshots use ISO format, legacy rows may use compact yyyymmdd_hhmm[ss].
        try:
            return datetime.datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except Exception:
            pass

        for fmt in ("%Y%m%d_%H%M%S", "%Y%m%d_%H%M", "%Y%m%d"):
            try:
                return datetime.datetime.strptime(raw, fmt)
            except Exception:
                continue
        return datetime.datetime.min


    def save_idea(self, idea: Dict, run_id: str):
        idea_id = idea.get('id')
        with self._get_conn() as conn:
            conn.execute("INSERT OR REPLACE INTO ideas (id, run_id, title, json_content, created_at) VALUES (?, ?, ?, ?, ?)",
                         (idea_id, run_id, idea.get('title'), json.dumps(idea, ensure_ascii=False), datetime.datetime.now().isoformat()))

    def save_gate(self, idea_id: str, passed: bool, score: int, report: Dict):
        with self._get_conn() as conn:
            conn.execute("INSERT OR REPLACE INTO gates (idea_id, passed, score, report_json) VALUES (?, ?, ?, ?)",
                         (idea_id, 1 if passed else 0, score, json.dumps(report, ensure_ascii=False)))
            
    def save_outcome(self, idea_id: str, result: str, reason: str, metrics: Dict):
        with self._get_conn() as conn:
            conn.execute("INSERT INTO outcomes (idea_id, result, reason, timestamp, metrics_json) VALUES (?, ?, ?, ?, ?)",
                         (idea_id, result, reason, datetime.datetime.now().isoformat(), json.dumps(metrics, ensure_ascii=False)))

    def get_recent_outcomes(self, limit=10) -> List[Dict]:
        with self._get_conn() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("SELECT * FROM outcomes ORDER BY timestamp DESC LIMIT ?", (limit,)).fetchall()
            return [dict(r) for r in rows]


    # =========================
    # Conversation + Memory API
    # =========================
    def save_chat_turn(self, session_id: str, role: str, content: str, meta: Optional[Dict[str, Any]] = None) -> int:
        session_id = session_id or "default"
        meta_json = json.dumps(meta or {}, ensure_ascii=False)
        with self._get_conn() as conn:
            cur = conn.execute(
                "INSERT INTO chat_turns (session_id, role, content, created_at, meta_json) VALUES (?, ?, ?, ?, ?)",
                (session_id, role, content, datetime.datetime.now().isoformat(), meta_json)
            )
            return int(cur.lastrowid)

    def get_recent_chat(self, session_id: str, limit: int = 10) -> List[Dict[str, Any]]:
        session_id = session_id or "default"
        with self._get_conn() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM chat_turns WHERE session_id = ? ORDER BY id DESC LIMIT ?",
                (session_id, int(limit))
            ).fetchall()
            return [dict(r) for r in reversed(rows)]

    def upsert_memory_fact(self, key: str, value: str, confidence: float = 1.0, source_session_id: str = "default", source_turn_id: Optional[int] = None):
        with self._get_conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO memory_facts (key, value, confidence, source_session_id, source_turn_id, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                (key, value, float(confidence), source_session_id, source_turn_id, datetime.datetime.now().isoformat())
            )

    def get_memory_fact(self, key: str) -> Optional[Dict[str, Any]]:
        with self._get_conn() as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT * FROM memory_facts WHERE key = ?", (key,)).fetchone()
            return dict(row) if row else None

    def list_memory_facts(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._get_conn() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("SELECT * FROM memory_facts ORDER BY updated_at DESC LIMIT ?", (int(limit),)).fetchall()
            return [dict(r) for r in rows]

    # =========================
    # Market Snapshot Cache API
    # =========================
    def save_market_snapshot(self, snapshot: Dict[str, Any]):
        if not snapshot:
            return
        snapshot_id = snapshot.get("snapshot_id") or snapshot.get("id") or datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        captured_at = snapshot.get("captured_at") or datetime.datetime.now().isoformat()
        markets = ",".join(snapshot.get("markets", [])) if isinstance(snapshot.get("markets"), list) else str(snapshot.get("markets") or "")
        with self._get_conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO market_snapshots (snapshot_id, captured_at, markets, json_content) VALUES (?, ?, ?, ?)",
                (snapshot_id, captured_at, markets, json.dumps(snapshot, ensure_ascii=False))
            )

    def get_latest_market_snapshot(self, market: Optional[str] = None) -> Optional[Dict[str, Any]]:
        with self._get_conn() as conn:
            conn.row_factory = sqlite3.Row
            if market:
                row = conn.execute(
                    "SELECT * FROM market_snapshots WHERE markets LIKE ? ORDER BY captured_at DESC LIMIT 1",
                    (f"%{market}%",)
                ).fetchone()
            else:
                row = conn.execute("SELECT * FROM market_snapshots ORDER BY captured_at DESC LIMIT 1").fetchone()
            if not row:
                return None
            try:
                return json.loads(row["json_content"])
            except Exception:
                return None

    # =========================
    # News Cache API (RSS)
    # =========================
    def upsert_news_items(self, scope: str, items: List[Dict[str, Any]]) -> int:
        if not items:
            return 0
        inserted = 0
        with self._get_conn() as conn:
            for it in items:
                h = it.get("hash")
                if not h:
                    continue
                try:
                    conn.execute(
                        "INSERT OR IGNORE INTO news_items (scope, title, link, source, published_at, fetched_at, summary, full_text, raw_content, hash) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (
                            scope,
                            it.get("title",""),
                            it.get("link",""),
                            it.get("source",""),
                            it.get("published_at",""),
                            it.get("fetched_at",""),
                            it.get("summary",""),
                            it.get("full_text",""),
                            it.get("raw_content",""),
                            h,
                        )
                    )
                except Exception:
                    pass
            try:
                inserted = int(conn.total_changes)
            except Exception:
                inserted = 0
        return inserted

    def get_recent_news(self, scopes: List[str], limit: int = 40, max_age_hours: int = 48) -> List[Dict[str, Any]]:
        scopes = scopes or []
        now = datetime.datetime.now()
        cutoff = (now - datetime.timedelta(hours=int(max_age_hours))).isoformat()
        with self._get_conn() as conn:
            conn.row_factory = sqlite3.Row
            if scopes:
                placeholders = ",".join(["?"] * len(scopes))
                rows = conn.execute(
                    f"SELECT * FROM news_items WHERE scope IN ({placeholders}) AND fetched_at >= ? "
                    "ORDER BY id DESC LIMIT ?",
                    (*scopes, cutoff, int(limit))
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM news_items WHERE fetched_at >= ? ORDER BY id DESC LIMIT ?",
                    (cutoff, int(limit))
                ).fetchall()
            return [dict(r) for r in rows]

    # =========================
    # Evidence Bundle API
    # =========================
    def save_evidence_bundle(self, bundle_id: str, run_id: str, kind: str, bundle: Dict[str, Any]):
        with self._get_conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO evidence_bundles (id, run_id, kind, json_content, created_at) VALUES (?, ?, ?, ?, ?)",
                (bundle_id, run_id, kind, json.dumps(bundle, ensure_ascii=False), datetime.datetime.now().isoformat())
            )

    def get_recent_evidence_bundles(self, limit: int = 20) -> List[Dict[str, Any]]:
        with self._get_conn() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM evidence_bundles ORDER BY created_at DESC LIMIT ?",
                (int(limit),)
            ).fetchall()
            return [dict(r) for r in rows]

    # =========================
    # Training Data API (Learner)
    # =========================
    def save_training_sample(self, conversations: List[Dict], source: str = "auto", metadata: Dict = None):
        """Save a sample for Learner model training"""
        import uuid
        sample_id = str(uuid.uuid4())
        meta_json = json.dumps(metadata or {}, ensure_ascii=False)
        conv_json = json.dumps(conversations, ensure_ascii=False)
        
        with self._get_conn() as conn:
            conn.execute(
                "INSERT INTO training_samples (id, source, conversations, metadata, status) VALUES (?, ?, ?, ?, ?)",
                (sample_id, source, conv_json, meta_json, 'pending')
            )
            return sample_id

    def get_training_samples(self, limit: int = 100, status: str = "pending") -> List[Dict[str, Any]]:
        """Get samples for training"""
        with self._get_conn() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT id, source, conversations, metadata, created_at FROM training_samples WHERE status = ? ORDER BY created_at DESC LIMIT ?",
                (status, int(limit))
            ).fetchall()
            
            results = []
            for row in rows:
                results.append({
                    "id": row["id"],
                    "source": row["source"],
                    "conversations": json.loads(row["conversations"]),
                    "metadata": json.loads(row["metadata"]),
                    "created_at": row["created_at"]
                })
            return results


# Singleton instance
vault = VaultDB()
