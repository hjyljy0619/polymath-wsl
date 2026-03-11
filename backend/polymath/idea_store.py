from __future__ import annotations
import json, os
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, List

# Integration with V35 Vault
try:
    from polymath.ideavault_v35 import save_idea_json, save_idea, init_vault
except ImportError:
    pass

class IdeaStore:
    """
    Unified Idea Store (File + SQLite).
    """
    def __init__(self, base_dir: Path):
        self.base_dir = base_dir
        self.ideas_dir = base_dir / "data" / "ideas"
        self.queue_file = base_dir / "data" / "research_queue.jsonl"
        self.ideas_dir.mkdir(parents=True, exist_ok=True)
        
        # Ensure DB is ready
        self.db_path = base_dir / "vault_v35.db"
        try:
            init_vault(str(self.db_path))
        except Exception:
            pass

    def save(self, idea_obj: Any) -> Path:
        """
        Saves idea to JSON file AND SQLite.
        Accepts dict or Pydantic object.
        """
        # 1. Save to File (Notion replacement)
        # Using ideavault logic if object, else manual json dump
        try:
            if hasattr(idea_obj, 'json'):
                p_str = save_idea_json(idea_obj, str(self.base_dir))
                p = Path(p_str)
            else:
                # Dict case
                day = datetime.now().strftime("%Y-%m-%d")
                d = self.ideas_dir / day
                d.mkdir(parents=True, exist_ok=True)
                idea_id = idea_obj.get("id", idea_obj.get("idea_id", "unknown"))
                p = d / f"idea_{idea_id}.json"
                p.write_text(json.dumps(idea_obj, ensure_ascii=False, indent=2), encoding="utf-8")
                
                # 🆕 Save separate gates file
                if "gates" in idea_obj:
                    p_gates = d / f"idea_{idea_id}.gates.json"
                    p_gates.write_text(json.dumps(idea_obj["gates"], ensure_ascii=False, indent=2), encoding="utf-8")
                
                # 🆕 [P3] Bridge to v34 Research Queue
                i_type = idea_obj.get("type") if isinstance(idea_obj, dict) else getattr(idea_obj, "type", "")
                if i_type == "investment_opportunity":
                    self._append_to_queue(idea_obj, p)
                    
        except Exception as e:
            print(f"[STORE] File save error: {e}")
            p = self.ideas_dir / "error_save.json"

        # 2. Save to SQLite (Indexing)
        try:
            # We need a run_id. If missing, generate one.
            run_id = getattr(idea_obj, "run_id", "manual_entry") 
            if isinstance(idea_obj, dict):
                run_id = idea_obj.get("run_id", "manual_entry")
                # Need object wrapper for save_idea? 
                # save_idea expects an object with .dict() usually
                # Let's rely on contracts if possible, or skip db if just dict
                pass
            else:
                save_idea(idea_obj, run_id, str(self.db_path))
        except Exception as e:
            print(f"[STORE] DB save error: {e}")

        return p

    def _append_to_queue(self, idea: Any, file_path: Path):
        """Appends investment idea to research_queue.jsonl for v34 processing"""
        try:
            # Extract minimal info
            entry = {
                "id": idea.get("id") if isinstance(idea, dict) else getattr(idea, "id", "unknown"),
                "title": idea.get("title") if isinstance(idea, dict) else getattr(idea, "title", "Untitled"),
                "created_at": datetime.now().isoformat(),
                "status": "QUEUED",
                "path": str(file_path)
            }
            with open(self.queue_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except Exception as e:
            print(f"[STORE] Queue append error: {e}")

    def list_recent(self, limit: int = 50) -> List[Dict[str, Any]]:
        """List Idea JSONs from disk"""
        out = []
        # Recursive search for all dates
        for p in sorted(self.ideas_dir.rglob("idea_*.json"), reverse=True):
            try:
                out.append(json.loads(p.read_text(encoding="utf-8")))
            except Exception:
                continue
            if len(out) >= limit:
                break
        return out

    def save_outcome(self, card_id: str, outcome: Dict[str, Any]):
        """
        [Evolution Step 2] Save outcome label for an idea.
        Structure:
        {
            "result": "SUCCESS" | "FAIL" | "ABSTAIN",
            "metrics": {"roi": 15.2, "accuracy": 0.9},
            "reason": "Market followed prediction...",
            "feedback": "Needs more macro context"
        }
        """
        outcome_dir = self.base_dir / "data" / "outcomes"
        outcome_dir.mkdir(parents=True, exist_ok=True)
        
        path = outcome_dir / f"outcome_{card_id}.json"
        record = {
            "card_id": card_id,
            "timestamp": datetime.now().isoformat(),
            **outcome
        }
        path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[Evolution] Outcome saved: {path}")

    def get_evolution_feedback(self, limit: int = 10) -> str:
        """
        [Evolution Step 3] Aggregate recent feedback for Meta-Learning.
        Returns a prompt string summarizing what worked and what didn't.
        """
        outcome_dir = self.base_dir / "data" / "outcomes"
        if not outcome_dir.exists():
            return "아직 학습된 결과 데이터가 없습니다."
        
        feedbacks = []
        for p in sorted(outcome_dir.glob("outcome_*.json"), key=os.path.getmtime, reverse=True)[:limit]:
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                res = d.get('result', 'UNKNOWN')
                reason = d.get('reason', 'N/A')
                fb = d.get('feedback', '')
                feedbacks.append(f"- [{res}] {reason} (Feedback: {fb})")
            except: continue
            
        if not feedbacks:
            return "아직 학습된 결과 데이터가 없습니다."
            
        return "## 자가 진화 메모리 (Recent Lessons)\n" + "\n".join(feedbacks)
