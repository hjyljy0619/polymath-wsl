import sys
print("1. Start", flush=True)
try:
    import os
    print("2. Imported os", flush=True)
    import dotenv
    print("3. Imported dotenv", flush=True)
    import fastapi
    print("4. Imported fastapi", flush=True)
    import pandas
    print("5. Imported pandas", flush=True)
    import polymath.maestro
    print("6. Imported Maestro", flush=True)
except Exception as e:
    print(f"ERROR: {e}", flush=True)
print("done", flush=True)
