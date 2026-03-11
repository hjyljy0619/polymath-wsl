import sqlite3
import json
import datetime
import uuid
import os
from pathlib import Path
from typing import Dict, Any, List, Optional

# Load env if possible
try:
    from dotenv import load_dotenv
    load_dotenv()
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
        
        

        # 7. Chat Turns (Conversation Memory in Vault)
        c.execute('''CREATE TABLE IF NOT EXISTS chat_turns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT,
            timestamp TEXT,
            user_message TEXT,
            assistant_message TEXT,
            meta_json TEXT
        )''')
        c.execute("CREATE INDEX IF NOT EXISTS idx_chat_turns_session_ts ON chat_turns(session_id, timestamp)")

        # 8. Memory Facts (Key-Value long-term facts)
        c.execute('''CREATE TABLE IF NOT EXISTS memory_facts (
            key TEXT PRIMARY KEY,
            value_json TEXT,
            updated_at TEXT,
            source TEXT
        )''')

        # 9. Market Snapshots (Evidence Bundle storage)
        c.execute('''CREATE TABLE IF NOT EXISTS market_snapshots (
            snapshot_id TEXT PRIMARY KEY,
            captured_at TEXT,
            markets TEXT,
            snapshot_json TEXT
        )''')
        c.execute("CREATE INDEX IF NOT EXISTS idx_market_snapshots_ts ON market_snapshots(captured_at)")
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



    # === Chat Memory ===
    def save_chat_turn(self, session_id: str, user_message: str, assistant_message: str, meta: Optional[Dict[str, Any]] = None):
        if not session_id:
            session_id = "default"
        meta_json = json.dumps(meta or {}, ensure_ascii=False)
        with self._get_conn() as conn:
            conn.execute(
                "INSERT INTO chat_turns (session_id, timestamp, user_message, assistant_message, meta_json) VALUES (?, ?, ?, ?, ?)",
                (session_id, datetime.datetime.now().isoformat(), user_message, assistant_message, meta_json)
            )

    def get_chat_context(self, session_id: str, n_recent: int = 8) -> str:
        if not session_id:
            session_id = "default"
        with self._get_conn() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT timestamp, user_message, assistant_message FROM chat_turns WHERE session_id=? ORDER BY timestamp DESC LIMIT ?",
                (session_id, n_recent)
            ).fetchall()
        rows = list(reversed(rows))
        parts = []
        for r in rows:
            parts.append(f"User: {r['user_message']}")
            parts.append(f"Assistant: {r['assistant_message']}")
        return "\n".join(parts)

    def search_chat_turns(self, query: str, limit: int = 20) -> List[Dict[str, Any]]:
        q = (query or "").strip()
        if not q:
            return []
        like = f"%{q}%"
        with self._get_conn() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM chat_turns WHERE user_message LIKE ? OR assistant_message LIKE ? ORDER BY timestamp DESC LIMIT ?",
                (like, like, limit)
            ).fetchall()
            return [dict(r) for r in rows]

    # === Memory Facts (KV) ===
    def upsert_fact(self, key: str, value: Any, source: str = "user"):
        k = (key or "").strip()
        if not k:
            return
        with self._get_conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO memory_facts (key, value_json, updated_at, source) VALUES (?, ?, ?, ?)",
                (k, json.dumps(value, ensure_ascii=False), datetime.datetime.now().isoformat(), source)
            )

    def get_facts(self) -> Dict[str, Any]:
        with self._get_conn() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("SELECT key, value_json FROM memory_facts").fetchall()
        out: Dict[str, Any] = {}
        for r in rows:
            try:
                out[r["key"]] = json.loads(r["value_json"])
            except Exception:
                out[r["key"]] = r["value_json"]
        return out

    # === Market Snapshots ===
    def save_market_snapshot(self, snapshot: Dict[str, Any]):
        if not snapshot:
            return
        snapshot_id = snapshot.get("snapshot_id") or snapshot.get("id") or str(uuid.uuid4())[:8]
        captured_at = snapshot.get("captured_at") or datetime.datetime.now().isoformat()
        markets = snapshot.get("markets") or []
        if isinstance(markets, list):
            markets_str = ",".join(markets)
        else:
            markets_str = str(markets)
        with self._get_conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO market_snapshots (snapshot_id, captured_at, markets, snapshot_json) VALUES (?, ?, ?, ?)",
                (snapshot_id, captured_at, markets_str, json.dumps(snapshot, ensure_ascii=False))
            )

    def get_latest_market_snapshot(self, markets: Optional[List[str]] = None) -> Optional[Dict[str, Any]]:
        with self._get_conn() as conn:
            conn.row_factory = sqlite3.Row
            if markets:
                # loose match: any of markets contained
                clauses = " OR ".join(["markets LIKE ?"] * len(markets))
                params = [f"%{m}%" for m in markets]
                row = conn.execute(
                    f"SELECT snapshot_json FROM market_snapshots WHERE {clauses} ORDER BY captured_at DESC LIMIT 1",
                    params
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT snapshot_json FROM market_snapshots ORDER BY captured_at DESC LIMIT 1"
                ).fetchone()
        if not row:
            return None
        try:
            return json.loads(row["snapshot_json"])
        except Exception:
            return None

# Singleton instance
vault = VaultDB()
