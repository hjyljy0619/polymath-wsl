# -*- coding: utf-8 -*-
"""
Idea Gates (v1)

투자 시스템의 Gate 0~4(헌법)과 동일한 철학을,
"아이디어 카드"에도 적용하기 위한 최소 게이트.

- Gate I0: Schema/필수 필드
- Gate I1: Actionability (실행 가능성)
- Gate I2: Evidence/Remembered grounding (근거)
- Gate I3: Risk/Safety (리스크 명시)
- Gate I4: Duplication/Drift (중복/드리프트)

Fail-Closed 원칙:
- Gate I0 FAIL이면 '운영/권고'로 승격 불가
- 나머지 FAIL/WARN이면 "저장하되" 이유를 기록하고 개선 루프에 투입
"""
from __future__ import annotations

from typing import List, Optional
from .idea_contracts import IdeaCard, GateReport, GateResult

def _has_meaningful_text(s: Optional[str], min_len: int = 20) -> bool:
    return bool(s) and len(str(s).strip()) >= min_len

class IdeaGateEvaluator:
    def __init__(self, min_actions: int = 3, min_claims: int = 2):
        self.min_actions = min_actions
        self.min_claims = min_claims

    def evaluate(self, card: IdeaCard, recent_titles: Optional[List[str]] = None) -> GateReport:
        recent_titles = recent_titles or []
        results: List[GateResult] = []

        # -------------------------
        # Gate I0: Schema/필수
        # -------------------------
        reasons = []
        if not _has_meaningful_text(card.title, 5):
            reasons.append("title 누락/너무 짧음")
        if not _has_meaningful_text(card.summary, 50):
            reasons.append("summary가 너무 짧음(50자 미만)")
        if not _has_meaningful_text(card.user_prompt, 5):
            reasons.append("user_prompt 누락")
        if card.domain == "investing" and (card.investment is None):
            reasons.append("domain=investing 인데 investment 매핑이 없음")
        decision = "FAIL" if reasons else "PASS"
        results.append(GateResult(gate="I0_SCHEMA", decision=decision, reasons=reasons))

        # -------------------------
        # Gate I1: Actionability
        # -------------------------
        reasons = []
        score = 100
        if len(card.action_plan) < self.min_actions:
            reasons.append(f"action_plan 단계 부족({len(card.action_plan)}/{self.min_actions})")
            score -= 35
        if card.actionability < 50:
            reasons.append(f"actionability 점수 낮음({card.actionability})")
            score -= 25
        if not card.verification_plan:
            reasons.append("verification_plan 없음(검증 루틴 누락)")
            score -= 20
        decision = "PASS"
        if score < 55:
            decision = "FAIL"
        elif score < 75 or reasons:
            decision = "WARN"
        results.append(GateResult(gate="I1_ACTIONABILITY", decision=decision, score=max(score, 0), reasons=reasons))

        # -------------------------
        # Gate I2: Evidence / Grounding
        # -------------------------
        reasons = []
        score = 100
        if len(card.claims) < self.min_claims:
            reasons.append(f"claims 부족({len(card.claims)}/{self.min_claims})")
            score -= 35

        # claims evidence check
        claims_with_evidence = 0
        for c in card.claims:
            if c.evidence:
                claims_with_evidence += 1
        if card.claims:
            ratio = claims_with_evidence / max(len(card.claims), 1)
            if ratio < 0.5:
                reasons.append(f"근거(evidence) 첨부된 claim 비율 낮음({ratio:.0%})")
                score -= 25

        if card.realism < 45:
            reasons.append(f"realism 점수 낮음({card.realism})")
            score -= 15

        decision = "PASS"
        if score < 55:
            decision = "FAIL"
        elif score < 80 or reasons:
            decision = "WARN"
        results.append(GateResult(gate="I2_EVIDENCE", decision=decision, score=max(score, 0), reasons=reasons))

        # -------------------------
        # Gate I3: Risk/Safety
        # -------------------------
        reasons = []
        score = 100
        if not card.risks:
            reasons.append("risks 항목이 없음(리스크 명시 누락)")
            score -= 35
        if card.confidence >= 75 and len(card.risks) < 2:
            reasons.append("confidence가 높은데 리스크가 2개 미만(과신 가능성)")
            score -= 15
        if card.investment is not None:
            inv = card.investment
            if not inv.thesis_one_liner or len(inv.thesis_one_liner.strip()) < 10:
                reasons.append("투자 thesis_one_liner 미흡(공리 5 위반)")
                score -= 20
            if not inv.entry_signals:
                reasons.append("투자 entry_signals 없음")
                score -= 10
            if not inv.exit_signals:
                reasons.append("투자 exit_signals 없음")
                score -= 10

        decision = "PASS"
        if score < 60:
            decision = "FAIL"
        elif score < 85 or reasons:
            decision = "WARN"
        results.append(GateResult(gate="I3_RISK", decision=decision, score=max(score, 0), reasons=reasons))

        # -------------------------
        # Gate I4: Duplicate/Drift
        # -------------------------
        reasons = []
        score = 100
        norm_title = (card.title or "").strip().lower()
        if norm_title and any(norm_title == (t or "").strip().lower() for t in recent_titles):
            reasons.append("최근 아이디어와 제목이 동일(중복 가능)")
            score -= 40

        decision = "PASS"
        if score < 60:
            decision = "FAIL"
        elif score < 90 or reasons:
            decision = "WARN"
        results.append(GateResult(gate="I4_DUPLICATION", decision=decision, score=max(score, 0), reasons=reasons))

        # overall 결정
        overall = "PASS"
        if any(r.decision == "FAIL" for r in results if r.gate == "I0_SCHEMA"):
            overall = "FAIL"
        elif any(r.decision == "FAIL" for r in results):
            overall = "WARN"  # 아이디어는 FAIL이어도 저장/개선 대상으로 남김
        elif any(r.decision == "WARN" for r in results):
            overall = "WARN"

        return GateReport(idea_id=card.idea_id, overall=overall, results=results)
