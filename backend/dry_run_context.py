
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from api.rag import build_context_pack
import datetime

def dry_run():
    query = "오늘의 뉴스 요약해줘"
    print(f"--- Dry Run Test ({datetime.datetime.now()}) ---")
    
    # 1. RAG Pack 생성 (수정된 budget_tokens=3000 적용 확인)
    pack = build_context_pack(query, paths=["./"], budget_tokens=3000)
    packed_text = pack.get("packed_text", "")
    
    print(f"Packed Text Chars: {len(packed_text)}")
    token_est = len(packed_text) // 4
    print(f"Estimated Tokens (including news): ~{token_est}")
    
    # 2. 안전성 검증
    # LM Studio Limit은 4096. 시스템 프롬프트(~500) + 컨텍스트가 4000 미만이어야 함.
    safe_limit = 3500
    if token_est < safe_limit:
        print(f"✅ Success: Estimated tokens ({token_est}) is within safe limit ({safe_limit}).")
    else:
        print(f"❌ Warning: Estimated tokens ({token_est}) might exceed safe limit!")

if __name__ == "__main__":
    dry_run()
