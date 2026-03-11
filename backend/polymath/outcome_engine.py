# -*- coding: utf-8 -*-
"""
Polymath Outcome Engine
=======================
Handles the scheduling of idea evaluations (14, 28, 84 days) 
and resolving their final performance (WIN/LOSS/MIXED).
"""
import datetime
from typing import List, Dict, Optional
from polymath.vault_db import vault

class OutcomeEngine:
    def __init__(self):
        self.db = vault

    def schedule_evaluations(self, idea_id: str):
        """
        Schedules Evaluation milestones for a given idea.
        Standard: 14 days (2w), 28 days (4w), 84 days (12w).
        """
        now = datetime.datetime.now()
        intervals = [14, 28, 84]
        
        for days in intervals:
            target_date = (now + datetime.timedelta(days=days)).strftime('%Y-%m-%d')
            try:
                with self.db._get_conn() as conn:
                    conn.execute("""
                        INSERT INTO outcomes (idea_id, status, target_date, eval_period, timestamp) 
                        VALUES (?, ?, ?, ?, ?)
                    """, (idea_id, 'PENDING', target_date, days, now.isoformat()))
                print(f"[OutcomeEngine] Scheduled {days}d eval for {idea_id} on {target_date}")
            except Exception as e:
                print(f"[OutcomeEngine] Scheduling error: {e}")

    def get_pending_evaluations(self) -> List[Dict]:
        """Returns all ideas that are due for evaluation (target_date <= today)."""
        today = datetime.datetime.now().strftime('%Y-%m-%d')
        with self.db._get_conn() as conn:
            conn.row_factory = self.db._get_conn().row_factory # Use Row factory if available
            # Simplified row retrieval
            cursor = conn.execute("""
                SELECT o.*, i.title 
                FROM outcomes o 
                JOIN ideas i ON o.idea_id = i.id
                WHERE o.status = 'PENDING' AND o.target_date <= ?
                ORDER BY o.target_date ASC
            """, (today,))
            
            # Convert sqlite3.Row to dict
            results = []
            for row in cursor.fetchall():
                d = dict(zip([col[0] for col in cursor.description], row))
                results.append(d)
        return results

    def resolve_outcome(self, outcome_id: int, result: str, reason: str, metrics: Optional[Dict] = None):
        """
        Resolves a pending evaluation.
        result types: 'WIN', 'LOSS', 'MIXED', 'INVALID'
        """
        import json
        metrics_str = json.dumps(metrics or {}, ensure_ascii=False)
        now = datetime.datetime.now().isoformat()
        
        with self.db._get_conn() as conn:
            conn.execute("""
                UPDATE outcomes 
                SET status = 'RESOLVED', result = ?, reason = ?, timestamp = ?, metrics_json = ?
                WHERE id = ?
            """, (result, reason, now, metrics_str, outcome_id))
        print(f"[OutcomeEngine] Resolved outcome {outcome_id} as {result}")

# Singleton
outcome_engine = OutcomeEngine()
