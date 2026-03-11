import sys
import os
from pathlib import Path

sys.path.append(os.getcwd())

try:
    from polymath.maestro import Maestro
    
    print("Initializing Maestro...")
    m = Maestro()
    
    print("\n[TEST] Generating Emergent Ideas (Simulating '오늘 창발 아이디어 만들어줘')...")
    # Using specific intent keyword to trigger the pipeline directly if possible, 
    # but Maestro.process handles natural language.
    response = m.process("오늘 창발 아이디어 만들어줘 (v27 Test)")
    
    with open("generated_cards_v27.md", "w", encoding="utf-8") as f:
        f.write(response)
    print("Saved full response to generated_cards_v27.md")
    
    print("\n" + "="*60)
    print("RESPONSE SNAPSHOT")
    print("="*60)
    print(response[:500] + "...") # Print first 500 chars
    
    # Checks
    print("\n" + "="*60)
    print("VERIFICATION CHECKS")
    
    failures = []
    
    # 1. Ticker Removal
    if "[TICKER_REMOVED]" in response:
        failures.append("❌ [TICKER_REMOVED] still present.")
    else:
        print("✅ No '[TICKER_REMOVED]' found.")
        
    # 2. Diversity (Check for specific headers or keywords)
    if "GLOBAL" in response and "MACRO" in response:
         print("✅ Macro Card detected.")
    else:
         failures.append("❌ Macro Card not detected.")
         
    if "초학문" in response or "CROSS_DOMAIN" in response:
        print("✅ Insight/Cross-Domain Card detected.")
    else:
        failures.append("❌ Insight Card warning (might be named differently).")

    # 3. V34 Section
    if "🔗 v34 연계" in response:
        print("✅ v34 Linkage Section found.")
    else:
        failures.append("❌ v34 Linkage Section missing.")
        
    if failures:
        print("\n".join(failures))
        print("\n❌ Verification FAILED.")
    else:
        print("\n🎉 Verification SUCCESS: v27 features active.")

except Exception as e:
    print(f"\n❌ execution error: {e}")
    import traceback
    traceback.print_exc()
