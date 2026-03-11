"""
통합 수정 검증: 외부 히스토리와 Thought Signature 처리
"""
import sys
from pathlib import Path

# Polymath 백엔드 경로 추가
backend_path = Path("c:/Polymath/backend/polymath").resolve()
sys.path.append(str(backend_path))

try:
    from cloud_oracle import CloudOracle
    
    print("=" * 60)
    print("🔧 Integrated Chat Verification (External History)")
    print("=" * 60)
    
    oracle = CloudOracle()
    if not oracle.is_available():
        print("❌ API Key missing. Skipping test.")
        sys.exit(0)
        
    print(f"[1] Oracle Initialized (Model: {oracle.model_name})")
    
    # 시나리오: ChatAgent처럼 외부에서 히스토리를 관리하며 전달
    print("\n[2] Simulating ChatAgent - Full History Passed")
    
    # Turn 1
    messages_t1 = [
        {"role": "user", "content": "내 비밀번호는 'Poly999'야. 기억해."}
    ]
    response1 = oracle.chat(messages_t1)
    print(f"   Turn 1 AI: {response1[:80]}...")
    
    # Turn 2: 외부에서 히스토리를 누적해서 전달 (ChatAgent 방식)
    messages_t2 = [
        {"role": "user", "content": "내 비밀번호는 'Poly999'야. 기억해."},
        {"role": "assistant", "content": response1},
        {"role": "user", "content": "내가 말한 비밀번호가 뭐야?"}
    ]
    response2 = oracle.chat(messages_t2)
    print(f"   Turn 2 AI: {response2[:80]}...")
    
    if "Poly999" in response2 or "999" in response2:
        print("   ✅ Context from external history preserved!")
    else:
        print(f"   ⚠️ Check needed: {response2}")

    print("\n" + "=" * 60)
    print("Integrated Verification Complete.")
    print("=" * 60)

except ImportError as e:
    print(f"❌ Setup Error: {e}")
