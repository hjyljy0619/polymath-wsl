import sys
import traceback
import os
import io

# Force UTF-8 and line buffering on Windows
if sys.platform.startswith("win"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace', line_buffering=True)
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace', line_buffering=True)

# .env 파일에서 환경 변수 로드 (API 키 보안)
try:
    from dotenv import load_dotenv
    env_path = os.path.join(os.path.dirname(__file__), ".env")
    load_dotenv(dotenv_path=env_path, override=False)
    print(f"[OK] .env loaded: {env_path}")
except ImportError:
    print("[WARN] python-dotenv not installed")

# 로그 파일 설정
def log_exception(exc_type, exc_value, exc_traceback):
    log_path = os.path.join(os.getcwd(), "backend_startup_error.log")
    with open(log_path, "w") as f:
        f.write(f"CWD: {os.getcwd()}\n")
        f.write(f"Path: {sys.path}\n")
        traceback.print_exception(exc_type, exc_value, exc_traceback, file=f)

# sys.excepthook = log_exception

try:
    import uvicorn
    from main import app

    if __name__ == "__main__":
        port = int(os.getenv("POLYMATH_PORT", "8000"))
        # Expose to Windows browser when running from WSL (override via POLYMATH_HOST if needed).
        host = str(os.getenv("POLYMATH_HOST", "0.0.0.0")).strip() or "0.0.0.0"
        uvicorn.run(app, host=host, port=port, log_level="info")
except Exception:
    traceback.print_exc()
    sys.exit(1)
