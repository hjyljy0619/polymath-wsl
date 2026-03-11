# -*- coding: utf-8 -*-
"""
AI Data Quality Monitor v1.0 (역할 4: 데이터 품질 감시자)
======================================================
결측, 스플릿/배당 처리, 상장폐지, 비정상 갭, 유동성 붕괴, 지표 급변 탐지

목적:
- 고수들이 본능적으로 피하는 "데이터 함정"을 자동화
- 데이터 신뢰도 점수 산출
- 거래 금지/비중 축소 플래그

출력:
- data_quality_score: 0.0-1.0
- issues: 종목별 문제 목록
- trade_flags: 거래 제한 플래그
- summary: AI 요약

사용:
    monitor = AIDataQualityMonitor()
    result = monitor.assess_universe(tickers, price_data)
"""

import json
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from pathlib import Path
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Optional


@dataclass
class DataIssue:
    """데이터 이상 항목"""
    ticker: str
    issue_type: str  # missing, gap, delisted, split, low_liquidity, stale
    severity: str  # info, warning, critical
    detail: str
    action: str  # none, reduce_weight, exclude


@dataclass
class DataQualityReport:
    """데이터 품질 리포트"""
    assessment_date: str = field(default_factory=lambda: datetime.now().strftime('%Y-%m-%d'))
    universe_size: int = 0
    
    data_quality_score: float = 1.0  # 0.0-1.0
    issues: List[DataIssue] = field(default_factory=list)
    trade_flags: Dict[str, str] = field(default_factory=dict)
    
    excluded_tickers: List[str] = field(default_factory=list)
    reduced_weight_tickers: List[str] = field(default_factory=list)
    
    summary: str = ""
    
    def to_dict(self) -> dict:
        result = asdict(self)
        result['issues'] = [asdict(i) for i in self.issues]
        return result


class AIDataQualityMonitor:
    """
    AI 데이터 품질 감시자
    """
    
    # 임계값 설정
    THRESHOLDS = {
        'missing_rate_warning': 0.05,     # 5% 이상 결측 시 경고
        'missing_rate_critical': 0.15,    # 15% 이상 결측 시 제외
        'gap_threshold': 0.20,            # 20% 이상 갭은 비정상
        'volume_drop_threshold': 0.1,     # 평균 대비 10% 미만 거래량
        'stale_days': 5,                  # 5일 이상 가격 동일 시 stale
        'price_spike_threshold': 0.50,    # 50% 이상 급등/급락
    }
    
    def __init__(self, config_path: str = 'deployment_config.json'):
        self.config_path = Path(config_path)
        self.config = self._load_config()
    
    def _load_config(self) -> dict:
        if self.config_path.exists():
            try:
                with open(self.config_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except:
                pass
        return {}
    
    def assess_universe(self, tickers: List[str], 
                        price_data: Dict[str, pd.DataFrame] = None,
                        fetch_data: bool = True) -> DataQualityReport:
        """
        유니버스 전체 데이터 품질 평가
        
        Args:
            tickers: 종목 리스트
            price_data: 가격 데이터 (없으면 자동 fetch)
            fetch_data: 데이터 자동 수집 여부
            
        Returns:
            DataQualityReport 객체
        """
        report = DataQualityReport(universe_size=len(tickers))
        
        if price_data is None and fetch_data:
            price_data = self._fetch_price_data(tickers)
        
        if not price_data:
            report.data_quality_score = 0.0
            report.summary = "데이터 수집 실패. 거래 중단 권고."
            return report
        
        issues = []
        excluded = []
        reduced = []
        
        for ticker in tickers:
            df = price_data.get(ticker)
            if df is None or df.empty:
                issues.append(DataIssue(
                    ticker=ticker,
                    issue_type='missing',
                    severity='critical',
                    detail='No price data available',
                    action='exclude'
                ))
                excluded.append(ticker)
                continue
            
            # 각종 체크 수행
            ticker_issues = self._check_ticker(ticker, df)
            issues.extend(ticker_issues)
            
            # 액션 분류
            for issue in ticker_issues:
                if issue.action == 'exclude':
                    if ticker not in excluded:
                        excluded.append(ticker)
                elif issue.action == 'reduce_weight':
                    if ticker not in reduced and ticker not in excluded:
                        reduced.append(ticker)
        
        # 품질 점수 계산
        quality_score = self._calculate_quality_score(len(tickers), len(excluded), len(reduced), issues)
        
        # 거래 플래그 생성
        trade_flags = {}
        for ticker in excluded:
            trade_flags[ticker] = "EXCLUDE"
        for ticker in reduced:
            trade_flags[ticker] = "REDUCE_50%"
        
        report.issues = issues
        report.data_quality_score = quality_score
        report.excluded_tickers = excluded
        report.reduced_weight_tickers = reduced
        report.trade_flags = trade_flags
        report.summary = self._generate_summary(quality_score, len(excluded), len(reduced), len(tickers))
        
        # 저장
        self._save_report(report)
        
        return report
    
    def _fetch_price_data(self, tickers: List[str]) -> Dict[str, pd.DataFrame]:
        """가격 데이터 수집"""
        try:
            import yfinance as yf
            
            data = {}
            for ticker in tickers[:50]:  # 최대 50개
                try:
                    df = yf.download(ticker, period='6mo', progress=False, auto_adjust=True)
                    if not df.empty:
                        data[ticker] = df
                except:
                    pass
            
            return data
        except Exception as e:
            print(f"[DataQuality] Fetch error: {e}")
            return {}
    
    def _check_ticker(self, ticker: str, df: pd.DataFrame) -> List[DataIssue]:
        """개별 종목 데이터 체크"""
        issues = []
        
        # 1. 결측 체크
        if 'Close' in df.columns:
            close = df['Close']
            missing_rate = close.isna().sum() / len(close)
            
            if missing_rate > self.THRESHOLDS['missing_rate_critical']:
                issues.append(DataIssue(
                    ticker=ticker,
                    issue_type='missing',
                    severity='critical',
                    detail=f'Missing rate {missing_rate*100:.1f}% (>{self.THRESHOLDS["missing_rate_critical"]*100}%)',
                    action='exclude'
                ))
            elif missing_rate > self.THRESHOLDS['missing_rate_warning']:
                issues.append(DataIssue(
                    ticker=ticker,
                    issue_type='missing',
                    severity='warning',
                    detail=f'Missing rate {missing_rate*100:.1f}%',
                    action='reduce_weight'
                ))
        
        # 2. 비정상 갭 체크
        if 'Close' in df.columns:
            close = df['Close'].dropna()
            if len(close) > 1:
                returns = close.pct_change().dropna()
                max_gap = returns.abs().max()
                
                if max_gap > self.THRESHOLDS['gap_threshold']:
                    gap_date = returns.abs().idxmax()
                    issues.append(DataIssue(
                        ticker=ticker,
                        issue_type='gap',
                        severity='warning',
                        detail=f'Abnormal gap {max_gap*100:.1f}% on {gap_date}',
                        action='reduce_weight'
                    ))
        
        # 3. 낮은 유동성 체크
        if 'Volume' in df.columns:
            volume = df['Volume'].dropna()
            if len(volume) > 20:
                avg_volume = volume.mean()
                recent_volume = volume.tail(5).mean()
                
                if recent_volume < avg_volume * self.THRESHOLDS['volume_drop_threshold']:
                    issues.append(DataIssue(
                        ticker=ticker,
                        issue_type='low_liquidity',
                        severity='warning',
                        detail=f'Recent volume {recent_volume/avg_volume*100:.0f}% of average',
                        action='reduce_weight'
                    ))
        
        # 4. Stale 데이터 체크 (가격 변동 없음)
        if 'Close' in df.columns:
            close = df['Close'].dropna().tail(self.THRESHOLDS['stale_days'])
            if len(close) == self.THRESHOLDS['stale_days']:
                if close.nunique() == 1:
                    issues.append(DataIssue(
                        ticker=ticker,
                        issue_type='stale',
                        severity='critical',
                        detail=f'No price change for {self.THRESHOLDS["stale_days"]} days (possible delisting)',
                        action='exclude'
                    ))
        
        # 5. 급등/급락 체크
        if 'Close' in df.columns:
            close = df['Close'].dropna()
            if len(close) > 5:
                recent_return = (close.iloc[-1] / close.iloc[-5]) - 1
                
                if abs(recent_return) > self.THRESHOLDS['price_spike_threshold']:
                    direction = "급등" if recent_return > 0 else "급락"
                    issues.append(DataIssue(
                        ticker=ticker,
                        issue_type='spike',
                        severity='warning',
                        detail=f'5-day {direction} {recent_return*100:.1f}%',
                        action='reduce_weight'
                    ))
        
        return issues
    
    def _calculate_quality_score(self, total: int, excluded: int, reduced: int, issues: List[DataIssue]) -> float:
        """품질 점수 계산"""
        if total == 0:
            return 0.0
        
        # 기본 점수
        base_score = 1.0
        
        # 제외 종목 페널티 (심각)
        base_score -= (excluded / total) * 0.5
        
        # 비중 축소 페널티 (중간)
        base_score -= (reduced / total) * 0.2
        
        # 심각도별 페널티
        critical_count = sum(1 for i in issues if i.severity == 'critical')
        warning_count = sum(1 for i in issues if i.severity == 'warning')
        
        base_score -= min(critical_count * 0.02, 0.2)
        base_score -= min(warning_count * 0.01, 0.1)
        
        return max(0.0, min(1.0, base_score))
    
    def _generate_summary(self, score: float, excluded: int, reduced: int, total: int) -> str:
        """요약 생성"""
        if score >= 0.9:
            status = "✅ 데이터 품질 양호"
        elif score >= 0.7:
            status = "⚠️ 데이터 품질 주의"
        else:
            status = "⛔ 데이터 품질 불량"
        
        return (f"{status} (점수: {score*100:.0f}점)\n"
                f"- 전체 {total}개 종목 중 {excluded}개 제외, {reduced}개 비중 축소\n"
                f"- {total - excluded - reduced}개 종목 정상 거래 가능")
    
    def _save_report(self, report: DataQualityReport):
        """리포트 저장"""
        try:
            path = Path('data_quality_report.json')
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(report.to_dict(), f, indent=2, ensure_ascii=False)
        except:
            pass
    
    def get_trading_restrictions(self) -> Dict[str, str]:
        """현재 거래 제한 목록 조회"""
        try:
            path = Path('data_quality_report.json')
            if path.exists():
                with open(path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                return data.get('trade_flags', {})
        except:
            pass
        return {}


# === Test ===
if __name__ == "__main__":
    print("=" * 60)
    print("AI Data Quality Monitor v1.0 - Test")
    print("=" * 60)
    
    monitor = AIDataQualityMonitor()
    
    # Mock 테스트 (yfinance 없이)
    print("\n[1] Testing with mock data...")
    
    # Mock DataFrame
    import pandas as pd
    mock_data = {
        'AAPL': pd.DataFrame({
            'Close': [150 + i*0.5 for i in range(100)],
            'Volume': [1000000 + i*1000 for i in range(100)]
        }),
        'BAD_STOCK': pd.DataFrame({
            'Close': [100] * 5 + [np.nan] * 20 + [100] * 75,  # stale + missing
            'Volume': [10000] * 100
        })
    }
    
    report = monitor.assess_universe(['AAPL', 'BAD_STOCK', 'MISSING'], 
                                      price_data=mock_data, 
                                      fetch_data=False)
    
    print(f"\n[2] Results:")
    print(f"   Quality Score: {report.data_quality_score*100:.0f}%")
    print(f"   Summary: {report.summary}")
    
    print(f"\n[3] Issues ({len(report.issues)}):")
    for issue in report.issues:
        print(f"   [{issue.severity.upper()}] {issue.ticker}: {issue.issue_type} - {issue.detail}")
    
    print(f"\n[4] Trade Flags:")
    for ticker, flag in report.trade_flags.items():
        print(f"   {ticker}: {flag}")
    
    print("\n[OK] AI Data Quality Monitor Ready")
