# -*- coding: utf-8 -*-
"""
Theme clustering for news items (lightweight, no external deps).

Input news item schema (best-effort):
{
  "title": str,
  "summary": str|None,
  "url": str|None,
  "source": str|None,
  "published": str|int|None,
  "scope": "KR"|"US"|"JP"|"CN"|"EU"|... (optional)
}
"""
from __future__ import annotations
from typing import Dict, Any, List, Tuple
import re
import math
import datetime

_STOPWORDS = set("""
the a an and or but if then else to of in on for from with without as by at is are was were be been being
this that these those it its it's into over under about across after before between within
뉴스 속보 단독 오늘 지금 관련 대한 통해 대한
""".split())

_KR_STOP = set(["그리고","또한","하지만","때문에","대한","관련","및","등","전망","가능","확대","감소","증가","하락","상승","발표","논의","진행"])
_STOPWORDS |= _KR_STOP

def _norm_scope(it: Dict[str, Any]) -> str:
    s = (it.get("scope") or it.get("region") or it.get("country") or "").strip().upper()
    if s in ("KOREA","KOR"): s = "KR"
    if s in ("USA","UNITED STATES","AMERICA"): s = "US"
    if s in ("JAPAN","JPN"): s = "JP"
    if s in ("CHINA","CHN"): s = "CN"
    if s in ("EUROPE","EUR","EU"): s = "EU"
    return s or "GLOBAL"

def _tokenize(text: str) -> List[str]:
    if not text:
        return []
    text = text.lower()
    text = re.sub(r"http[s]?://\S+", " ", text)
    text = re.sub(r"[^0-9a-zA-Z가-힣\+\-_/ ]+", " ", text)
    toks = [t.strip() for t in text.split() if t.strip()]
    out=[]
    for t in toks:
        if len(t) <= 1: 
            continue
        if t in _STOPWORDS:
            continue
        out.append(t)
    return out

def _keywords_for_item(it: Dict[str, Any], topk: int = 8) -> List[str]:
    text = (it.get("title") or "") + " " + (it.get("summary") or "")
    toks = _tokenize(text)
    # bias: keep camel / tickers
    bonus = [t for t in toks if re.match(r"^[A-Z]{2,6}$", t)]
    freq={}
    for t in toks:
        freq[t]=freq.get(t,0)+1
    ranked = sorted(freq.items(), key=lambda x: (-x[1], -len(x[0])))
    kw = [k for k,_ in ranked[:topk]]
    # sprinkle bonus at front
    for b in bonus:
        if b not in kw:
            kw.insert(0,b)
    return kw[:topk]

def _jaccard(a:set, b:set) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union else 0.0

def _parse_time(it: Dict[str, Any]) -> float:
    """Return recency score (0..1). Unknown -> 0.5"""
    p = it.get("published")
    if not p:
        return 0.5
    try:
        if isinstance(p, (int, float)):
            ts = float(p)
            dt = datetime.datetime.fromtimestamp(ts)
        else:
            # try ISO-ish
            dt = datetime.datetime.fromisoformat(str(p).replace("Z","").replace("UTC","").strip())
        age_h = (datetime.datetime.now() - dt).total_seconds()/3600.0
        # half-life 24h
        return math.exp(-age_h/24.0)
    except Exception:
        return 0.5

def cluster_themes(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if not items:
        return []
    # Prepare item vectors
    prepared=[]
    for it in items:
        kw = _keywords_for_item(it)
        prepared.append((it, set(kw), kw, _parse_time(it)))
    clusters: List[Dict[str, Any]] = []
    for it, kwset, kwlist, rec in prepared:
        placed=False
        for c in clusters:
            sim = _jaccard(kwset, c["kwset"])
            if sim >= 0.34:
                c["items"].append(it)
                c["kwset"] |= kwset
                c["recency"] = max(c["recency"], rec)
                placed=True
                break
        if not placed:
            clusters.append({"items":[it], "kwset": set(kwset), "recency": rec})
    # Score clusters: frequency * source diversity * recency
    themes=[]
    for idx,c in enumerate(clusters):
        srcs=set([(x.get("source") or "").strip() for x in c["items"] if x.get("source")])
        src_div = max(1, len(srcs))
        score = len(c["items"]) * (1.0 + 0.25*(src_div-1)) * (0.7 + 0.3*c["recency"])
        kws = sorted(list(c["kwset"]))[:10]
        # label: first 3 keywords
        label = " / ".join(kws[:3]) if kws else (c["items"][0].get("title") or "theme")
        theme = {
            "theme_id": f"th_{idx+1}",
            "label": label,
            "score": round(float(score), 3),
            "keywords": kws,
            "items": [
                {"title": x.get("title"), "url": x.get("url"), "source": x.get("source"), "published": x.get("published")}
                for x in c["items"][:5]
            ],
        }
        themes.append(theme)
    themes.sort(key=lambda t: (-t["score"], t["label"]))
    return themes

def top3_by_scope(news_items: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    buckets: Dict[str, List[Dict[str, Any]]] = {}
    for it in (news_items or []):
        sc = _norm_scope(it)
        buckets.setdefault(sc, []).append(it)
    # ensure standard scopes exist
    for sc in ["KR","US","JP","CN","EU"]:
        buckets.setdefault(sc, [])
    out: Dict[str, List[Dict[str, Any]]] = {}
    for sc, items in buckets.items():
        themes = cluster_themes(items)
        out[sc] = themes[:3]
    return out
