# ============================================
# POSITION MANAGER v34 (Interactive Holding Monitor)
# ============================================
# 목적: 보유 종목의 익절/손절/타임스탑 신호 모니터링
# 실행: python position_manager_v34.py
# 입력: 대화형(Interactive) - 실행 시 종목/매수가/수량/매수일 입력
# ============================================

import os
import sys
import json
from datetime import datetime, timedelta

# Windows 인코딩 설정
if sys.platform.startswith('win'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except:
        pass

import yfinance as yf
import pandas as pd
import numpy as np

# ============================================
# ATR 계산 함수 (Unified from trading_rules_v34)
# ============================================
# [FIX] Import from trading_rules_v34 for consistency
# This ensures screener and position manager use identical ATR calculation
try:
    from trading_rules_v34 import calculate_atr
except ImportError:
    # Fallback: Local implementation if import fails
    def calculate_atr(df, period=14):
        """Standard ATR Calculation (Fallback)"""
        if df is None or len(df) < period:
            return None
        
        high = df['High']
        low = df['Low']
        close = df['Close'].shift(1)
        
        tr1 = high - low
        tr2 = (high - close).abs()
        tr3 = (low - close).abs()
        
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        atr = tr.rolling(period).mean().iloc[-1]
        
        if hasattr(atr, 'item'):
            atr = atr.item()
        
        return atr

# ============================================
# 보유 종목 데이터 저장/로드
# ============================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
POSITIONS_FILE = os.path.join(BASE_DIR, "my_positions.json")

def load_positions():
    """저장된 포지션 불러오기"""
    if os.path.exists(POSITIONS_FILE):
        with open(POSITIONS_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return []

def save_positions(positions):
    """포지션 저장"""
    try:
        from atomic_file_ops import atomic_save_json
        atomic_save_json(POSITIONS_FILE, positions)
    except Exception as e:
        print(f"저장 실패: {e}")

# ============================================
# 신호 분석 함수
# ============================================
def analyze_position(pos):
    """
    개별 포지션 분석
    반환: 신호 딕셔너리
    """
    ticker = pos['ticker']
    entry_price = pos['entry_price']
    entry_date = datetime.strptime(pos['entry_date'], '%Y-%m-%d')
    qty = pos.get('qty', 1)
    
    print(f"\n  분석 중: {ticker}...", end=" ")
    
    try:
        # 데이터 가져오기
        # [FIX D] Use non-adjusted prices to match user's actual entry price
        # Users typically input their actual trade execution price (non-adjusted)
        # Using auto_adjust=True would cause PnL errors after splits/dividends
        df = yf.download(ticker, period="3mo", progress=False, auto_adjust=False)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        
        if df is None or len(df) < 20:
            return {'ticker': ticker, 'status': 'ERROR', 'message': '데이터 부족'}
        
        # 현재가 & ATR
        current_price = df['Close'].iloc[-1]
        if hasattr(current_price, 'item'):
            current_price = current_price.item()
        
        atr = calculate_atr(df)
        if atr is None:
            atr = current_price * 0.02  # 기본값: 가격의 2%
        
        # 수익률 계산
        pnl_pct = (current_price - entry_price) / entry_price * 100
        pnl_atr = (current_price - entry_price) / atr if atr > 0 else 0
        
        # 보유일수
        days_held = (datetime.now() - entry_date).days
        
        # 고점 (매수 이후)
        df_since_entry = df[df.index >= pd.Timestamp(entry_date)]
        if not df_since_entry.empty:
            high_since_entry = df_since_entry['High'].max()
            if hasattr(high_since_entry, 'item'):
                high_since_entry = high_since_entry.item()
        else:
            high_since_entry = current_price
        
        # ============================================
        # 신호 판단
        # ============================================
        signals = []
        action = "HOLD"  # 기본: 보유
        
        # 1. 부분익절 신호 (+2 ATR 이상)
        if pnl_atr >= 2.0:
            signals.append(f"[PROFIT] +{pnl_atr:.1f} ATR 도달 - 반익절(50%) 권장")
            action = "PARTIAL_SELL"
        
        # 2. 트레일링 스탑 신호 (고점 대비 -1 ATR 하락)
        trailing_stop = high_since_entry - atr
        if current_price < trailing_stop and high_since_entry > entry_price:
            signals.append(f"[TRAIL] 고점({high_since_entry:,.0f}) 대비 -1ATR 이탈 - 전량 청산 권장")
            action = "SELL"
        
        # 3. 타임스탑 신호 (20일 이상 보유 + 1 ATR 미도달) [STAGE 1.4]
        if days_held >= 20 and pnl_atr < 1.0:
            signals.append(f"[TIME] {days_held}일 보유, +1 ATR 미달 - 데드머니 청산 권장")
            if action == "HOLD":
                action = "REVIEW"
        
        # 4. 손절 신호 (-2 ATR 이하)
        if pnl_atr <= -2.0:
            signals.append(f"[STOP] -{abs(pnl_atr):.1f} ATR 손실 - 기계적 손절 권장")
            action = "SELL"
        
        # 5. [NEW 7] 추세 훼손 이탈 (price < MA50 - 1*ATR)
        # 고정 손절보다 "추세가 깨질 때" 이탈이 안정성과 수익의 균형이 좋음
        try:
            ma50 = df['Close'].rolling(50).mean().iloc[-1]
            if hasattr(ma50, 'item'):
                ma50 = ma50.item()
            trend_break_level = ma50 - atr
            
            if current_price < trend_break_level:
                signals.append(f"[TREND] MA50({ma50:,.0f}) - ATR 이탈 - 추세 훼손 청산 권장")
                if action == "HOLD":
                    action = "SELL"
        except:
            pass  # Skip if MA50 calculation fails
        
        # 6. 정상 보유
        if not signals:
            signals.append("[OK] 정상 보유 범위")
        
        print("완료")
        
        return {
            'ticker': ticker,
            'entry_price': entry_price,
            'current_price': current_price,
            'pnl_pct': pnl_pct,
            'pnl_atr': pnl_atr,
            'atr': atr,
            'days_held': days_held,
            'high_since_entry': high_since_entry,
            'trailing_stop': trailing_stop,
            'signals': signals,
            'action': action,
            'status': 'OK'
        }
        
    except Exception as e:
        print(f"오류: {e}")
        return {'ticker': ticker, 'status': 'ERROR', 'message': str(e)}

# ============================================
# 대화형 입력 함수
# ============================================
def input_positions_interactive():
    """대화형으로 보유 종목 입력받기"""
    print("\n" + "="*60)
    print("         [보유 종목 입력 모드]")
    print("="*60)
    print("형식: 티커 매수가 수량 매수일(YYYY-MM-DD)")
    print("예시: AAPL 170.5 10 2024-12-01")
    print("      005930.KS 75000 20 2024-12-10")
    print("입력 완료 시 'done' 또는 빈 줄 입력")
    print("-"*60)
    
    positions = []
    
    while True:
        try:
            user_input = input("\n종목 입력> ").strip()
            
            if user_input.lower() in ['done', 'q', ''] or not user_input:
                break
            
            parts = user_input.split()
            
            if len(parts) < 2:
                print("  [오류] 최소 '티커 매수가' 형식으로 입력하세요.")
                continue
            
            ticker = parts[0].upper()
            
            try:
                entry_price = float(parts[1])
            except:
                print("  [오류] 매수가는 숫자로 입력하세요.")
                continue
            
            qty = int(parts[2]) if len(parts) > 2 else 1
            
            if len(parts) > 3:
                entry_date = parts[3]
                # 날짜 형식 검증
                try:
                    datetime.strptime(entry_date, '%Y-%m-%d')
                except:
                    print("  [오류] 날짜 형식: YYYY-MM-DD")
                    continue
            else:
                entry_date = datetime.now().strftime('%Y-%m-%d')
            
            positions.append({
                'ticker': ticker,
                'entry_price': entry_price,
                'qty': qty,
                'entry_date': entry_date
            })
            
            print(f"  [추가됨] {ticker} @ {entry_price:,.0f} x {qty}주 ({entry_date})")
            
        except KeyboardInterrupt:
            print("\n\n입력 취소됨.")
            break
    
    return positions

# ============================================
# 메인 실행
# ============================================
def run():
    print("\n" + "="*60)
    print("    Position Manager v34 (보유 종목 모니터)")
    print("="*60)
    print("  [1] 새로 입력 (Interactive)")
    print("  [2] 저장된 포지션 불러오기")
    print("  [3] 종료")
    print("-"*60)
    
    choice = input("선택> ").strip()
    
    if choice == '1':
        positions = input_positions_interactive()
        if positions:
            save_choice = input("\n이 포지션을 저장할까요? (y/n)> ").strip().lower()
            if save_choice == 'y':
                save_positions(positions)
                print(f"  [저장됨] {POSITIONS_FILE}")
    elif choice == '2':
        positions = load_positions()
        if not positions:
            print("\n  [알림] 저장된 포지션이 없습니다.")
            return
        print(f"\n  [로드됨] {len(positions)}개 포지션")
    else:
        print("종료합니다.")
        return
    
    if not positions:
        print("\n분석할 포지션이 없습니다.")
        return
    
    # ============================================
    # 분석 수행
    # ============================================
    print("\n" + "="*60)
    print("             [신호 분석 중...]")
    print("="*60)
    
    results = []
    for pos in positions:
        result = analyze_position(pos)
        results.append(result)
    
    # ============================================
    # 결과 출력
    # ============================================
    print("\n" + "="*60)
    print("             [분석 결과 리포트]")
    print("="*60)
    
    # 액션별 분류
    sell_list = [r for r in results if r.get('action') == 'SELL']
    partial_list = [r for r in results if r.get('action') == 'PARTIAL_SELL']
    review_list = [r for r in results if r.get('action') == 'REVIEW']
    hold_list = [r for r in results if r.get('action') == 'HOLD']
    error_list = [r for r in results if r.get('status') == 'ERROR']
    
    # 긴급 매도
    if sell_list:
        print("\n[URGENT] *** 청산 권장 종목 ***")
        print("-"*50)
        for r in sell_list:
            print(f"  {r['ticker']}: 현재가 {r['current_price']:,.0f} ({r['pnl_pct']:+.1f}%)")
            for sig in r['signals']:
                print(f"    -> {sig}")
    
    # 부분익절
    if partial_list:
        print("\n[PROFIT] *** 부분익절 권장 종목 ***")
        print("-"*50)
        for r in partial_list:
            print(f"  {r['ticker']}: 현재가 {r['current_price']:,.0f} ({r['pnl_pct']:+.1f}%)")
            for sig in r['signals']:
                print(f"    -> {sig}")
    
    # 검토 필요
    if review_list:
        print("\n[REVIEW] *** 검토 필요 종목 ***")
        print("-"*50)
        for r in review_list:
            print(f"  {r['ticker']}: 현재가 {r['current_price']:,.0f} ({r['pnl_pct']:+.1f}%), {r['days_held']}일 보유")
            for sig in r['signals']:
                print(f"    -> {sig}")
    
    # 정상 보유
    if hold_list:
        print("\n[HOLD] *** 정상 보유 종목 ***")
        print("-"*50)
        for r in hold_list:
            print(f"  {r['ticker']}: 현재가 {r['current_price']:,.0f} ({r['pnl_pct']:+.1f}%), ATR손익: {r['pnl_atr']:+.1f}")
    
    # 에러
    if error_list:
        print("\n[ERROR] *** 분석 실패 ***")
        print("-"*50)
        for r in error_list:
            print(f"  {r['ticker']}: {r.get('message', 'Unknown error')}")
    
    # 요약
    print("\n" + "="*60)
    print("                  [요약]")
    print("="*60)
    print(f"  총 종목: {len(results)}개")
    print(f"  - 청산 권장: {len(sell_list)}개")
    print(f"  - 부분익절: {len(partial_list)}개")
    print(f"  - 검토 필요: {len(review_list)}개")
    print(f"  - 정상 보유: {len(hold_list)}개")
    print(f"  - 분석 실패: {len(error_list)}개")
    print("="*60)

if __name__ == "__main__":
    run()
