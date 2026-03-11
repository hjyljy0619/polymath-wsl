# -*- coding: utf-8 -*-
"""
Polymath Novelty Gate
=====================
Detects repetitive ideas to ensure the system consistently explores new territory.
Uses SHA256 signatures and (optional) semantic similarity checks.
"""
import hashlib
import datetime
from typing import Tuple, List, Optional
from polymath.vault_db import vault

class NoveltyGate:
    def __init__(self):
        self.db = vault

    def calculate_signature(self, title: str, thesis: str) -> str:
        """Calculates a normalized SHA256 signature for the idea."""
        # Normalize: lower case and strip whitespace
        combined = f"{title.lower().strip()}|{thesis.lower().strip()}"
        return hashlib.sha256(combined.encode('utf-8')).hexdigest()

    def check_novelty(self, idea_id: str, title: str, thesis: str) -> Tuple[bool, str]:
        """
        Checks if the idea is a duplicate of a previously generated one.
        Returns: (Passed, Reason)
        """
        sig = self.calculate_signature(title, thesis)
        
        with self.db._get_conn() as conn:
            # Check for exact signature match
            existing = conn.execute(
                "SELECT idea_id FROM idea_signatures WHERE signature = ?", 
                (sig,)
            ).fetchone()
            
            if existing:
                return False, f"Duplicate detected (Matches Idea ID: {existing[0]})"
            
            # Simple keyword overlap check (Sub-optimal but effective for MVP)
            # In V6, this would use vector embeddings similarity.
            # For now, exact hash match is the Hard Gate.
            
        return True, "Passed"

    def register_signature(self, idea_id: str, title: str, thesis: str):
        """Registers the idea's signature to the archive."""
        sig = self.calculate_signature(title, thesis)
        now = datetime.datetime.now().isoformat()
        
        try:
            with self.db._get_conn() as conn:
                conn.execute(
                    "INSERT OR REPLACE INTO idea_signatures (idea_id, signature, created_at) VALUES (?, ?, ?)",
                    (idea_id, sig, now)
                )
            print(f"[NoveltyGate] Registered signature for {idea_id}")
        except Exception as e:
            print(f"[NoveltyGate] Registration error: {e}")

# Singleton
novelty_gate = NoveltyGate()
