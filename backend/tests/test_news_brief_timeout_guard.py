import asyncio
import sys
import types
from pathlib import Path


backend_path = Path(__file__).parent.parent
sys.path.append(str(backend_path))

import api.polymathpro_router as pr


class _FakeNewsHarvester:
    calls = 0

    def __init__(self, *args, **kwargs):
        self.news = []

    def harvest(self, keywords=None):
        type(self).calls += 1
        return {"ok": True, "harvest_ms": 1}


def test_run_news_brief_timeout_guard(monkeypatch):
    fake_mod = types.ModuleType("tools.news_harvester")
    fake_mod.NewsHarvester = _FakeNewsHarvester
    monkeypatch.setitem(sys.modules, "tools.news_harvester", fake_mod)
    monkeypatch.setenv("POLYMATH_NEWS_BRIEF_HARVEST_TIMEOUT_MS", "5000")

    async def _force_timeout(awaitable, timeout):
        if hasattr(awaitable, "close"):
            awaitable.close()
        raise asyncio.TimeoutError

    monkeypatch.setattr(pr.asyncio, "wait_for", _force_timeout)

    out = asyncio.run(pr.run_news_brief(command="오늘 뉴스 요약해줘", pinned="", focus="투자/자산"))
    summary = str(out.get("summary") or "")
    stage_counts = ((out.get("news_digest") or {}).get("stats") or {}).get("stage_counts") or {}

    assert "제한 시간" in summary
    assert int(stage_counts.get("harvest_timed_out") or 0) == 1
    assert int(stage_counts.get("harvest_timeout_ms") or 0) == 5000


def test_run_news_brief_result_cache(monkeypatch):
    fake_mod = types.ModuleType("tools.news_harvester")
    fake_mod.NewsHarvester = _FakeNewsHarvester
    monkeypatch.setitem(sys.modules, "tools.news_harvester", fake_mod)
    _FakeNewsHarvester.calls = 0

    old_cache_flag = pr.POLYMATH_NEWS_BRIEF_RESULT_CACHE
    old_cache_ttl = pr.POLYMATH_NEWS_BRIEF_RESULT_CACHE_TTL_SEC
    old_cache_max = pr.POLYMATH_NEWS_BRIEF_RESULT_CACHE_MAX
    old_store = dict(pr._NEWS_BRIEF_RESULT_CACHE)
    try:
        async def _direct_to_thread(fn, *args, **kwargs):
            return fn(*args, **kwargs)

        monkeypatch.setattr(pr.asyncio, "to_thread", _direct_to_thread)
        pr.POLYMATH_NEWS_BRIEF_RESULT_CACHE = True
        pr.POLYMATH_NEWS_BRIEF_RESULT_CACHE_TTL_SEC = 300
        pr.POLYMATH_NEWS_BRIEF_RESULT_CACHE_MAX = 16
        pr._NEWS_BRIEF_RESULT_CACHE.clear()

        out1 = asyncio.run(pr.run_news_brief(command="오늘 뉴스 요약해줘", pinned="", focus="투자/자산"))
        out2 = asyncio.run(pr.run_news_brief(command="오늘 뉴스 요약해줘", pinned="", focus="투자/자산"))
        stage_counts_2 = ((out2.get("news_digest") or {}).get("stats") or {}).get("stage_counts") or {}

        assert int(_FakeNewsHarvester.calls) == 1
        assert int(stage_counts_2.get("result_cache_hit") or 0) == 1
    finally:
        pr.POLYMATH_NEWS_BRIEF_RESULT_CACHE = old_cache_flag
        pr.POLYMATH_NEWS_BRIEF_RESULT_CACHE_TTL_SEC = old_cache_ttl
        pr.POLYMATH_NEWS_BRIEF_RESULT_CACHE_MAX = old_cache_max
        pr._NEWS_BRIEF_RESULT_CACHE.clear()
        pr._NEWS_BRIEF_RESULT_CACHE.update(old_store)
