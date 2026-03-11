# -*- coding: utf-8 -*-
"""
Verify Meta Policy System v40
=============================
전체 메타 정책 시스템 통합 검증 (Sense -> Decide -> Act -> Learn)

1. [Sense] Belief Updater: 시장 상태 인식 (VIX, Sentiment)
2. [Decide] Meta Policy: 최적 기간 전략 선택 (Short/Mid/Long)
3. [Act] Period Strategy: 선택된 전략으로 신호 생성
4. [Learn] Policy Update: 가상의 결과로 학습 시뮬레이션
"""

import pandas as pd
import yfinance as yf
from belief_updater import BeliefUpdater
from meta_policy import AdaptiveMetaPolicy
from period_strategies import PeriodStrategyManager

def run_verification():
    print("=" * 60)
    print("Meta Policy System v40 - Integration Verification")
    print("=" * 60)
    
    # 1. [Sense] 시장 상태 인식
    print("\n[1] Sense: Updating Market Belief...")
    updater = BeliefUpdater()
    try:
        # 데이터가 없어도 기본값으로 동작하도록 try-except 처리
        market_state = updater.update(force_refresh=True)
        state_dict = updater.get_state_dict()
    except Exception as e:
        print(f"Warning: Data fetch failed ({e}), using default state")
        # 테스트를 위한 더미 상태
        state_dict = {
            'regime': 'RISK_ON', 
            'vix': 14.5,
            'trend_strength': 0.02,
            'sentiment_score': 0.65
        }
    
    print(f"   Regime: {state_dict.get('regime')}")
    print(f"   VIX: {state_dict.get('vix'):.1f}")
    print(f"   Sentiment: {state_dict.get('sentiment_score'):.2f}")
    
    # 2. [Decide] 전략 선택
    print("\n[2] Decide: Selecting Best Strategy (Meta Policy)...")
    policy = AdaptiveMetaPolicy()
    
    # 가중치 선택 (소프트)
    weights = policy.select_weights(state_dict)
    print(f"   Strategy Weights: {weights}")
    
    # 최종 선택 (하드)
    selected_strategy_name = policy.select(state_dict)
    print(f"   >> SELECTED: {selected_strategy_name.upper()}")
    
    # 3. [Act] 신호 생성
    print(f"\n[3] Act: Generating Signals using {selected_strategy_name.upper()} strategy...")
    manager = PeriodStrategyManager()
    strategy = manager.get_strategy(selected_strategy_name)
    
    # 테스트 데이터 준비
    print("   Fetching sample data (AAPL, MSFT, NVDA, TSLA, GLD)...")
    tickers = ['AAPL', 'MSFT', 'NVDA', 'TSLA', 'GLD']
    price_data = {}
    try:
        for ticker in tickers:
            df = yf.download(ticker, period='6mo', progress=False, auto_adjust=True)
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            if not df.empty:
                price_data[ticker] = df
    except Exception as e:
        print(f"   Data fetch warning: {e}")
        
    if price_data:
        signals = strategy.generate_signals(price_data, state_dict)
        
        print(f"   Generated {len(signals)} signals:")
        for i, sig in enumerate(signals):
            print(f"   {i+1}. {sig.ticker}: {sig.action} (Score: {sig.score:.0f}) | Wgt: {sig.weight:.1%} | {sig.reason}")
    else:
        print("   No data available for signal generation.")

    # 4. [Learn] 학습 시뮬레이션
    print("\n[4] Learn: Simulating Feedback Loop...")
    
    # 가상 수익률: 
    # - Risk On에서 Short/Mid는 수익, Long은 보통
    # - Risk Off에서 Short는 방어, Mid/Long은 손실 가정
    
    regime = state_dict.get('regime', 'CAUTION')
    simulated_reward = 0.0
    
    if regime == 'RISK_ON':
        simulated_reward = 0.03  # +3%
        print(f"   Scenario: Bull Market (Success)")
    elif regime == 'CRISIS':
        simulated_reward = -0.05 # -5%
        print(f"   Scenario: Crisis (Fail)")
    else:
        simulated_reward = 0.01  # +1%
        print(f"   Scenario: Neutral (Small Win)")
        
    print(f"   Reward: {simulated_reward*100:.1f}%")
    
    # 정책 업데이트
    policy.update(selected_strategy_name, reward=simulated_reward)
    
    # 업데이트 후 믿음 상태 확인
    summary = policy.get_summary()
    st_info = summary.get(selected_strategy_name, {})
    print(f"   Updated Belief for {selected_strategy_name}: Mean={st_info.get('mean'):.3f} (n={st_info.get('n_selections')})")

    print("\n[OK] Meta Policy System Verification Complete")

if __name__ == "__main__":
    run_verification()
