
import json
import sys
import builtins

# Capture original print immediately
original_print = builtins.print

def safe_print(*args, **kwargs):
    """
    Robust print function that Proactively strips unencodable characters on Windows.
    Solves 'UnicodeEncodeError' and Console Crashes caused by Emojis.
    """
    if sys.platform.startswith('win'):
        try:
            # Proactive Sanitization
            clean_args = []
            encoding = sys.stdout.encoding or 'utf-8' # Default to utf-8 if None
            
            for arg in args:
                if isinstance(arg, str):
                    # Strategy: Encode to console encoding replacing errors, then decode back.
                    # This turns 🚀 into ? or removes it depending on strategy.
                    # 'replace' gives '?', 'ignore' removes it. 'replace' is better context.
                    clean_s = arg.encode(encoding, errors='replace').decode(encoding)
                    clean_args.append(clean_s)
                else:
                    clean_args.append(arg)
            
            original_print(*clean_args, **kwargs)
            return
        except:
            # If proactive fails (rare), fall back to ultra-safe ascii
            pass

    # Non-Windows or Fallback
    try:
        original_print(*args, **kwargs)
    except:
        # Ultimate fallback
        try:
            clean = [str(a).encode('ascii', 'replace').decode('ascii') for a in args]
            original_print(*clean, **kwargs)
        except:
            pass

def apply_safe_print():
    """
    Apply monkey patch to builtins.print and force UTF-8 streams if possible.
    """
    if sys.platform.startswith('win'):
        # 1. Try to Force UTF-8 Stream (Best Case)
        try:
            sys.stdout.reconfigure(encoding='utf-8')
            sys.stderr.reconfigure(encoding='utf-8')
        except:
            pass
            
        # 2. Monkey Patch print (Safety Net)
        builtins.print = safe_print

def strict_json_check(ordered_pairs):
    """
    Duplicate key check for JSON loading.
    """
    d = {}
    for k, v in ordered_pairs:
        if k in d:
            raise ValueError(f"Duplicate key detected in Config: {k}")
        d[k] = v
    return d

def load_config_strict(path):
    with open(path, "r", encoding='utf-8') as f: 
        return json.load(f, object_pairs_hook=strict_json_check)
