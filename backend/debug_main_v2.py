
import os
import sys
import io

# Force unbuffered stdout
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', line_buffering=True)
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', line_buffering=True)

print("[DEBUG] 1. Imports Start", flush=True)

try:
    from fastapi import FastAPI
    from fastapi.middleware.cors import CORSMiddleware
    from contextlib import asynccontextmanager
    import uvicorn
    print("[DEBUG] 1-1. FastAPI Imported", flush=True)
except ImportError as e:
    print(f"[ERROR] FastAPI import failed: {e}")

try:
    from polymath.maestro import Maestro
    print("[DEBUG] 1-2. Maestro Imported", flush=True)
except Exception as e:
    print(f"[ERROR] Maestro import failed: {e}")

print("[DEBUG] 2. Init App", flush=True)
app = FastAPI()

print("[DEBUG] 3. Include Routers", flush=True)
try:
    # Minimal mock for routers
    from api.router import router as api_router
    app.include_router(api_router)
    print("[DEBUG] 3-1. API Router Included", flush=True)
except Exception as e:
    print(f"[ERROR] Router include failed: {e}")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

print("[DEBUG] 4. Init Maestro Instance...", flush=True)
try:
    maestro = Maestro(project_root=BASE_DIR)
    print("[DEBUG] 4-1. Maestro Ready", flush=True)
except Exception as e:
    print(f"[ERROR] Maestro init failed: {e}")

print("[DEBUG] 5. Init Scheduler...", flush=True)
try:
    from polymath.daily_scheduler import init_scheduler
    print("[DEBUG] 5-1. Imported Scheduler", flush=True)
    scheduler = init_scheduler(maestro)
    print("[DEBUG] 5-2. Scheduler Started", flush=True)
except Exception as e:
    print(f"[ERROR] Scheduler failed: {e}")

print("[DEBUG] 6. Import Vault...", flush=True)
try:
    from polymath.vault_db import vault
    print("[DEBUG] 6-1. Vault Imported", flush=True)
except Exception as e:
    print(f"[ERROR] Vault failed: {e}")

print("[DEBUG] 7. Starting Uvicorn...", flush=True)
if __name__ == "__main__":
    try:
        uvicorn.run(app, host="0.0.0.0", port=8000)
    except Exception as e:
        print(f"[ERROR] Uvicorn failed: {e}")
