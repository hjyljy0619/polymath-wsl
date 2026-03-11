import sqlite3
import json
import logging
from typing import Dict, Any, Optional, List, Union
from datetime import datetime
from pathlib import Path

# DB Path default
DEFAULT_DB_PATH = "c:/Polymath/backend/vault_v35.db"

def get_connection(db_path: str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn

def init_vault(db_path: str = DEFAULT_DB_PATH):
    """Initializes the SQLite Vault with the V35 Schema."""
    conn = get_connection(db_path)
    cur = conn.cursor()
    
    # 1. runs (AuditV1)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS runs (
        run_id TEXT PRIMARY KEY,
        started_at TEXT,
        ended_at TEXT,
        config_hash TEXT,
        bundle_hash TEXT,
        errors TEXT, -- JSON array
        audit_payload TEXT -- Full AuditV1 JSON
    );
    """)

    # 2. messages (Chat Logs)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS messages (
        msg_id INTEGER PRIMARY KEY AUTOINCREMENT,
        run_id TEXT,
        role TEXT, -- user, assistant, system
        content TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        metadata TEXT -- JSON
    );
    """)

    # 3. memory_items (Long-term generic memory)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS memory_items (
        item_id TEXT PRIMARY KEY,
        category TEXT, -- fact, rule, summary, etc.
        content TEXT,
        embedding BLOB, -- Optional: raw bytes or link to vector store
        created_at TEXT,
        source_ref TEXT -- link to evidence_id or bundle_id
    );
    """)

    # 4. evidence_items (EvidenceBundleV1 Items)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS evidence_items (
        evidence_id TEXT PRIMARY KEY,
        bundle_id TEXT,
        source_type TEXT,
        source_name TEXT,
        content_payload TEXT, -- JSON
        reliability TEXT,
        created_at TEXT,
        FOREIGN KEY(bundle_id) REFERENCES runs(bundle_hash) -- conceptual link
    );
    """)

    # 5. idea_cards (IdeaV1/IdeaCardV1)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS idea_cards (
        idea_id TEXT PRIMARY KEY,
        run_id TEXT,
        created_at TEXT,
        title TEXT,
        idea_type TEXT,
        market TEXT,
        regime TEXT,
        confidence REAL,
        status TEXT, -- PASS, ABSTAIN, FAIL (Final Gate)
        summary TEXT,
        full_json TEXT, -- Full IdeaV1 JSON
        FOREIGN KEY(run_id) REFERENCES runs(run_id)
    );
    """)

    # 6. gate_decisions (GateDecisionV1 Trace)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS gate_decisions (
        decision_id INTEGER PRIMARY KEY AUTOINCREMENT,
        idea_id TEXT,
        gate_name TEXT,
        status TEXT, -- PASS, FAIL, ABSTAIN
        reason_codes TEXT, -- JSON list
        score_delta REAL,
        timestamp TEXT,
        FOREIGN KEY(idea_id) REFERENCES idea_cards(idea_id)
    );
    """)

    # 7. outcomes (Feedback/Evolution Labels)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS outcomes (
        outcome_id INTEGER PRIMARY KEY AUTOINCREMENT,
        idea_id TEXT,
        result_label TEXT, -- Success, Fail, Hold
        numeric_value REAL, -- e.g. PnL %
        recorded_at TEXT DEFAULT CURRENT_TIMESTAMP,
        notes TEXT,
        FOREIGN KEY(idea_id) REFERENCES idea_cards(idea_id)
    );
    """)

    conn.commit()
    conn.close()
    logging.info(f"Vault initialized at {db_path}")

def save_idea_json(idea, project_root: str = "c:/Polymath/backend") -> str:
    """
    Saves IdeaCard to local JSON file (Notion replacement).
    Path: POLYMATH_HOME/data/ideas/YYYY-MM-DD/idea_<id>.json
    """
    # Create path structure
    today_str = datetime.now().strftime("%Y-%m-%d")
    base_dir = Path(project_root) / "data" / "ideas" / today_str
    base_dir.mkdir(parents=True, exist_ok=True)
    
    # Serialize IdeaCard (Pydantic or dict)
    if hasattr(idea, 'model_dump_json'):
        idea_data = json.dumps(idea.model_dump(), ensure_ascii=False, indent=2)
    elif hasattr(idea, 'json'):
        # Still support v1 if necessary, but preferred is model_dump for v2
        try:
            idea_data = idea.json(ensure_ascii=False, indent=2)
        except TypeError:
            idea_data = json.dumps(idea.dict(), ensure_ascii=False, indent=2)
    else:
        idea_data = json.dumps(idea, default=str, indent=2)
    
    idea_id = getattr(idea, 'idea_id', 'unknown')
    
    file_path = base_dir / f"idea_{idea_id}.json"
    file_path.write_text(idea_data, encoding="utf-8")
    logging.info(f"Saved Idea JSON to: {file_path}")
    return str(file_path)

def save_idea(idea, run_id: str, db_path: str = DEFAULT_DB_PATH):
    """
    Saves IdeaCard to SQLite Vault (Indexing & Search).
    """
    conn = get_connection(db_path)
    cur = conn.cursor()
    
    # Serialize logic (assuming Pydantic model)
    if hasattr(idea, 'model_dump'):
        idea_dict = idea.model_dump()
    elif hasattr(idea, 'dict'):
        idea_dict = idea.dict()
    else:
        idea_dict = idea.__dict__
    # Serialize datetime objects correctly before dumping to JSON
    full_json = json.dumps(idea_dict, default=str)
    
    # Determine final status from gate trace
    status = "DFT"
    if hasattr(idea, 'gate_trace') and idea.gate_trace:
        status = idea.gate_trace[-1].status # LAST gate determines final status
    elif hasattr(idea, 'abstain') and idea.abstain:
        status = "ABSTAIN"
    
    # Extract common fields safely (supporting both IdeaV1 and IdeaCardV1 fields)
    title = getattr(idea, 'title', 'Untitled')
    idea_type = getattr(idea, 'type', None) or getattr(idea, 'idea_type', 'other')
    if hasattr(idea_type, 'value'): idea_type = idea_type.value # Enum handling
    
    market = getattr(idea, 'market', None)
    if hasattr(market, 'value'): market = market.value
    else: market = "GLOBAL" # Default
    
    regime = getattr(idea, 'regime', None)
    if hasattr(regime, 'value'): regime = regime.value
    else: regime = "UNKNOWN"
    
    summary = getattr(idea, 'one_liner', None) or getattr(idea, 'summary', '')
    confidence = getattr(idea, 'confidence', 0.0) or 0.0
    created_at = getattr(idea, 'created_at', datetime.now())
    if isinstance(created_at, str): pass # assume iso
    else: created_at = created_at.isoformat()

    # Upsert Idea
    cur.execute("""
    INSERT INTO idea_cards (idea_id, run_id, created_at, title, idea_type, market, regime, confidence, status, summary, full_json)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ON CONFLICT(idea_id) DO UPDATE SET
        status=excluded.status,
        confidence=excluded.confidence,
        full_json=excluded.full_json,
        summary=excluded.summary
    """, (
        idea.idea_id, 
        run_id, 
        created_at,
        title,
        str(idea_type),
        str(market),
        str(regime),
        confidence,
        str(status),
        summary,
        full_json
    ))
    
    # Insert Gate Decisions (Clear old ones for this idea or append? Standard is append but for simplicity we might just log new ones. 
    # For constraints, let's just insert.)
    if hasattr(idea, 'gate_trace'):
        for gate in idea.gate_trace:
            gate_status = gate.status.value if hasattr(gate.status, 'value') else gate.status
            gate_ts = gate.timestamp.isoformat() if hasattr(gate.timestamp, 'isoformat') else str(gate.timestamp)
            
            cur.execute("""
            INSERT INTO gate_decisions (idea_id, gate_name, status, reason_codes, score_delta, timestamp)
            VALUES (?, ?, ?, ?, ?, ?)
            """, (
                idea.idea_id,
                gate.gate_name,
                gate_status,
                json.dumps(gate.reason_codes),
                gate.score_delta,
                gate_ts
            ))

    conn.commit()
    conn.close()

if __name__ == "__main__":
    # Self-test init
    logging.basicConfig(level=logging.INFO)
    init_vault()
