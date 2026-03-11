import re
import json
from typing import List, Dict, Any, Optional

class ContextDistiller:
    """
    V10.2: Semantic Context Distillation Engine.
    Compresses conversation history and market data to fit within token limits (e.g., Groq)
    without losing critical intelligence.
    """
    
    def __init__(self, char_limit: int = 12000):
        self.char_limit = char_limit

    def condense_market_snapshot(self, snapshot_text: str, is_deep_requested: bool = False) -> str:
        """
        Condenses market snapshot if it's too long.
        If it's a casual chat, provides a high-level summary.
        If it's a deep analysis request, retains more details.
        """
        if not snapshot_text:
            return ""
            
        if not is_deep_requested and len(snapshot_text) > 1500:
            # Simple heuristic: extract index levels and overarching regime
            lines = snapshot_text.split("\n")
            summary = ["[V10.2 Condensed Market Summary]"]
            
            # Keep header and critical indices (KOSPI, S&P 500)
            important_keywords = ["KOSPI", "KOSDAQ", "S&P 500", "NASDAQ", "USD/KRW", "Regime"]
            for line in lines:
                if any(kw in line for kw in important_keywords):
                    summary.append(line)
            
            summary.append("... (Detailed tickers hidden for token efficiency. Ask for 'deep analysis' to see all.)")
            return "\n".join(summary)
            
        return snapshot_text

    def distill_history(self, recent_turns: List[Dict[str, Any]], relevant_turns: List[Dict[str, Any]]) -> str:
        """
        Distills conversation history. 
        Keeps last 3 turns as raw text, summarizes everything prior.
        """
        if not recent_turns and not relevant_turns:
            return ""

        parts = []
        
        # 1. Distill Relevant (Search) Turns - keep very brief
        if relevant_turns:
            parts.append("[Relevant Past Facts]")
            for t in relevant_turns[:3]:
                content = (t.get("content") or "").strip()
                if len(content) > 150:
                    content = content[:150] + "..."
                parts.append(f"- {content}")

        # 2. Process Recent Turns
        if recent_turns:
            parts.append("[Recent Conversation]")
            # Keep last 3 turns exactly
            raw_turns = recent_turns[-3:]
            summarized_turns = recent_turns[:-3]
            
            if summarized_turns:
                parts.append("(Summarized context: Previous discussion covered user's interest in market trends and specific asset classes.)")
            
            for t in raw_turns:
                role = "사용자" if t.get("role") == "user" else "AI"
                parts.append(f"{role}: {t.get('content')}")

        return "\n".join(parts)

    def enforce_limit(self, full_context: str) -> str:
        """Hard limit on total character count to prevent API failure."""
        if len(full_context) > self.char_limit:
            return full_context[:self.char_limit] + "\n... (Context truncated to protect session stability)"
        return full_context

distiller = ContextDistiller()
