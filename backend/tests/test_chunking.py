import sys
from pathlib import Path
import os

# Add backend path to sys.path
backend_path = Path(__file__).parent.parent
sys.path.append(str(backend_path))

from polymath.file_reader import FileReader

def test_chunking():
    reader = FileReader()
    
    # Create a dummy large file (30KB)
    large_file_path = Path("tests/dummy_large_file.txt")
    large_content = "Line content example\n" * 2000 # 2000 lines, approx 40KB
    large_file_path.write_text(large_content, encoding="utf-8")
    
    print("="*50)
    print("TESTING FILE CHUNKING")
    print("="*50)
    
    success, result = reader.read_file(str(large_file_path))
    
    if not success:
        print("[FAIL] Read failed")
    else:
        print(f"[INFO] Result length: {len(result)}")
        if "⚠️ [자동 요약 모드]" in result:
            print("[PASS] Automatic summarization triggered.")
            if "150줄만 읽었습니다" in result:
                print("[PASS] Line limit warning present.")
        else:
            print("[FAIL] Automatic summarization NOT triggered.")
            
    # Cleanup
    if large_file_path.exists():
        os.remove(large_file_path)

if __name__ == "__main__":
    test_chunking()
