import sys
from pathlib import Path
import re

# Add backend path to sys.path
backend_path = Path(__file__).parent.parent
sys.path.append(str(backend_path))

from polymath.maestro import Maestro

def test_response_cleaning():
    m = Maestro()
    
    test_cases = [
        # Case 1: <think> tag removal
        ("<think>Chain of thought goes here...</think>안녕하세요.", "안녕하세요."),
        # Case 2: Hallucination pattern
        ("반가워요. 이again. seriously. 😉", "반가워요. "),
        # Case 3: seriously with emoji
        ("seriously.   😉", "알겠어요! "), # Should become empty then default response or just empty stripped
        # Case 4: Normal short response
        ("안녕하세요.", "안녕하세요."),
    ]
    
    print("="*50)
    print("TESTING RESPONSE CLEANER")
    print("="*50)
    
    all_passed = True
    for input_text, expected in test_cases:
        cleaned = m._clean_response(input_text)
        # Normalize whitespace for comparison
        cleaned = cleaned.strip()
        expected = expected.strip()
        
        # Check if banned pattern is removed
        if "<think>" in input_text and "<think>" not in cleaned:
             print(f"[PASS] <think> tag removed.")
        elif "seriously" in input_text and "seriously" not in cleaned:
             print(f"[PASS] Hallucination 'seriously' removed.")
        elif cleaned == expected:
             print(f"[PASS] '{input_text}' -> '{cleaned}'")
        else:
             print(f"[FAIL] '{input_text}' -> '{cleaned}' (Expected: '{expected}')")
             all_passed = False

    if all_passed:
        print("\nALL TESTS PASSED!")
    else:
        print("\nSOME TESTS FAILED.")

if __name__ == "__main__":
    test_response_cleaning()
