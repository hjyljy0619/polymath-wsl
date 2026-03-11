from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_DEFAULT_REQUIRED_SECTION_PATTERNS = [
    r"(?m)^##\s*오늘 3줄 요약\s*$",
    r"(?m)^##\s*(?:핵심|관찰) 뉴스\s*[2-4]건\s*$",
    r"(?m)^##\s*오늘 액션 3개\s*$",
]

_DEFAULT_BANNED_PHRASES = [
    "추가 근거 확인 필요",
    "핵심 사실 확인 중입니다",
    "관련 사실 확인 중입니다",
]

_HEADLINE_STOPWORDS = {
    "오늘",
    "속보",
    "관련",
    "이슈",
    "뉴스",
    "정부",
    "미국",
    "중동",
}


def _safe_regex(pattern: str) -> Optional[re.Pattern[str]]:
    try:
        return re.compile(pattern)
    except Exception:
        return None


def _normalize_text(text: str) -> str:
    out = re.sub(r"[^0-9a-zA-Z가-힣\s]", " ", str(text or ""))
    out = re.sub(r"\s+", " ", out).strip().lower()
    return out


def _normalize_headline_tokens(headline: str) -> List[str]:
    tokens = [tok for tok in _normalize_text(headline).split(" ") if len(tok) >= 2]
    out: List[str] = []
    seen = set()
    for tok in tokens:
        if tok in _HEADLINE_STOPWORDS:
            continue
        if tok in seen:
            continue
        seen.add(tok)
        out.append(tok)
    return out[:8]


def _extract_structured_headlines(summary: str) -> List[str]:
    out: List[str] = []
    for raw in re.findall(r"(?m)^\d+[).]\s+\[[^\]]+\]\s+(.+)$", str(summary or "")):
        head = str(raw or "").strip()
        if head and head not in out:
            out.append(head)
    return out


def _count_numbered_lines_in_section(summary: str, section_title: str) -> int:
    text = str(summary or "")
    marker = f"## {section_title}"
    start = text.find(marker)
    if start < 0:
        return 0
    section_text = text[start + len(marker) :]
    next_header = section_text.find("\n## ")
    if next_header >= 0:
        section_text = section_text[:next_header]
    return len(re.findall(r"(?m)^\d+[).]\s+", section_text))


def _headline_covered(summary: str, summary_heads: List[str], target_headline: str) -> bool:
    target = str(target_headline or "").strip()
    if not target:
        return True
    if target in {"추가 근거 확인 필요", "핵심 뉴스"}:
        return False
    normalized_target = _normalize_text(target)
    summary_text = _normalize_text(summary)
    if normalized_target and normalized_target in summary_text:
        return True
    tokens = _normalize_headline_tokens(target)
    if len(tokens) < 2:
        return False
    covered = sum(1 for tok in tokens if tok in summary_text)
    if covered >= min(3, len(tokens)):
        return True
    norm_heads = [_normalize_text(h) for h in summary_heads]
    for cand in norm_heads:
        overlap = sum(1 for tok in tokens if tok in cand)
        if overlap >= min(3, len(tokens)):
            return True
    return False


def _load_style_contract(contract_path: Optional[str]) -> Dict[str, Any]:
    base: Dict[str, Any] = {
        "required_section_patterns": list(_DEFAULT_REQUIRED_SECTION_PATTERNS),
        "banned_phrases": list(_DEFAULT_BANNED_PHRASES),
        "require_three_line_summary_items": 3,
        "require_three_action_items": 3,
    }
    if not contract_path:
        return base
    p = Path(contract_path)
    if not p.exists():
        return base
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return base
    if not isinstance(obj, dict):
        return base
    merged = dict(base)
    for k in (
        "required_section_patterns",
        "banned_phrases",
        "require_three_line_summary_items",
        "require_three_action_items",
    ):
        if k in obj:
            merged[k] = obj[k]
    return merged


def evaluate_news_brief_style(
    summary_text: str,
    *,
    important_headlines: Optional[List[str]] = None,
    contract: Optional[Dict[str, Any]] = None,
    require_important: bool = True,
) -> Dict[str, Any]:
    text = str(summary_text or "").strip()
    cfg = contract or _load_style_contract(None)
    required_patterns = [str(x) for x in (cfg.get("required_section_patterns") or []) if str(x).strip()]
    banned_phrases = [str(x).strip() for x in (cfg.get("banned_phrases") or []) if str(x).strip()]
    headline_list = [str(x).strip() for x in (important_headlines or []) if str(x).strip()]

    missing_sections: List[str] = []
    for pattern in required_patterns:
        regex = _safe_regex(pattern)
        if not regex:
            continue
        if not regex.search(text):
            missing_sections.append(pattern)

    banned_hits = [p for p in banned_phrases if p and p in text]
    summary_heads = _extract_structured_headlines(text)

    missing_important: List[str] = []
    if require_important:
        for head in headline_list:
            if not _headline_covered(text, summary_heads, head):
                missing_important.append(head)

    summary_count = _count_numbered_lines_in_section(text, "오늘 3줄 요약")
    action_count = _count_numbered_lines_in_section(text, "오늘 액션 3개")
    summary_target = int(cfg.get("require_three_line_summary_items", 3) or 3)
    action_target = int(cfg.get("require_three_action_items", 3) or 3)

    style_ok = summary_count >= summary_target and action_count >= action_target
    ok = not missing_sections and not banned_hits and not missing_important and style_ok
    return {
        "ok": bool(ok),
        "missing_sections": missing_sections,
        "banned_hits": banned_hits,
        "missing_important_headlines": missing_important,
        "summary_line_count": int(summary_count),
        "action_line_count": int(action_count),
        "structured_headline_count": int(len(summary_heads)),
        "structured_headlines": summary_heads,
    }


def enforce_news_brief_style_gate(
    summary_text: str,
    *,
    fallback_text: str = "",
    important_headlines: Optional[List[str]] = None,
    contract_path: Optional[str] = None,
    require_important: bool = True,
) -> Tuple[str, Dict[str, Any]]:
    contract = _load_style_contract(contract_path)
    primary = evaluate_news_brief_style(
        summary_text,
        important_headlines=important_headlines,
        contract=contract,
        require_important=require_important,
    )
    report: Dict[str, Any] = {
        "ok": bool(primary.get("ok")),
        "fallback_applied": False,
        "primary": primary,
        "fallback": {},
    }
    if primary.get("ok"):
        return str(summary_text or "").strip(), report

    fallback = str(fallback_text or "").strip()
    if not fallback:
        report["ok"] = False
        return str(summary_text or "").strip(), report

    fallback_eval = evaluate_news_brief_style(
        fallback,
        important_headlines=important_headlines,
        contract=contract,
        require_important=require_important,
    )
    report["fallback"] = fallback_eval
    if fallback_eval.get("ok"):
        report["ok"] = True
        report["fallback_applied"] = True
        return fallback, report

    return str(summary_text or "").strip(), report
