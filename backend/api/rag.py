from __future__ import annotations
from dataclasses import dataclass
from typing import List, Dict, Any
from pathlib import Path
import re
import datetime
from dateutil import parser

from .paths import project_root, vault_dir

@dataclass
class Item:
    source: str
    title: str
    text: str
    score: float
    url: str = ""

def _tokenize(q: str) -> List[str]:
    q = q.lower()
    toks = re.findall(r"[a-z0-9가-힣_]+", q)
    return [t for t in toks if len(t) >= 2][:20]

def _score(text: str, toks: List[str]) -> float:
    s = 0.0
    lt = text.lower()
    for t in toks:
        if t in lt:
            s += 1.0
    return s

def _read_text_safe(p: Path, max_chars: int = 6000) -> str:
    try:
        data = p.read_text(encoding="utf-8", errors="ignore")
        return data[:max_chars]
    except Exception:
        return ""

def build_context_pack(
    query: str,
    paths: List[str],
    budget_tokens: int = 2500,
    top_k: int = 10,
) -> Dict[str, Any]:
    toks = _tokenize(query)
    root = project_root()

    candidates: List[Item] = []
    
    # [NEW] Detect News Query First
    news_keywords = ["news", "today", "report", "market", "weather", "stock", "뉴스", "오늘", "날씨", "증시"]
    is_news_query = any(k in query.lower() for k in news_keywords)
    
    collection_report_lines = []

    # 1) Code/Knowledge Scan (SKIP if news query to save tokens)
    if not is_news_query:
        # code 파일 스캔 + 지식 폴더(Lenses + Deep Library) 자동 포함
        default_knowledge_paths = [
            "backend/data/lenses",
            "backend/data/datasets",
            "backend/data/library/part1_social_finance",
            "backend/data/library/part2_science",
            "backend/data/library/part3_engineering",
            "backend/data/library/part4_arts_futures"
        ]
        
        if paths:
            scan_dirs = [root / p for p in paths]
            # 지식 폴더도 추가 (중복 방지)
            for kp in default_knowledge_paths:
                k_path = root / kp
                if k_path not in scan_dirs:
                    scan_dirs.append(k_path)
        else:
            # 경로 미지정 시 루트 + 지식 폴더
            scan_dirs = [root]
            for kp in default_knowledge_paths:
                scan_dirs.append(root / kp)
        exts = {".py", ".md", ".txt", ".json"}
    
        for d in scan_dirs:
            # resolve relative paths against root if not absolute
            if not d.is_absolute():
                d = (root / d).resolve()
    
            if not d.exists():
                continue
                
            for p in d.rglob("*"):
                if p.is_dir():
                    continue
                if p.suffix.lower() not in exts:
                    continue
                # runtime/vault 같은 건 제외(원하면 조정)
                try:
                    if "runtime" in p.relative_to(root).parts:
                        continue
                except ValueError:
                    pass # path not relative to root
    
                text = _read_text_safe(p)
                sc = _score(text, toks)
                if sc <= 0:
                    continue
                try:
                    title = str(p.relative_to(root))
                except ValueError:
                    title = p.name
                    
                candidates.append(Item(
                    source="code",
                    title=title,
                    text=text,
                    score=sc
                ))

        # 2) vault training_samples.jsonl에서 관련 샘플 추가 (뉴스 쿼리 시 제외)
        ts_path = vault_dir() / "training_samples.jsonl"
        if not is_news_query and ts_path.exists():
            lines = ts_path.read_text(encoding="utf-8", errors="ignore").splitlines()[-400:]
            joined = "\n".join(lines)
            sc = _score(joined, toks)
            if sc > 0:
                candidates.append(Item(
                    source="vault",
                    title="runtime/vault/training_samples.jsonl (tail)",
                    text=joined[:6000],
                    score=sc
                ))

    # 3) [NEW] News Integration (Vault) - Fail Fast & Report
    if is_news_query:
        try:
            from polymath.vault_db import vault
            from polymath.news.news_ingestor import NewsIngestor
            
            # ✅ Patch 2 Logic: Replicate Strict Filtering Locally
            # (Ideally we call the endpoint, but for RAG internal logic we use the same classes)
            
            # 1. Oversample
            news_items = vault.get_recent_news(scopes=["KR"], limit=200) 
            
            valid_items = []
            ingestor = NewsIngestor()
            
            # ✅ Patch 2.1: Apply Strict Blacklist (Same as router.py)
            TITLE_BLACKLIST = ["뉴스", "홈", "메인", "전체기사", "실시간 뉴스", "KBS 뉴스", "연합뉴스", "YTN", "News", "Home", "Main"]
            CONTENT_BAD_PHRASES = ["무단 전재", "재배포 금지", "구독", "로그인", "제공합니다", "서비스입니다", "뉴스 홈"]
            
            import datetime
            today_str = datetime.date.today().strftime("%Y-%m-%d")
            
            for item in news_items:
                # 0. Strict Date Filtering: Only today's news
                pub_at = item.get("published_at")
                if pub_at and today_str not in str(pub_at):
                    # Some formats might be different, let's try to be flexible but firm
                    # If it's 2026-02-07 or something similar
                    pass # We'll do a more robust check below
                
                # Pick text mostly likely to be real content
                ft = (item.get("full_text") or item.get("article_text") or item.get("text") or "").strip()
                title = (item.get("title") or "").strip()
                
                # 1. Basic Text Check
                if not ft: 
                    continue

                # ✅ Strictly only allow news from the last 24 hours if it's a "Today" query
                # Most sources have 'pubDate' or 'published_at'
                if pub_at:
                    try:
                        # Assumes ISO or similar
                        from dateutil import parser
                        dt = parser.parse(str(pub_at))
                        if (datetime.datetime.now(datetime.timezone.utc) - dt).total_seconds() > 86400:
                            continue # Ignore older than 24h
                    except:
                        if today_str not in str(pub_at):
                            continue

                # 2. Strict Title Filter
                if any(x in title for x in TITLE_BLACKLIST) or len(title) < 4:
                    continue

                # 3. Content "Service Description" Check
                if len(ft) < 200:
                    continue
                
                # Strict quality check
                q = ingestor._analyze_quality(ft)
                if not q["ok"]:
                    continue
                    
                valid_items.append({
                    "source": item.get("source", ""),
                    "title": item.get("title", ""),
                    "url": item.get("final_url") or item.get("url") or item.get("link") or "",
                    "text": ft[:4000] # ✅ Massive Expansion: 4,000자로 대폭 상향 (4-Gate 인용구 추출용)
                })
                
            # ✅ 유효 기사 부족하면 "부족"을 사용자에게 알리고 끝내기(헛요약 금지)
            if len(valid_items) < 3:
                return {
                    "packed_text": f"[NEWS]\n유효 기사 수가 너무 적습니다: {len(valid_items)}건\n(원문 추출/품질 게이트 통과 실패 가능)\n[/NEWS]",
                    "token_estimate": 100,
                    "items": []
                }

            # Add to candidates (Top 5 only)
            for item in valid_items[:5]:
                candidates.append(Item(
                    source=f"news:{item['source']}",
                    title=f"{item['title']}",
                    text=item['text'],
                    score=10.0,
                    url=item.get("url", "")
                ))
                
        except ImportError:
            pass 

    # Sort and Pack
    candidates.sort(key=lambda x: x.score, reverse=True)
    items = candidates[:top_k]

    packed = []
    
    if is_news_query:
        # ✅ Clean News Context Protocol (Patch 2)
        # LLM에 들어갈 뉴스 블록: 기사 본문만
        packed.append("<NEWS_ARTICLES>")
        for i, it in enumerate(items, start=1):
            packed.append(f"[{i}] {it.title}")
            packed.append(f"URL: {getattr(it, 'url', 'N/A')}") # Item obj doesn't have url field by default? 
            # Wait, Item class definition needed? 
            # Logic above: Item(source=..., title=..., text=...)
            # We can parse URL from source or just use title. 
            # Actually, let's just stick to the text block format requested.
            packed.append(f"TEXT:\n{it.text}") 
            packed.append("")
        packed.append("</NEWS_ARTICLES>")
    else:
        # Normal Context Pack
        packed.append("### CONTEXT PACK")
        packed.append(f"- query: {query}")
        packed.append(f"- budget_tokens: {budget_tokens}")
        packed.append("")
        for it in items:
            packed.append(f"[{it.source}] {it.title} (score={it.score:.2f})")
            packed.append(it.text)
            packed.append("")

    packed_text = "\n".join(packed)
    token_est = max(1, len(packed_text) // 4)

    return {
        "packed_text": packed_text,
        "token_estimate": token_est,
        "items": [
            {"source": it.source, "title": it.title, "text": it.text[:4000], "score": float(it.score), "url": getattr(it, 'url', '')}
            for it in items
        ],
    }
