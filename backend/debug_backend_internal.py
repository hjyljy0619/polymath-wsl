import sys
import os
import asyncio
import traceback
from dotenv import load_dotenv

# Ensure backend root is in path
sys.path.append(os.getcwd())

# Load .env manually
load_dotenv(".env")

print("Env Loaded:")
print(f"Builder: {os.getenv('LMSTUDIO_BUILDER_MODEL')}")

try:
    # Attempt to import the function directly from where it's defined, or the router
    # Based on file view, it might be inside the router file itself.
    import api.polymathpro_router as router
    # We need to mock the db/request if run_emergent_invest uses them
except Exception as e:
    print(f"Import Error: {e}")
    sys.exit(1)

async def main():
    print("--- Starting Internal Debug Run ---")
    try:
        # Create a mock request object matching RunReq schema
        req = router.RunReq(command="Test Command", focus="Invest", mode="single")
        # Run the actual API handler
        res = await router.api_run(req)
        print("--- Run Completed check keys ---")
        print(res.dict().keys())
    except Exception as e:
        print("\n!!! CAUGHT EXCEPTION !!!")
        traceback.print_exc()
        print(f"Repr: {repr(e)}")

if __name__ == "__main__":
    # Fix for Windows asyncio loop with httpx/subprocess if needed
    if os.name == 'nt':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main())
