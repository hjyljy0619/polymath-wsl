# WSL Worktree Note

## Primary worktree
- All Polymath logic edits, installs, tests, and runtime checks should be done in `/home/hjyljy0619/polymath_wsl`.
- Treat `/home/hjyljy0619/polymath_wsl` as the only code worktree for backend, frontend, venv, and `node_modules`.
- Recommended run path:
  - `cd /home/hjyljy0619/polymath_wsl && ./run_backend.sh`
  - `cd /home/hjyljy0619/polymath_wsl && ./run_web_ui.sh`

## Windows bridge only
- `C:\Polymath` is not the main code worktree.
- Its current role is only to bridge the Windows desktop shortcut into WSL.
- Active bridge files:
  - `C:\Polymath\PolymathPro.bat`
  - `C:\Polymath\launcher\PolymathPro.ps1`
- The Windows desktop shortcut `Polymath Pro.lnk` points to `C:\Polymath\PolymathPro.bat`, and that launcher starts the WSL runtime in `/home/hjyljy0619/polymath_wsl`.
- Do not use `C:\Polymath` for normal Polymath code edits unless a Windows launcher bridge change is intentionally needed.

## Remaining Windows-specific remnants
These files still contain Windows-only paths or workflows. They are not part of the active Linux/WSL web runtime, but they can cause confusion later.

### Bridge and helper launchers
- `launcher/StopPolymathPro.ps1`
- `launcher/CleanupPolymathPro.bat`
- `Open_VSCode_Windows_Mode.bat`
- `start_polymath_clean.ps1`

### Test and verification helpers with `c:/Polymath` hardcoding
- `backend/test_stateful_chat.py`
- `backend/test_integrated_chat.py`
- `backend/test_gemini_v3.py`
- `backend/verification_check.py`
- `backend/verify_screener_output.py`

## Current runtime truth
- Desktop launch is still entered from Windows, but runtime is pinned to WSL:
  - `C:\Polymath\launcher\PolymathPro.ps1`
  - `/home/hjyljy0619/polymath_wsl/launcher/PolymathPro.ps1`
- The launcher now starts:
  - `/home/hjyljy0619/polymath_wsl/run_backend.sh`
  - `/home/hjyljy0619/polymath_wsl/run_web_ui.sh`
- If `/home/hjyljy0619/polymath_wsl` is missing, the launcher should fail instead of silently falling back to `C:\Polymath`.
- The editor port popup for backend `8000` is disabled in this workspace via `.vscode/settings.json`.

## Quick checklist
- Code edits:
  - work only in `/home/hjyljy0619/polymath_wsl`
- Backend run:
  - `cd /home/hjyljy0619/polymath_wsl && ./run_backend.sh`
- Web UI run:
  - `cd /home/hjyljy0619/polymath_wsl && ./run_web_ui.sh`
- Desktop icon expectation:
  - `PolymathPro` opens browser/UI on Windows
  - backend and frontend code come from `/home/hjyljy0619/polymath_wsl`
- If latest code seems missing:
  - confirm you edited `/home/hjyljy0619/polymath_wsl`, not `C:\Polymath`
  - confirm `C:\Polymath\launcher\PolymathPro.ps1` was synced from the WSL repo copy
  - confirm ports `8000` and `3000` were restarted cleanly

## Working rule
- If the task is Polymath logic work, start in `/home/hjyljy0619/polymath_wsl`.
- If the task is ordinary office or Windows software work, stay in Windows.
- If the task is only about the desktop shortcut bridge, edit the minimal launcher files in `C:\Polymath`.
