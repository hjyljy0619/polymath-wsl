import asyncio
import sys
from pathlib import Path


backend_path = Path(__file__).parent.parent
sys.path.append(str(backend_path))

import api.polymathpro_router as pr


def test_news_localize_uses_cache(monkeypatch):
    old_cache_flag = pr.POLYMATH_NEWS_LOCALIZE_CACHE
    old_cache_max = pr.POLYMATH_NEWS_LOCALIZE_CACHE_MAX
    old_cache_ttl = pr.POLYMATH_NEWS_LOCALIZE_CACHE_TTL_SEC
    old_store = dict(pr._NEWS_LOCALIZE_CACHE)
    try:
        pr.POLYMATH_NEWS_LOCALIZE_CACHE = True
        pr.POLYMATH_NEWS_LOCALIZE_CACHE_MAX = 128
        pr.POLYMATH_NEWS_LOCALIZE_CACHE_TTL_SEC = 3600
        pr._NEWS_LOCALIZE_CACHE.clear()
        monkeypatch.setenv("POLYMATH_NEWS_FORCE_KOREAN", "1")

        calls = {"n": 0}

        async def _fake_call_role(role, messages, temperature=0.2, context_mode=None):
            calls["n"] += 1
            return '[{"idx":0,"fields":{"headline":"테스트 헤드라인","what_happened":"테스트 사실 문장"}}]'

        monkeypatch.setattr(pr, "call_role", _fake_call_role)

        card = {
            "headline": "Major Policy Shift Expands Global AI Infrastructure Plan",
            "summary": "Test summary",
            "what_happened": "Global policy leaders announced expanded AI infrastructure procurement.",
            "why_important": "",
            "impact": "",
            "next_check_line": "",
            "verification_note": "",
        }

        out1 = asyncio.run(pr._localize_news_cards_to_korean([dict(card)]))
        assert str(out1[0].get("headline", "")) == "테스트 헤드라인"
        first_calls = int(calls["n"])
        assert first_calls >= 1

        out2 = asyncio.run(pr._localize_news_cards_to_korean([dict(card)]))
        assert str(out2[0].get("headline", "")) == "테스트 헤드라인"
        assert int(calls["n"]) == first_calls
    finally:
        pr.POLYMATH_NEWS_LOCALIZE_CACHE = old_cache_flag
        pr.POLYMATH_NEWS_LOCALIZE_CACHE_MAX = old_cache_max
        pr.POLYMATH_NEWS_LOCALIZE_CACHE_TTL_SEC = old_cache_ttl
        pr._NEWS_LOCALIZE_CACHE.clear()
        pr._NEWS_LOCALIZE_CACHE.update(old_store)


def test_learner_polish_uses_cache(monkeypatch):
    old_cache_flag = pr.POLYMATH_LEARNER_POLISH_CACHE
    old_cache_max = pr.POLYMATH_LEARNER_POLISH_CACHE_MAX
    old_cache_ttl = pr.POLYMATH_LEARNER_POLISH_CACHE_TTL_SEC
    old_store = dict(pr._LEARNER_POLISH_CACHE)
    try:
        pr.POLYMATH_LEARNER_POLISH_CACHE = True
        pr.POLYMATH_LEARNER_POLISH_CACHE_MAX = 64
        pr.POLYMATH_LEARNER_POLISH_CACHE_TTL_SEC = 3600
        pr._LEARNER_POLISH_CACHE.clear()

        calls = {"n": 0}

        async def _fake_call_role(role, messages, temperature=0.2, context_mode=None):
            calls["n"] += 1
            return "다듬어진 문장"

        monkeypatch.setattr(pr, "call_role", _fake_call_role)

        r1 = asyncio.run(
            pr._polish_with_learner(
                "원문 문장",
                instruction="자연스럽게 다듬어라",
                max_chars=3200,
            )
        )
        r2 = asyncio.run(
            pr._polish_with_learner(
                "원문 문장",
                instruction="자연스럽게 다듬어라",
                max_chars=3200,
            )
        )

        assert r1 == "다듬어진 문장"
        assert r2 == "다듬어진 문장"
        assert int(calls["n"]) == 1
    finally:
        pr.POLYMATH_LEARNER_POLISH_CACHE = old_cache_flag
        pr.POLYMATH_LEARNER_POLISH_CACHE_MAX = old_cache_max
        pr.POLYMATH_LEARNER_POLISH_CACHE_TTL_SEC = old_cache_ttl
        pr._LEARNER_POLISH_CACHE.clear()
        pr._LEARNER_POLISH_CACHE.update(old_store)


def test_news_corroborate_uses_cache(monkeypatch):
    old_cache_flag = pr.POLYMATH_NEWS_CORROBORATE_CACHE
    old_cache_max = pr.POLYMATH_NEWS_CORROBORATE_CACHE_MAX
    old_cache_ttl = pr.POLYMATH_NEWS_CORROBORATE_CACHE_TTL_SEC
    old_store = dict(pr._NEWS_CORROBORATE_CACHE)
    try:
        pr.POLYMATH_NEWS_CORROBORATE_CACHE = True
        pr.POLYMATH_NEWS_CORROBORATE_CACHE_MAX = 64
        pr.POLYMATH_NEWS_CORROBORATE_CACHE_TTL_SEC = 3600
        pr._NEWS_CORROBORATE_CACHE.clear()
        calls = {"n": 0}

        def _fake_corroborate(headline: str, max_items: int = 12):
            calls["n"] += 1
            return [
                {
                    "title": "테스트 보강 기사",
                    "url": "https://example.com/news1",
                    "outlet": "Reuters",
                    "published": "Thu, 05 Mar 2026 09:00:00 +0900",
                    "summary": "테스트",
                    "query": "테스트",
                }
            ]

        async def _fake_to_thread(fn, *args, **kwargs):
            return fn(*args, **kwargs)

        monkeypatch.setattr(pr, "_corroborate_group_via_rss", _fake_corroborate)
        monkeypatch.setattr(pr.asyncio, "to_thread", _fake_to_thread)

        rows1, timed_out1 = asyncio.run(pr._corroborate_group_via_rss_async("테스트 헤드라인", max_items=8))
        rows2, timed_out2 = asyncio.run(pr._corroborate_group_via_rss_async("테스트 헤드라인", max_items=8))

        assert timed_out1 is False
        assert timed_out2 is False
        assert len(rows1) == 1
        assert len(rows2) == 1
        assert int(calls["n"]) == 1
    finally:
        pr.POLYMATH_NEWS_CORROBORATE_CACHE = old_cache_flag
        pr.POLYMATH_NEWS_CORROBORATE_CACHE_MAX = old_cache_max
        pr.POLYMATH_NEWS_CORROBORATE_CACHE_TTL_SEC = old_cache_ttl
        pr._NEWS_CORROBORATE_CACHE.clear()
        pr._NEWS_CORROBORATE_CACHE.update(old_store)


def test_news_corroborate_timeout_guard(monkeypatch):
    old_timeout = pr.POLYMATH_NEWS_CORROBORATE_TIMEOUT_SEC
    old_cache_flag = pr.POLYMATH_NEWS_CORROBORATE_CACHE
    old_store = dict(pr._NEWS_CORROBORATE_CACHE)
    try:
        pr.POLYMATH_NEWS_CORROBORATE_TIMEOUT_SEC = 1
        pr.POLYMATH_NEWS_CORROBORATE_CACHE = False
        pr._NEWS_CORROBORATE_CACHE.clear()

        def _fake_corroborate(headline: str, max_items: int = 12):
            return [{"title": "slow", "url": "", "outlet": "", "published": "", "summary": "", "query": ""}]

        async def _fake_wait_for(awaitable, timeout):
            if hasattr(awaitable, "close"):
                awaitable.close()
            raise asyncio.TimeoutError

        monkeypatch.setattr(pr, "_corroborate_group_via_rss", _fake_corroborate)
        monkeypatch.setattr(pr.asyncio, "wait_for", _fake_wait_for)

        rows, timed_out = asyncio.run(pr._corroborate_group_via_rss_async("느린 헤드라인", max_items=8))
        assert rows == []
        assert timed_out is True
    finally:
        pr.POLYMATH_NEWS_CORROBORATE_TIMEOUT_SEC = old_timeout
        pr.POLYMATH_NEWS_CORROBORATE_CACHE = old_cache_flag
        pr._NEWS_CORROBORATE_CACHE.clear()
        pr._NEWS_CORROBORATE_CACHE.update(old_store)
