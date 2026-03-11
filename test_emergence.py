import sys
import os
sys.path.append(os.path.join(os.getcwd(), "backend"))

from polymath.maestro import Maestro
from dotenv import load_dotenv

load_dotenv(os.path.join(os.getcwd(), "backend", ".env"))

from pathlib import Path

def test():
    m = Maestro(project_root=Path(os.getcwd()) / "backend")
    if not m.cloud_oracle or not m.cloud_oracle.is_available():
        print("WARN: Cloud Oracle not available, might fail or fallback.")
        
    print("Sending request...")
    response = m.process("오늘 창발적인 내용 뭐야?")
    
    print("\n=== RESPONSE START ===")
    print(response)
    print("=== RESPONSE END ===")

if __name__ == "__main__":
    test()
