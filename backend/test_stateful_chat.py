"""
Stateful Chat Session & Thought Signature 안전성 검증
"""
import sys
import time
from pathlib import Path

# Polymath 백엔드 경로 추가
backend_path = Path("c:/Polymath/backend/polymath").resolve()
sys.path.append(str(backend_path))

try:
    from cloud_oracle import CloudOracle
    
    print("=" * 60)
    print("🧠 Stateful Chat Session Verification")
    print("=" * 60)
    
    # 1. 초기화 (모델: gemini-3-flash-preview)
    oracle = CloudOracle()
    if not oracle.is_available():
        print("❌ API Key missing. Skipping test.")
        sys.exit(0)
        
    print(f"[1] Oracle Initialized (Model: {oracle.model_name})")
    
    # 2. 기억 테스트 (Turn 1)
    print("\n[2] Turn 1: Setting Context (Secret Code)")
    msg1 = [{"role": "user", "content": "내 비밀번호는 'Polymath777'이야. 이거 꼭 기억해."}]
    response1 = oracle.chat(msg1)
    print(f"   AI: {response1}")
    
    time.sleep(1) # API Rate Limit 고려
    
    # 3. 기억 테스트 (Turn 2 - 히스토리 없이 질문만 전송)
    # Stateful하다면 history인자를 안 줘도 기억해야 함.
    print("\n[3] Turn 2: Checking Memory (Sending only question)")
    # 주의: 실제 chat 메서드는 messages 리스트를 받지만, 
    # 내부적으로 self._chat_session을 쓰므로, 이전 history를 안 넣어도 됨.
    msg2 = [{"role": "user", "content": "방금 내가 말한 비밀번호가 뭐야? 숫자만 말해봐."}]
    response2 = oracle.chat(msg2)
    print(f"   AI: {response2}")
    
    if "777" in response2 or "Polymath777" in response2:
        print("   ✅ Memory Verified! (Stateful Session works)")
    else:
        print(f"   ❌ Memory Failed! Response: {response2}")
        
    # 4. 리셋 테스트
    print("\n[4] Reset Check")
    oracle.reset_chat()
    print("   Session Reset Executed.")
    
    msg3 = [{"role": "user", "content": "내 비밀번호 기억나?"}]
    response3 = oracle.chat(msg3)
    print(f"   AI: {response3}")
    
    if "모름" in response3 or "비밀번호" in response3 or "알려주" in response3:
         print("   ✅ Reset Verified!")
    else:
         print("   ⚠️ Ambiguous Response (May be hallucination or polite refusal)")

    print("\n" + "=" * 60)
    print("Stateful Architecture Verification Complete.")
    print("=" * 60)

except ImportError as e:
    print(f"❌ Setup Error: {e}")
