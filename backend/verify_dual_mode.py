import requests
import time

def check_endpoint(name, url, model_id):
    print(f"--- Checking {name} ---")
    print(f"URL: {url}")
    print(f"Model: {model_id}")
    
    try:
        # 1. Check Root/Models endpoint
        try:
            r = requests.get(f"{url}/models", timeout=5)
            if r.status_code == 200:
                print(f"[OK] Connectivity confirmed. Available models found.")
                models = r.json()
                # print(models) # Too verbose
            else:
                print(f"[WARN] Connected but returned status {r.status_code}")
        except Exception as e:
            print(f"[FAIL] Creating connection failed: {e}")
            return False

        # 2. Check Generation (Simple ping)
        print(f"Sending test prompt to {model_id}...")
        start = time.time()
        payload = {
            "model": model_id,
            "messages": [{"role": "user", "content": "hi"}],
            "max_tokens": 10
        }
        res = requests.post(f"{url}/chat/completions", json=payload, timeout=30)
        dur = time.time() - start
        
        if res.status_code == 200:
            print(f"[SUCCESS] Response received in {dur:.2f}s")
            print(f"Output: {res.json()['choices'][0]['message']['content'].strip()}")
            return True
        else:
            print(f"[FAIL] API Error: {res.status_code} - {res.text}")
            return False
            
    except requests.exceptions.Timeout:
        print(f"[FAIL] Request Timed Out (30s) - Server is too busy or hanging")
        return False
    except Exception as e:
        print(f"[FAIL] Unexpected Error: {e}")
        return False

if __name__ == "__main__":
    print("=== Hybrid Mode Diagnostic Tool ===\n")
    
    # 1. LM Studio (Builder)
    print("\n1. Checking LM Studio (Builder/Learner)...")
    lm_ok = check_endpoint("LM Studio", "http://localhost:1234/v1", "qwen2.5-coder-32b-instruct")
    
    # 2. Ollama (Auditor)
    print("\n2. Checking Ollama (Auditor)...")
    ollama_ok = check_endpoint("Ollama", "http://localhost:11434/v1", "deepseek-r1:1.5b")
    
    print("\n=== Result Summary ===")
    print(f"LM Studio (Qwen): {'PASS' if lm_ok else 'FAIL'}")
    print(f"Ollama (DeepSeek): {'PASS' if ollama_ok else 'FAIL'}")
    
    if not lm_ok:
        print("-> Tip: Check if LM Studio 'Start Server' is ON and model name matches.")
    if not ollama_ok:
        print("-> Tip: Check if 'ollama run deepseek-r1:1.5b' terminal is open.")
