import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

# Add backend path
backend_path = Path(__file__).parent.parent
sys.path.append(str(backend_path))

from polymath.maestro import Maestro
from polymath.file_reader import FileReader

class TestCoTAndChunking(unittest.TestCase):
    def setUp(self):
        self.maestro = Maestro()
        # Mock Oracle to avoid actual calls
        self.maestro.local_oracle.complete = MagicMock(return_value="[논리적 추론]\nMock reasoning.\n[최종 답변]\nMock answer.")
        self.maestro.local_oracle.generate = MagicMock(return_value="[논리적 추론]\nMock reasoning.\n[최종 답변]\nMock answer.")
        
    def test_cot_prompt_injection(self):
        """Test if CoT instruction is in the system prompt"""
        prompt = self.maestro._build_system_prompt(depth_mode="quick")
        self.assertIn("[논리적 추론]", prompt)
        self.assertIn("[최종 답변]", prompt)
        self.assertIn("사고의 사슬", prompt)
        print("[PASS] CoT Prompt Injection verified.")

    def test_chunking_logic(self):
        """Test automatic chunking for large files"""
        # Create dummy large file
        dummy_path = Path("tests/dummy_large.txt")
        with open(dummy_path, "w", encoding="utf-8") as f:
            for i in range(2500):
                f.write(f"Line {i}: This is a dummy line for testing chunking.\n")
        
        try:
            # Mock FileReader to trigger "Size too large" simulation
            # We actually want to test the REAL logic in maestro calling real file_reader
            # So we just rely on MAX_FILE_SIZE.
            # But wait, MAX_FILE_SIZE is 2MB, and our dummy is small (2500 lines ~ 100KB).
            # We can temporarily patch MAX_FILE_SIZE or create a huge file.
            # Patching is safer/faster.
            
            with patch.object(FileReader, 'MAX_FILE_SIZE', 1000): # 1KB limit
                # Maestro has its own instance of FileReader, we need to patch class or instance
                self.maestro.file_reader.MAX_FILE_SIZE = 1000 
                
                # Mock read_file to behave like 'read_file' fails with size error
                # Actually, the real read_file checks os.path.getsize vs MAX_FILE_SIZE.
                # So setting the constant on self.maestro.file_reader is enough.
                
                # Input that triggers file reading logic
                user_input = f"이 파일 분석해줘: {dummy_path.absolute()}"
                
                # We need to capture the effect. 
                # Since we don't want to run full process with network, let's step into the logic manually
                # or mock the necessary parts. 
                # Let's run a simplified check:
                
                # 1. read_file call
                success, result = self.maestro.file_reader.read_file(str(dummy_path))
                if not success:
                    print(f"DEBUG: read_file failed as expected with message: {result}")
                self.assertFalse(success)
                self.assertIn("파일이 너무 큽니다", result)
                
                # 2. chunk call
                success, content, total = self.maestro.file_reader.read_file_chunk(str(dummy_path), 0, 10)
                if not success:
                    print(f"DEBUG: read_file_chunk failed with message: {content}")
                self.assertTrue(success)
                self.assertEqual(total, 2500)
                self.assertTrue(content.startswith("Line 0"))
                
                print("[PASS] Chunking Logic verified.")
                
        finally:
            if dummy_path.exists():
                dummy_path.unlink()

if __name__ == "__main__":
    unittest.main()
