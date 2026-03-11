from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Iterable, Optional

# -----------------------------
# Token estimation (safe-ish)
# -----------------------------
def estimate_tokens(text: str) -> int:
    """
    대충 안전하게 잡는 토큰 추정:
    - 영어/코드 섞임: 4 chars ~ 1 token
    - 한글 비중 높음: 2 chars ~ 1 token
    혼합 텍스트에서 과소추정이 위험하므로 보수적으로 계산.
    """
    if not text:
        return 0
    # 한글 비율 추정
    hangul = sum(1 for c in text if "가" <= c <= "힣")
    ratio = hangul / max(len(text), 1)
    if ratio > 0.25:
        return max(1, len(text) // 2)
    return max(1, len(text) // 4)

def normalize_ws(s: str) -> str:
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()

def chunk_text(text: str, max_chars: int = 1400, overlap: int = 200) -> list[str]:
    text = normalize_ws(text)
    if len(text) <= max_chars:
        return [text] if text else []
    chunks = []
    i = 0
    while i < len(text):
        j = min(len(text), i + max_chars)
        chunks.append(text[i:j])
        i = j - overlap
        if i < 0:
            i = 0
        if j == len(text):
            break
    return chunks

def keyword_score(query: str, text: str) -> float:
    q = re.findall(r"[A-Za-z0-9_가-힣]+", query.lower())
    if not q:
        return 0.0
    t = text.lower()
    score = 0.0
    for term in q:
        if len(term) < 2:
            continue
        score += t.count(term)
    # 길이 페널티(짧지만 핵심인 chunk 선호)
    score = score / (1.0 + (len(text) / 2000.0))
    return float(score)

@dataclass
class PackItem:
    source: str    # "vault" | "code"
    title: str
    text: str
    score: float

# -----------------------------
# Code source loader
# -----------------------------
def iter_code_snippets(paths: Iterable[str]) -> Iterable[PackItem]:
    for p in paths:
        if not p:
            continue
        if os.path.isdir(p):
            for root, _, files in os.walk(p):
                for fn in files:
                    if fn.endswith((".py", ".md", ".txt", ".json", ".yaml", ".yml")):
                        full = os.path.join(root, fn)
                        yield from _file_to_items(full)
        else:
            if os.path.exists(p):
                yield from _file_to_items(p)

def _file_to_items(filepath: str) -> Iterable[PackItem]:
    try:
        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            raw = f.read()
    except Exception:
        return []
    chunks = chunk_text(raw, max_chars=1400, overlap=200)
    title_base = os.path.basename(filepath)
    out = []
    for idx, ch in enumerate(chunks):
        out.append(PackItem(source="code", title=f"{title_base}#{idx+1}", text=ch, score=0.0))
    return out

# -----------------------------
# Vault source loader (adapter)
# -----------------------------
def iter_vault_snippets(vault_search_fn, query: str, top_k: int = 20) -> Iterable[PackItem]:
    """
    vault_search_fn(query, limit) -> list[dict] 를 기대:
      dict 예시: {"title": "...", "text": "..."} 또는 {"id":..., "content":...}
    """
    try:
        rows = vault_search_fn(query=query, limit=top_k) or []
    except TypeError:
        # 다른 시그니처 대비
        rows = vault_search_fn(query, top_k) or []
    except Exception:
        rows = []

    items: list[PackItem] = []
    for r in rows:
        title = r.get("title") or r.get("id") or "vault_item"
        text = r.get("text") or r.get("content") or ""
        if not text:
            continue
        for idx, ch in enumerate(chunk_text(text, max_chars=1400, overlap=200)):
            items.append(PackItem(source="vault", title=f"{title}#{idx+1}", text=ch, score=0.0))
    return items

# -----------------------------
# Main packer
# -----------------------------
def build_context_pack(
    query: str,
    budget_tokens: int,
    top_k: int,
    vault_search_fn=None,
    code_paths: Optional[list[str]] = None,
) -> tuple[str, int, list[PackItem]]:
    """
    반환:
      packed_text (str): 모델에 넣을 최종 컨텍스트
      token_estimate (int)
      items (list[PackItem]): 선택된 chunk 메타
    """
    candidates: list[PackItem] = []

    if vault_search_fn is not None:
        candidates.extend(iter_vault_snippets(vault_search_fn, query=query, top_k=max(top_k * 2, 20)))

    if code_paths:
        candidates.extend(list(iter_code_snippets(code_paths)))

    # 스코어링
    for it in candidates:
        it.score = keyword_score(query, it.text)

    # 상위 후보 추출
    candidates.sort(key=lambda x: x.score, reverse=True)
    candidates = [c for c in candidates if c.score > 0][: max(top_k, 8)]

    # 예산 내로 packing
    picked: list[PackItem] = []
    tokens_used = 0

    header = (
        "### CONTEXT PACK (RAG)\n"
        f"- query: {query}\n"
        f"- budget_tokens: {budget_tokens}\n"
        "- rule: use these excerpts as ground truth; if missing, ask for more.\n\n"
    )
    tokens_used += estimate_tokens(header)

    parts = [header]
    for it in candidates:
        block = (
            f"[source={it.source}][title={it.title}][score={it.score:.2f}]\n"
            f"{normalize_ws(it.text)}\n\n"
        )
        t = estimate_tokens(block)
        if tokens_used + t > budget_tokens:
            continue
        parts.append(block)
        tokens_used += t
        picked.append(it)

    packed = "".join(parts).strip()
    return packed, tokens_used, picked
