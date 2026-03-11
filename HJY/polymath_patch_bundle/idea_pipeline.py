# -*- coding: utf-8 -*-
"""
Idea Pipeline (v1): 입력 → 추론(생성) → 구조화 → 게이트 → 저장

- Notion 없이 로컬 파일 저장
- Fail-Closed: 스키마/게이트 실패 시에도 저장은 하되, "승격/권고"는 금지(표시)
"""
from __future__ import annotations

from typing import Any, Callable, Dict, Optional

from .idea_builder import IdeaBuilder
from .idea_gates import IdeaGateEvaluator
from .idea_store import IdeaStore
from .idea_contracts import IdeaCard, GateReport

class IdeaPipeline:
    def __init__(
        self,
        text_generator: Callable[[str], str],
        synth_oracle: Any,
        fixer_oracle: Any = None,
        store: Optional[IdeaStore] = None,
        gates: Optional[IdeaGateEvaluator] = None,
    ):
        self.text_generator = text_generator
        self.builder = IdeaBuilder(synth_oracle=synth_oracle, fixer_oracle=fixer_oracle)
        self.store = store or IdeaStore()
        self.gates = gates or IdeaGateEvaluator()

    def run(self, user_prompt: str, domain_hint: str = "investing", context_summary: str = "", lenses_used=None) -> Dict[str, Any]:
        lenses_used = lenses_used or []

        # 1) generate (existing emergent pipeline)
        raw_text = self.text_generator(user_prompt)

        # 2) build structured card
        card, meta = self.builder.build(
            user_prompt=user_prompt,
            raw_text=raw_text,
            domain_hint=domain_hint,
            context_summary=context_summary,
            lenses_used=lenses_used,
        )

        # 3) gate evaluation
        recent_titles = self.store.recent_titles(days=14, limit=100)
        gates: GateReport = self.gates.evaluate(card, recent_titles=recent_titles)

        # 4) persist
        saved = self.store.save(card, gates)

        return {
            "raw_text": raw_text,
            "idea_card": card.model_dump(),
            "gate_report": gates.model_dump(),
            "save_info": saved,
            "builder_meta": meta,
        }
