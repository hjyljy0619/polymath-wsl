import sys
import traceback
from pathlib import Path

# Add backend path
backend_path = Path(__file__).parent.parent
sys.path.append(str(backend_path))

from polymath.maestro import Maestro

def reproduce_emergent_error():
    print("Initializing Maestro...")
    try:
        m = Maestro()
        print("Maestro initialized.")
        
        # Force emergent analysis intent
        user_input = "오늘의 창발적인 내용은 뭐야?"
        print(f"Sending input: '{user_input}'")
        
        # We need to bypass process() intent classification to be sure, 
        # or we rely on the classifier. Let's try raw process first.
        # But wait, the error is inside process() handling. 
        # So running m.process() should trigger it if the classifier works.
        # If classifier fails, we can force intent by mocking classifier? 
        # No, let's just try the natural path first.
        
        response = m.process(user_input)
        print("\n=== RESPONSE ===")
        print(f"Outcome: {response}")
        
        # Check for success/failure after processing
        if "창발 아이디어 생성에 실패했습니다" in response or "Internal Error" in response:
            print("[FAIL] Still failing with generic error.")
            sys.exit(1)
        
        print("[PASS] Emergent Idea generated successfully!")
        sys.exit(0)
        
    except Exception:
        traceback.print_exc()
        sys.exit(1) # Exit with failure code if an exception occurs

if __name__ == "__main__":
    reproduce_emergent_error()
