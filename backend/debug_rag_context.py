
import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from api.rag import build_context_pack

def test_rag_context():
    query = "오늘의 주요 뉴스 요약해줘"
    print(f"Testing RAG context for query: '{query}'")
    
    try:
        pack = build_context_pack(query, paths=[])
        text = pack['packed_text']
        
        print("\n=== GENERATED CONTEXT PACK (START) ===")
        print(text[:1000]) # Print first 1000 chars
        print("=== GENERATED CONTEXT PACK (END) ===\n")
        
        if "News Collection Report" in text:
            print("[PASS] News Collection Report found.")
        else:
            print("[FAIL] News Collection Report MISSING.")
            
        if "CRITICAL: No valid news content available" in text:
            print("[PASS] CRITICAL warning found (Expect this if DB is empty/short).")
        elif "Valid Data Available" in text:
             print("[PASS] Valid Data found (Unexpected given previous DB state, but good if true).")
             
    except Exception as e:
        print(f"[ERROR] RAG Build Failed: {e}")

if __name__ == "__main__":
    test_rag_context()
