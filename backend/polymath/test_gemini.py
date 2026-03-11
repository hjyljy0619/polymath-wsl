
import google.generativeai as genai
from pathlib import Path
import os
import sys

def test_gemini():
    log_file = open("test_result.txt", "w", encoding="utf-8")
    
    try:
        log_file.write("Step 1: Loading Key...\n")
        with open('google_api.txt', 'r', encoding='utf-8') as f:
            key = f.read().strip()
            log_file.write(f"Key loaded: {key[:5]}... (Len: {len(key)})\n")
            genai.configure(api_key=key)
            
        log_file.write("Step 2: Listing Models...\n")
        models = []
        try:
            for m in genai.list_models():
                if 'generateContent' in m.supported_generation_methods:
                    models.append(m.name)
            log_file.write(f"Found {len(models)} models: {models}\n")
        except Exception as e:
            log_file.write(f"List models failed (might be normal if permissions restriction): {e}\n")

        log_file.write("Step 3: Generating Content...\n")
        model = genai.GenerativeModel('gemini-flash-latest')
        response = model.generate_content("Hello")
        
        log_file.write("Response Object Type: " + str(type(response)) + "\n")
        log_file.write(f"Response Text: {response.text}\n")
        log_file.write("[SUCCESS] Test Passed.\n")
        
    except Exception as e:
        log_file.write(f"\n[FAILURE] Error details: {str(e)}\n")
        import traceback
        log_file.write(traceback.format_exc())
    finally:
        log_file.close()

if __name__ == "__main__":
    test_gemini()
