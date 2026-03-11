import shutil
from pathlib import Path

def purge_memory():
    # Define paths
    backend_root = Path(__file__).parent.parent
    vault_path = backend_root / "vault"
    conversation_path = vault_path / "conversations"
    
    print(f"Targeting: {conversation_path}")
    
    if conversation_path.exists():
        try:
            # Delete all JSON files in conversations
            deleted_count = 0
            for file in conversation_path.glob("*.json"):
                file.unlink()
                deleted_count += 1
            print(f"[SUCCESS] Purged {deleted_count} conversation logs.")
        except Exception as e:
            print(f"[ERROR] Failed to purge conversations: {e}")
    else:
        print("[INFO] Conversation folder not found. Nothing to purge.")

    # Also clear debug logs to start fresh
    log_path = backend_root / "logs" / "debug_prompt.log"
    if log_path.exists():
        try:
            log_path.unlink()
            print("[SUCCESS] Cleared debug_prompt.log")
        except:
            pass

if __name__ == "__main__":
    purge_memory()
