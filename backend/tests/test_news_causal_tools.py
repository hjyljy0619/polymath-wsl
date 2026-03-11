import sys
from pathlib import Path

backend_path = Path(__file__).parent.parent
sys.path.append(str(backend_path))

from polymath.news_causal_tools import _slot_evidence_ids


def test_slot_evidence_ids_normalizes_usdkrw_alias():
    facts = [
        {
            "id": 1,
            "who": "통화당국",
            "what": "원/달러 변동성 확대",
            "entities": ["원/달러"],
            "time_refs": [],
            "evidence_span": "원/달러 변동성 확대 구간 진입",
        }
    ]
    ids = _slot_evidence_ids("원달러 변동성 확대", facts)
    assert ids == [1]


def test_slot_evidence_ids_relaxed_fallback_for_dxy_currency_link():
    facts = [
        {
            "id": 1,
            "who": "시장",
            "what": "DXY 상승",
            "entities": ["DXY"],
            "time_refs": [],
            "evidence_span": "DXY 상승세가 이어졌다.",
        },
        {
            "id": 2,
            "who": "시장",
            "what": "원유 보합",
            "entities": ["WTI"],
            "time_refs": [],
            "evidence_span": "원유 가격은 보합권이었다.",
        },
    ]
    ids = _slot_evidence_ids("달러 강세 구간", facts)
    assert 1 in ids
