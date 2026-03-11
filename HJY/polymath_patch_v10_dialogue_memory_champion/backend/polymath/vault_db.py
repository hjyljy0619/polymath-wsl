import sqlite3
import json
import re
import datetime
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
        
        
        # 6b. Chat Turns (Conversation Memory)
        c.execute('''CREATE TABLE IF NOT EXISTS chat_turns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT,
            role TEXT,
            content TEXT,
            ts TEXT
        )''')
        c.execute("CREATE INDEX IF NOT EXISTS idx_chat_turns_session_ts ON chat_turns(session_id, ts)")

        # 6c. Memory Facts (Key-Value)
        c.execute('''CREATE TABLE IF NOT EXISTS memory_facts (
            key TEXT PRIMARY KEY,
            value_json TEXT,
            confidence REAL,
            updated_at TEXT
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
    # Conversation Memory (V10)
    # =========================
    def log_turn(self, session_id: str, role: str, content: str):
        if not content:
            return
        with self._get_conn() as conn:
            conn.execute(
                "INSERT INTO chat_turns (session_id, role, content, ts) VALUES (?, ?, ?, ?)",
                (session_id or "default", role, content, datetime.datetime.now().isoformat()),
            )

    def get_recent_turns(self, session_id: str = "default", limit: int = 12) -> List[Dict[str, Any]]:
        with self._get_conn() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT role, content, ts FROM chat_turns WHERE session_id=? ORDER BY id DESC LIMIT ?",
                (session_id or "default", int(limit)),
            ).fetchall()
            return [dict(r) for r in reversed(rows)]

    def search_turns(self, query: str, session_id: Optional[str] = None, limit: int = 6) -> List[Dict[str, Any]]:
        """Lightweight lexical search (LIKE). Intended as a cheap relevance booster."""
        q = (query or "").strip()
        if not q:
            return []
        tokens = [t for t in re.split(r"\s+", q) if len(t) >= 2][:6]
        if not tokens:
            return []
        like_clauses = " OR ".join(["content LIKE ?"] * len(tokens))
        params = [f"%{t}%" for t in tokens]
        base_sql = f"SELECT role, content, ts FROM chat_turns WHERE ({like_clauses})"
        if session_id:
            base_sql += " AND session_id=?"
            params.append(session_id)
        base_sql += " ORDER BY id DESC LIMIT ?"
        params.append(int(limit))
        with self._get_conn() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(base_sql, tuple(params)).fetchall()
            return [dict(r) for r in rows]

    # =========================
    # Memory Facts (V10)
    # =========================
    def upsert_fact(self, key: str, value: Any, confidence: float = 0.7):
        if not key:
            return
        with self._get_conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO memory_facts (key, value_json, confidence, updated_at) VALUES (?, ?, ?, ?)",
                (key, json.dumps(value, ensure_ascii=False), float(confidence), datetime.datetime.now().isoformat()),
            )

    def get_fact(self, key: str) -> Optional[Dict[str, Any]]:
        with self._get_conn() as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT * FROM memory_facts WHERE key=?", (key,)).fetchone()
            return dict(row) if row else None

    def get_facts(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._get_conn() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("SELECT * FROM memory_facts ORDER BY updated_at DESC LIMIT ?", (int(limit),)).fetchall()
            return [dict(r) for r in rows]


# Singleton instance
vault = VaultDB()