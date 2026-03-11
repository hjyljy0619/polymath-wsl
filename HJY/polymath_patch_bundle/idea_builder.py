# -*- coding: utf-8 -*-
"""
Idea Builder (v1)

- 창발 아이디어(마크다운/텍스트)를 "IdeaCard" 구조로 변환
- JSON 스키마 강제 + Pydantic 검증
- 실패하면 2단계(수정 오라클)로 JSON 교정 시도
"""
from __future__ import annotations

import json
import re
import secrets
from datetime import datetime
from typing import Any, Dict, Optional, Tuple

from .idea_contracts import IdeaCard

_JSON_RE = re.compile(r"\{.*\}", re.S)

def _extract_json(text: str) -> Optional[str]:
    if not text:
        return None
    m = _JSON_RE.search(text.strip())
    return m.group(0).strip() if m else None

def _new_idea_id(now: Optional[datetime] = None) -> str:
    now = now or datetime.now()
    return f"idea_{now.strftime('%Y%m%d_%H%M%S')}_{secrets.token_hex(2)}"

class IdeaBuilder:
    def __init__(self, synth_oracle: Any, fixer_oracle: Optional[Any] = None):
        self.synth_oracle = synth_oracle
        self.fixer_oracle = fixer_oracle or synth_oracle

    def build(
        self,
        user_prompt: str,
        raw_text: str,
        domain_hint: str = "investing",
        context_summary: str = "",
        lenses_used: Optional[list] = None,
    ) -> Tuple[IdeaCard, Dict[str, Any]]:
        lenses_used = lenses_used or []
        now = datetime.now()
        idea_id = _new_idea_id(now)

        # 핵심: JSON only
        schema_hint = """You must output a SINGLE JSON object that matches this contract (IdeaCard):
- schema_version: "idea_card.v1"
- idea_id: string
- created_at: ISO datetime
- title: string
- domain: one of [investing,economy,policy,law,technology,science,culture,sports,geography,business,operations,career,education,other]
- tags: array of strings
- lenses_used: array of strings
- user_prompt: string
- context_summary: string|null
- summary: string
- claims: array of objects {statement,rationale,evidence:[{kind,source,excerpt,reliability,freshness_days}],falsifiable_test}
- assumptions: array of strings
- data_needed: array of strings
- action_plan: array of objects {step,owner,due_days,cost,success_metric}
- verification_plan: array of objects {check,method,pass_criteria}
- risks: array of objects {risk,impact,likelihood,mitigation}
- novelty/realism/actionability/confidence: 0..100 integers
- investment: null OR object {asset_class,tickers_or_instruments,horizon,thesis_one_liner,entry_signals,exit_signals,sizing_hint,key_risks}
- raw_output_excerpt: string|null

Rules:
- JSON only. No markdown. No commentary.
- Fill with realistic, actionable, testable content.
- If you cannot name tickers confidently, leave tickers_or_instruments empty.
"""
        prompt = f"""{schema_hint}

Context summary (optional): {context_summary}

Lenses used: {", ".join(lenses_used) if lenses_used else "(none)"}

User prompt:
{user_prompt}

Raw idea text to structure:
{raw_text[:12000]}
"""

        raw = self._call(self.synth_oracle, prompt, temperature=0.2, max_tokens=2500)
        js = _extract_json(raw)
        meta: Dict[str, Any] = {"attempts": 1, "raw_len": len(raw or "")}

        card = None
        if js:
            try:
                card = IdeaCard.model_validate_json(js)
            except Exception as e:
                meta["first_error"] = str(e)[:200]

        if card is None:
            # Fix attempt
            fix_prompt = f"""{schema_hint}

You will be given invalid JSON. Fix it to valid JSON that matches the contract.
- Do not add any extra top-level keys beyond the contract.
- Keep content as close as possible, but ensure realism/actionability.

Invalid JSON:
{js or raw}
"""
            fixed = self._call(self.fixer_oracle, fix_prompt, temperature=0.1, max_tokens=2500)
            meta["attempts"] = 2
            js2 = _extract_json(fixed)
            if not js2:
                # last resort: minimal card
                meta["fix_failed"] = True
                card = self._minimal_card(idea_id, now, user_prompt, raw_text, domain_hint, lenses_used, context_summary)
            else:
                try:
                    card = IdeaCard.model_validate_json(js2)
                except Exception as e:
                    meta["second_error"] = str(e)[:200]
                    card = self._minimal_card(idea_id, now, user_prompt, raw_text, domain_hint, lenses_used, context_summary)

        # enforce identity fields (Fail-Closed: deterministic overwrite)
        card.idea_id = idea_id
        card.created_at = now
        card.user_prompt = user_prompt
        if not card.lenses_used:
            card.lenses_used = lenses_used
        if not card.context_summary and context_summary:
            card.context_summary = context_summary

        # raw excerpt guard
        if raw_text:
            card.raw_output_excerpt = (raw_text[:2500] + ("..." if len(raw_text) > 2500 else ""))

        return card, meta

    def _call(self, oracle: Any, prompt: str, temperature: float, max_tokens: int) -> str:
        if oracle is None:
            return ""
        gen = getattr(oracle, "generate", None)
        if callable(gen):
            try:
                return gen(prompt, temperature=temperature, max_tokens=max_tokens)
            except TypeError:
                # some oracles don't support max_tokens
                return gen(prompt, temperature=temperature)
        # fallback: chat style
        chat = getattr(oracle, "chat", None)
        if callable(chat):
            return chat([{"role": "user", "content": prompt}], temperature=temperature)
        return ""

    def _minimal_card(
        self,
        idea_id: str,
        now: datetime,
        user_prompt: str,
        raw_text: str,
        domain_hint: str,
        lenses_used: list,
        context_summary: str,
    ) -> IdeaCard:
        # 최소 구조: 이후 개선 루프에서 보강
        title = (user_prompt.strip()[:50] or "Idea") + " (draft)"
        return IdeaCard(
            idea_id=idea_id,
            created_at=now,
            title=title,
            domain=domain_hint if domain_hint in IdeaCard.model_fields["domain"].annotation.__args__ else "other",
            tags=["draft"],
            lenses_used=lenses_used,
            user_prompt=user_prompt,
            context_summary=context_summary or None,
            summary=raw_text[:800] if raw_text else "요약 생성 실패(draft).",
            claims=[],
            assumptions=[],
            data_needed=[],
            action_plan=[],
            verification_plan=[],
            risks=[],
            novelty=30,
            realism=30,
            actionability=20,
            confidence=20,
            investment=None,
            raw_output_excerpt=(raw_text[:1200] if raw_text else None),
        )
