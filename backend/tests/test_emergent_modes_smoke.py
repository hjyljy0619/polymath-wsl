import asyncio
import json
import sys
import types
from pathlib import Path


backend_path = Path(__file__).parent.parent
sys.path.append(str(backend_path))

import api.polymathpro_router as pr


class _FakeNewsHarvester:
    def __init__(self, *args, **kwargs):
        self.news = []

    def harvest(self, keywords=None):
        self.news = [
            {
                "title": "삼성전자 AI 메모리 투자 확대",
                "summary": "HBM 수요 증가 이슈",
                "content": "삼성전자 AI 메모리 공급 확대 투자 보도",
                "url": "https://example.com/news1",
                "outlet": "example",
            },
            {
                "title": "NVIDIA 데이터센터 수요 강세",
                "summary": "AI 인프라 투자 지속",
                "content": "NVIDIA 데이터센터 수요 유지 보도",
                "url": "https://example.com/news2",
                "outlet": "example",
            },
        ]
        return {"ok": True, "count": len(self.news), "sources": "fake"}


async def _fake_call_role(role, messages, temperature=0.2, context_mode=None):
    if role == "reasoner":
        return (
            "## 가설 1\n"
            "- **Thesis**: AI 인프라-메모리 동조 시그널\n"
            "- **실행안**: 종목 후보: NVDA, 005930.KS\n"
            "- **리스크**: 수요 둔화\n"
        )
    if role == "builder":
        return json.dumps(
            [
                {
                    "title": "AI 인프라 동조",
                    "thesis": "AI 인프라 투자와 메모리 공급망 동조 가능성",
                    "asset_class": "stocks",
                    "tickers": ["NVDA", "005930.KS"],
                    "horizon": "1~3개월",
                    "triggers": ["데이터센터 투자 유지"],
                    "risks": ["수요 둔화"],
                    "sizing_hint": "분할 접근",
                    "checklist": ["실적 가이던스 확인"],
                }
            ],
            ensure_ascii=False,
        )
    if role == "auditor":
        return "근거 연결은 유효하나 단기 변동성 유의."
    if role == "learner":
        return str(messages[-1].get("content") or "")[:600]
    return "ok"


def _patch_fake_harvester(monkeypatch):
    fake_mod = types.ModuleType("tools.news_harvester")
    fake_mod.NewsHarvester = _FakeNewsHarvester
    monkeypatch.setitem(sys.modules, "tools.news_harvester", fake_mod)


def test_run_emergent_invest_news_stock_smoke(monkeypatch):
    async def _fake_to_thread(fn, *args, **kwargs):
        return fn(*args, **kwargs)

    _patch_fake_harvester(monkeypatch)
    monkeypatch.setattr(pr, "call_role", _fake_call_role)
    monkeypatch.setattr(pr, "_apply_automl_idea_ranking", lambda cards, context=None: cards)
    monkeypatch.setattr(pr, "POLYMATH_LEARNER_POLISH_ENABLE", False)
    monkeypatch.setattr(pr.asyncio, "to_thread", _fake_to_thread)
    monkeypatch.setattr(pr, "_dqg_enabled", lambda: False)
    monkeypatch.setattr(
        pr,
        "_load_smart_lens_context",
        lambda: {
            "lens_snippets": [],
            "memory_facts": [],
            "past_outcomes": [],
            "past_news_titles": [],
        },
    )

    out = asyncio.run(
        asyncio.wait_for(
            pr.run_emergent_invest(
                command="오늘 창발 투자 실행",
                pinned="",
                focus="투자/자산",
                context_mode="news_stock",
            ),
            timeout=5.0,
        )
    )
    assert out.get("ok") is True
    assert isinstance(out.get("idea_cards"), list) and len(out.get("idea_cards")) >= 1
    assert (out.get("debug") or {}).get("context_mode") == "news_stock"


def test_run_emergent_invest_v34_no_pick_smoke(monkeypatch):
    async def _fake_to_thread(fn, *args, **kwargs):
        return fn(*args, **kwargs)

    _patch_fake_harvester(monkeypatch)
    monkeypatch.setattr(pr, "call_role", _fake_call_role)
    monkeypatch.setattr(pr, "_apply_automl_idea_ranking", lambda cards, context=None: cards)
    monkeypatch.setattr(pr, "POLYMATH_LEARNER_POLISH_ENABLE", False)
    monkeypatch.setattr(pr.asyncio, "to_thread", _fake_to_thread)
    monkeypatch.setattr(pr, "_dqg_enabled", lambda: False)
    monkeypatch.setattr(
        pr,
        "_load_smart_lens_context",
        lambda: {
            "lens_snippets": [],
            "memory_facts": [],
            "past_outcomes": [],
            "past_news_titles": [],
        },
    )
    monkeypatch.setattr(
        pr,
        "_load_latest_v34_context",
        lambda limit=10: {"records": [], "tickers": [], "source_file": "fake_v34.json", "candidates_count": 0},
    )
    monkeypatch.setattr(
        pr,
        "_extract_v34_no_pick_ticker_hints",
        lambda items, focus, limit: (["NVDA", "005930.KS"], ["삼성전자 AI 메모리 투자 확대"]),
    )

    out = asyncio.run(
        asyncio.wait_for(
            pr.run_emergent_invest(
                command="v34 연동 실행",
                pinned="",
                focus="투자/자산",
                context_mode="v34_linked",
            ),
            timeout=5.0,
        )
    )
    debug = out.get("debug") or {}
    assert out.get("ok") is True
    assert debug.get("context_mode") == "v34_linked"
    assert debug.get("v34_no_pick_mode") == 1
    assert debug.get("v34_no_pick_ticker_hints") == ["NVDA", "005930.KS"]
