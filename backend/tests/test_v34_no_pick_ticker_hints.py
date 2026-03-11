import sys
from pathlib import Path


backend_path = Path(__file__).parent.parent
sys.path.append(str(backend_path))

from api.polymathpro_router import _extract_v34_no_pick_ticker_hints


def test_extract_v34_no_pick_ticker_hints_from_company_names():
    news_items = [
        {"title": "삼성전자, AI 반도체 투자 확대", "summary": "메모리 수요 회복 기대"},
        {"title": "NVIDIA 실적 발표 임박", "summary": "데이터센터 수요 강세"},
    ]
    tickers, evidence = _extract_v34_no_pick_ticker_hints(news_items, focus="반도체", limit=4)
    assert "005930.KS" in tickers
    assert "NVDA" in tickers
    assert any("005930.KS" in line for line in evidence)


def test_extract_v34_no_pick_ticker_hints_from_explicit_symbols():
    news_items = [
        {"title": "AAPL 실적 가이던스 상향", "summary": "공급망 정상화"},
        {"title": "MSFT 클라우드 성장", "summary": "기업 수요 견조"},
    ]
    tickers, _evidence = _extract_v34_no_pick_ticker_hints(news_items, focus="미국 증시", limit=2)
    assert "AAPL" in tickers or "MSFT" in tickers


def test_extract_v34_no_pick_ticker_hints_ignores_noise():
    news_items = [
        {"title": "오늘 날씨와 축제 소식", "summary": "시장 관련 근거 없음"},
    ]
    tickers, evidence = _extract_v34_no_pick_ticker_hints(news_items, focus="일반", limit=4)
    assert tickers == []
    assert evidence == []
