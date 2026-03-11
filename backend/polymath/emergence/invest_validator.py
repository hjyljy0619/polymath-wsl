# emergence/invest_validator.py

REQ_CHANNELS = {"growth","inflation","rates","risk","policy","supply_chain","fx","liquidity"}
REQ_HEDGE = {"bonds","gold","silver","copper"}

def validate(result: dict) -> list:
    failures = []

    clusters = result.get("clusters", [])
    ideas = result.get("ideas", [])
    if len(clusters) < 6:
        failures.append({"path":"clusters", "reason":"clusters < 6"})
    if len(ideas) < 3:
        failures.append({"path":"ideas", "reason":"ideas < 3"})

    cluster_ids = {c.get("id") for c in clusters if isinstance(c, dict)}
    for i, idea in enumerate(ideas):
        path = f"ideas[{i}]"
        if not isinstance(idea, dict):
            failures.append({"path":path, "reason":"idea not object"})
            continue

        nids = idea.get("news_cluster_ids", [])
        if not isinstance(nids, list) or len(nids) < 2:
            failures.append({"path":path+".news_cluster_ids", "reason":"must combine >=2 clusters"})
        else:
            for cid in nids:
                if cid not in cluster_ids:
                    failures.append({"path":path+".news_cluster_ids", "reason":f"unknown cluster id {cid}"})

        if not idea.get("thesis"):
            failures.append({"path":path+".thesis", "reason":"missing"})
        chans = idea.get("economic_channels", [])
        if not isinstance(chans, list) or not any(c in REQ_CHANNELS for c in chans):
            failures.append({"path":path+".economic_channels", "reason":"missing/invalid"})

        mapping = idea.get("asset_mapping", [])
        if not isinstance(mapping, list) or len(mapping) == 0:
            failures.append({"path":path+".asset_mapping", "reason":"missing"})
            continue

        has_hedge = False
        for j, m in enumerate(mapping):
            mpath = f"{path}.asset_mapping[{j}]"
            if not isinstance(m, dict):
                failures.append({"path":mpath, "reason":"mapping not object"})
                continue
            ac = m.get("asset_class")
            if ac in REQ_HEDGE:
                has_hedge = True
            tr = m.get("entry_triggers", [])
            iv = m.get("invalidators", [])
            if not isinstance(tr, list) or len(tr) < 2:
                failures.append({"path":mpath+".entry_triggers", "reason":"<2"})
            if not isinstance(iv, list) or len(iv) < 2:
                failures.append({"path":mpath+".invalidators", "reason":"<2"})
            if not m.get("execution"):
                failures.append({"path":mpath+".execution", "reason":"missing"})

        if not has_hedge:
            failures.append({"path":path+".asset_mapping", "reason":"must include one of bonds/gold/silver/copper"})

        if not idea.get("past_anchor"):
            failures.append({"path":path+".past_anchor", "reason":"missing vault past pattern anchor"})

    return failures
