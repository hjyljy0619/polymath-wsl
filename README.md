# Polymath Pro — Linux/WSL Web Run + Windows Desktop Installer

## Core Logic Intent (Must Keep)
- Before changing logic/model/routing, read `CORE_INTENT.md`.
- This file defines the non-negotiable product goal:
  - Smart-lens matching over daily information + multidisciplinary memory + historical patterns
  - v34 and emergence linkage
  - evidence-based concrete stock ideas even when v34 has no picks (no forced mapping)
  - daily learning/evolution loop
- Project-local agent rules are in `AGENTS.md`.

## What “설치형 완성” means
- You build an **installer** (`.msi` / `setup.exe`)
- After installation, users run **Polymath Pro** from an icon
- No need to run `uvicorn`, `npm`, or activate venv manually
- The **backend starts automatically** as a sidecar process when the app opens

---

## Structure
- `frontend/`  Next.js UI (Chat + Insights)
- `backend/`   FastAPI + Polymath core
- `desktop/`   Tauri desktop shell (native window)
- `desktop/src-tauri/bin/`  Sidecar binaries live here (built by PyInstaller)

## Operating mode
- Primary worktree: `/home/hjyljy0619/polymath_wsl`
- Windows desktop launch bridge: `C:\Polymath`
- Detailed runtime ownership and remaining Windows-only files: `WSL_WORKTREE_NOTE.md`

---

## Linux/WSL quick start
### Recommended working directory
- Use a Linux filesystem path such as `/home/<user>/polymath`
- Avoid running from `/mnt/c/...` when installing Linux/WSL Python or Node dependencies

### 1. Create backend venv
```bash
cd /home/<user>/polymath/backend
python3 -m venv .venv
source .venv/bin/activate
```

### 2. Install backend dependencies
```bash
cd /home/<user>/polymath/backend
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. Install frontend dependencies
```bash
cd /home/<user>/polymath/frontend
npm install
```

If `frontend/node_modules` came from Windows, remove it first:
```bash
cd /home/<user>/polymath/frontend
rm -rf node_modules
npm install
```

### 4. Prepare environment file
```bash
cd /home/<user>/polymath/backend
cp .env.example .env
```

Minimum expectation:
- leave cloud API keys blank if using local fallback
- keep `POLYMATH_PORT=8000` unless you intentionally change the backend port
- set `POLYMATH_PYCARET_PYTHON` only if you actually use a separate PyCaret runtime

### 5. Run the project
Terminal 1:
```bash
cd /home/<user>/polymath
./run_backend.sh
```

Terminal 2:
```bash
cd /home/<user>/polymath
./run_web_ui.sh
```

### 6. Optional validation
Backend syntax check:
```bash
cd /home/<user>/polymath/backend
./.venv/bin/python -m py_compile main.py sidecar_entry.py
```

Frontend production build:
```bash
cd /home/<user>/polymath/frontend
npm run build
```

## Dev run (Linux/WSL-first)
- Backend: `./run_backend.sh`
- Web UI: `./run_web_ui.sh`

This starts:
- backend via `sidecar_entry.py`
- Next dev server on port `3000`
- browser-accessible web UI without Tauri

---

## Build installer (Windows-only)
Run:
- `build_installer_windows.bat`

It will:
1) Build backend sidecar exe using **PyInstaller**
2) Copy/rename it into `desktop/src-tauri/bin/` with the Tauri target-triple name
3) Export UI (`next export`) into `frontend/out`
4) Build Tauri installer

Output:
- `desktop/src-tauri/target/release/bundle/`

---

## Notes
### API keys (optional)
Copy `backend/.env.example` → `backend/.env` and set:
- `GEMINI_API_KEY`
- `GROQ_API_KEY`
- `DEEPSEEK_API_KEY`

If omitted, the system should use local fallbacks where configured.

### Backend writable storage
In production (installer), the backend uses:
- `%APPDATA%\\Polymath Pro\\polymath_pro\\`
for `dna/`, `data/runs/`, `data/datasets/`.

This is controlled by `POLYMATH_HOME`, set by the Tauri app on startup.
