import sys
import os
from pathlib import Path

print("1. Start Debug 2", flush=True)

try:
    print("2. Importing LocalOracle...", flush=True)
    from polymath.local_oracle import LocalOracle
    print("   Imported.", flush=True)
    l = LocalOracle()
    print("   Initialized LocalOracle.", flush=True)
except Exception as e:
    print(f"   ERROR LocalOracle: {e}", flush=True)

try:
    print("3. Importing LMStudio...", flush=True)
    from polymath.lmstudio_oracle import create_builder_oracle
    print("   Imported.", flush=True)
    b = create_builder_oracle()
    print("   Initialized Builder.", flush=True)
except Exception as e:
    print(f"   ERROR LMStudio: {e}", flush=True)

try:
    print("4. Importing Maestro...", flush=True)
    from polymath.maestro import Maestro
    print("   Imported.", flush=True)
    # Mock project root to avoid path errors
    root = Path(os.getcwd()).parent
    m = Maestro(project_root=root)
    print("   Initialized Maestro.", flush=True)
except Exception as e:
    print(f"   ERROR Maestro: {e}", flush=True)

print("Done.", flush=True)
