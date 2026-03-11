from typing import List, Dict, Any

# --- Configurable Thresholds ---
MIN_CLUSTERS = 6
MIN_IDEAS = 3
REQ_HEDGE = {"bonds", "gold", "silver", "copper", "cash"}
REQ_CH = {"growth", "inflation", "rates", "risk", "policy", "supply_chain", "fx", "liquidity"}

def validate(result: Dict[str, Any]) -> List[Dict[str, str]]:
    """
    Validates the emergence result schema and logical consistency.
    Returns a list of failure reasons (empty list = Pass).
    """
    failures = []
    
    # 1. Top Level Check
    if not isinstance(result, dict):
        return [{"path": "root", "reason": "result is not a dictionary"}]

    clusters = result.get("clusters", [])
    ideas = result.get("ideas", [])

    if not isinstance(clusters, list) or len(clusters) < MIN_CLUSTERS:
        failures.append({"path": "clusters", "reason": f"clusters < {MIN_CLUSTERS} (got {len(clusters) if isinstance(clusters, list) else 'type_error'})"})
    
    if not isinstance(ideas, list) or len(ideas) < MIN_IDEAS:
        failures.append({"path": "ideas", "reason": f"ideas < {MIN_IDEAS} (got {len(ideas) if isinstance(ideas, list) else 'type_error'})"})

    # Collect Valid Cluster IDs for Reference Check
    cids = set()
    if isinstance(clusters, list):
        cids = {c.get("id") for c in clusters if isinstance(c, dict) and c.get("id")}

    # 2. Idea Validity Check
    if isinstance(ideas, list):
        for i, idea in enumerate(ideas):
            p = f"ideas[{i}]"
            if not isinstance(idea, dict):
                failures.append({"path": p, "reason": "not object"})
                continue

            # (A) Lenses
            lens_combo = idea.get("lens_combo")
            if not lens_combo or not isinstance(lens_combo, list):
                failures.append({"path": f"{p}.lens_combo", "reason": "missing or invalid lens_combo"})
            
            # (B) Thesis
            if not idea.get("thesis"):
                failures.append({"path": f"{p}.thesis", "reason": "missing thesis"})

            # (C) Economic Channels
            ch = idea.get("economic_channels", [])
            if not isinstance(ch, list) or not ch:
                 failures.append({"path": f"{p}.economic_channels", "reason": "missing list"})
            elif not any(x in REQ_CH for x in ch):
                 failures.append({"path": f"{p}.economic_channels", "reason": f"must contain at least one of {REQ_CH}"})

            # (D) Cluster References (Evidence)
            nids = idea.get("news_cluster_ids", [])
            if not isinstance(nids, list) or len(nids) < 2:
                failures.append({"path": f"{p}.news_cluster_ids", "reason": "must combine >=2 clusters"})
            else:
                for cid in nids:
                    if cid not in cids:
                        failures.append({"path": f"{p}.news_cluster_ids", "reason": f"unknown cluster {cid}"})

            # (E) Asset Mapping (Execution Plan)
            mapping = idea.get("asset_mapping", [])
            if not isinstance(mapping, list) or len(mapping) == 0:
                failures.append({"path": f"{p}.asset_mapping", "reason": "missing"})
                continue

            hedge_ok = False
            for j, m in enumerate(mapping):
                mp = f"{p}.asset_mapping[{j}]"
                if not isinstance(m, dict):
                    failures.append({"path": mp, "reason": "not object"})
                    continue

                ac = str(m.get("asset_class", "")).lower()
                if ac in REQ_HEDGE:
                    hedge_ok = True
                
                tr = m.get("entry_triggers", [])
                iv = m.get("invalidators", [])
                
                if not isinstance(tr, list) or len(tr) < 2:
                    failures.append({"path": f"{mp}.entry_triggers", "reason": "must have >= 2 triggers (list)"})
                if not isinstance(iv, list) or len(iv) < 2:
                    failures.append({"path": f"{mp}.invalidators", "reason": "must have >= 2 invalidators (list)"})
                
                # Strict Type Check for Execution Plan
                exc = m.get("execution")
                if not exc or not isinstance(exc, str):
                     failures.append({"path": f"{mp}.execution", "reason": "missing execution plan (string)"})

            if not hedge_ok:
                failures.append({"path": f"{p}.asset_mapping", "reason": f"must include hedge asset ({REQ_HEDGE})"})
            
            # Additional Check: Past Anchor
            pa = idea.get("past_anchor")
            if not pa or not isinstance(pa, str):
                failures.append({"path": f"{p}.past_anchor", "reason": "missing past_anchor (string)"})

    return failures
