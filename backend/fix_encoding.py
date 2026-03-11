
import os

path = r'polymath\super_screener_v34_pro.py'
try:
    with open(path, 'rb') as f:
        data = f.read()
    
    # Try common encodings
    for enc in ['utf-16', 'utf-16-le', 'utf-8', 'latin-1']:
        try:
            content = data.decode(enc)
            print(f"Decoded with {enc}")
            with open(path, 'w', encoding='utf-8') as f:
                f.write(content)
            print("Successfully written as UTF-8")
            break
        except Exception as e:
            continue
except Exception as e:
    print(f"Failed: {e}")
