import sys
from pathlib import Path


backend_path = Path(__file__).parent.parent
sys.path.append(str(backend_path))

from polymath.news_brief_style_gate import enforce_news_brief_style_gate, evaluate_news_brief_style


def _sample_summary(*, include_headline: str = "브렌트유 급등", numbered_dot: bool = False) -> str:
    mark = "." if numbered_dot else ")"
    return (
        "## 오늘 3줄 요약\n\n"
        f"1{mark} 유가와 금리 변수의 동시 변화를 확인합니다.\n\n"
        f"2{mark} 정책 발표 원문이 시장 반응과 일치하는지 확인합니다.\n\n"
        f"3{mark} 관찰/행동 구분을 먼저 정리하고 대응합니다.\n\n"
        "## 핵심 뉴스 3건\n\n"
        f"1) [경제] {include_headline}\n"
        "- 핵심 사실: 브렌트유 선물이 단기 급등했습니다.\n"
        "- 왜 중요: 원가와 물가 기대에 직접 반영됩니다.\n"
        "- 오늘 볼 지표: 유가·달러 동행 여부를 확인합니다.\n"
        "- 한줄 결론: 추격보다 확인 우선이 유리합니다.\n\n"
        "2) [국제] 미 국채금리 상승\n"
        "- 핵심 사실: 장기물 금리가 올랐습니다.\n"
        "- 왜 중요: 달러 강세와 위험자산 할인율에 영향이 큽니다.\n"
        "- 오늘 볼 지표: 10년물 금리와 달러지수를 확인합니다.\n"
        "- 한줄 결론: 금리 고점 확인 전까지 보수적으로 접근합니다.\n\n"
        "3) [과학/기술] HBM 수요 확대\n"
        "- 핵심 사실: 메모리 수요 확대 기대가 유지됩니다.\n"
        "- 왜 중요: 반도체 밸류에이션 재평가의 핵심 변수입니다.\n"
        "- 오늘 볼 지표: 관련 기업 가이던스와 공급 일정입니다.\n"
        "- 한줄 결론: 실수요 확인 전에는 변동성 관리가 우선입니다.\n\n"
        "## 오늘 액션 3개\n\n"
        f"1{mark} 유가·달러·금리 동행 여부를 먼저 확인합니다.\n\n"
        f"2{mark} 근거가 약한 이슈는 관찰로 분류합니다.\n\n"
        f"3{mark} 공식 발표/정정 여부를 재확인합니다.\n"
    )


def test_evaluate_news_brief_style_ok_on_valid_summary():
    summary = _sample_summary()
    report = evaluate_news_brief_style(summary, important_headlines=["브렌트유 급등"], require_important=True)
    assert report["ok"] is True
    assert report["missing_sections"] == []
    assert report["banned_hits"] == []
    assert report["missing_important_headlines"] == []


def test_enforce_news_brief_style_gate_applies_fallback_on_banned_phrase():
    bad = _sample_summary() + "\n추가 근거 확인 필요\n"
    fallback = _sample_summary(include_headline="브렌트유 급등")
    out, report = enforce_news_brief_style_gate(
        bad,
        fallback_text=fallback,
        important_headlines=["브렌트유 급등"],
        require_important=True,
    )
    assert out.strip() == fallback.strip()
    assert report["ok"] is True
    assert report["fallback_applied"] is True
    assert "추가 근거 확인 필요" in (report.get("primary", {}) or {}).get("banned_hits", [])


def test_enforce_news_brief_style_gate_fails_when_important_headline_missing():
    summary = _sample_summary(include_headline="유가 동향 점검")
    missing_headline = "유럽 은행 스트레스 테스트 실패"
    out, report = enforce_news_brief_style_gate(
        summary,
        fallback_text=summary,
        important_headlines=[missing_headline],
        require_important=True,
    )
    assert out.strip() == summary.strip()
    assert report["ok"] is False
    assert report["fallback_applied"] is False
    assert missing_headline in (report.get("primary", {}) or {}).get("missing_important_headlines", [])


def test_evaluate_news_brief_style_accepts_dot_numbering():
    summary = _sample_summary(numbered_dot=True)
    report = evaluate_news_brief_style(summary, important_headlines=["브렌트유 급등"], require_important=True)
    assert report["ok"] is True


def test_evaluate_news_brief_style_accepts_watch_news_header():
    summary = _sample_summary().replace("## 핵심 뉴스 3건", "## 관찰 뉴스 3건")
    report = evaluate_news_brief_style(summary, important_headlines=["브렌트유 급등"], require_important=True)
    assert report["ok"] is True
