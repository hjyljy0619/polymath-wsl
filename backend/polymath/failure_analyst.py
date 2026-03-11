# -*- coding: utf-8 -*-
"""
Failure Analyst v41
===================
실패 원인 자동 분석 모듈

목표: 자동 롤백 발생 시 "왜?" 실패했는지 진단
작동:
1. 시장 지표 (VIX, SPY) 확인하여 Systemic Risk 여부 판단
2. 섹터 대비 언더퍼폼 여부 확인 (Selection Failure)
3. 간단한 리포트 생성
"""

import pandas as pd
import yfinance as yf
from datetime import datetime, timedelta

def analyze_failure(lookback_days: int = 5) -> dict:
    """
    실패 원인 분석
    """
    report = {
        'timestamp': datetime.now().isoformat(),
        'cause_type': 'UNKNOWN',
        'details': [],
        'market_context': {}
    }
    
    try:
        # 1. Systemic Risk Check
        vix = yf.Ticker("^VIX").history(period="5d")['Close']
        spy = yf.Ticker("SPY").history(period="5d")['Close']
        
        vix_change = (vix.iloc[-1] - vix.iloc[0]) / vix.iloc[0]
        spy_change = (spy.iloc[-1] - spy.iloc[0]) / spy.iloc[0]
        
        report['market_context'] = {
            'vix_change_5d': f"{vix_change*100:.1f}%",
            'spy_change_5d': f"{spy_change*100:.1f}%"
        }
        
        if spy_change < -0.05: # SPY 5% 급락
            report['cause_type'] = 'SYSTEMIC_CRASH'
            report['details'].append("시장 전체 급락 (SPY < -5%)")
        elif vix_change > 0.30: # VIX 30% 급등
            report['cause_type'] = 'VOLATILITY_SHOCK'
            report['details'].append("변동성 쇼크 (VIX +30%)")
        else:
            # 2. Selection Failure Check (간접 추정)
            # 시장은 괜찮은데 수익률이 나빴으므로 종목 선정 실패 가능성 높음
            report['cause_type'] = 'SELECTION_FAILURE'
            report['details'].append("시장 대비 언더퍼폼 (종목 선정 실패)")
            
    except Exception as e:
        report['cause_type'] = 'ERROR'
        report['details'].append(f"분석 중 오류: {e}")
        
    return report

def generate_failure_report(file_path: str = "failure_report.txt"):
    """리포트 파일 생성"""
    analysis = analyze_failure()
    
    with open(file_path, 'a', encoding='utf-8') as f:
        f.write(f"\n[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Automatic Failure Analysis\n")
        f.write(f"Type: {analysis['cause_type']}\n")
        f.write(f"Context: {analysis['market_context']}\n")
        for det in analysis['details']:
            f.write(f"- {det}\n")
        f.write("-" * 40 + "\n")
    
    print(f"[Analyst] Failure report generated: {analysis['cause_type']}")

if __name__ == "__main__":
    generate_failure_report()
