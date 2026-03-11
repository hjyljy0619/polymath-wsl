from datetime import datetime
from typing import List, Dict, Optional
import os
import re
from pathlib import Path

# Placeholder for real Vector DB (Chroma/FAISS)
# For V35 Local, we focus on robust JSON/Constraint retrieval first.
try:
    from polymath.conversation_memory import ConversationMemory
    from polymath.memory_palace import MemoryPalace
except ImportError:
    pass

class MemoryManagerV35:
    """
    V35 Memory Manager
    Strategy: "Recent Context (Short) + Relevant Facts (Long) + Profile (User)"
    """
    def __init__(self, project_root: Path):
        self.project_root = project_root
        self.short_term = ConversationMemory(storage_path=project_root / "vault" / "conversations")
        self.long_term = MemoryPalace(storage_path=project_root / "vault" / "memory")

    def retrieve_context(self, query: str, top_k: int = 5) -> Dict[str, str]:
        """
        Retrieves formatted context blocks for the LLM.
        
        Args:
            query (str): User's current message
            top_k (int): Number of long-term items to retrieve
            
        Returns:
            Dict: {
                "profile": "User Name, Likes...",
                "short_term": "Recent Q&A...",
                "long_term": "Related Facts...",
                "system_instruction": "Strict instruction to use this memory"
            }
        """
        # 1. User Profile (Always On)
        profile_str = self.long_term.get_profile_context()
        
        # 2. Short Term (Recent 5 turns)
        # Fixes "What did I just say?"
        short_context = self.short_term.get_context(n_recent=5)
        
        # 3. Long Term (Semantic/Keyword Search)
        # Fixes "Contextual Hallucination"
        long_context = ""
        if self.long_term.is_available():
            long_context = self.long_term.get_relevant_context(query, max_results=top_k)
            
        return {
            "profile": profile_str,
            "short_term": short_context,
            "long_term": long_context,
            "combined": f"{profile_str}\n\n{short_context}\n\n[관련 기억]\n{long_context}"
        }

    def add_interaction(self, user_msg: str, ai_msg: str):
        """Saves the interaction to both memories"""
        self.short_term.add_turn(user_msg, ai_msg)
        self.long_term.add_dialogue(user_msg, ai_msg)
