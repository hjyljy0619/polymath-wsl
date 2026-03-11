# -*- coding: utf-8 -*-
"""
AI Deep-Dive Analysis Module v1.0
=================================
스크리너 후보군(Top K)에 대해 GPT-4 기반 심층 분석 수행

아키텍처:
1. StockDataBundle - 종목별 데이터 패킷 생성 (RAG용)
2. AIDeepDiveAnalyzer - LLM 분석 + 구조화 출력
3. AnalysisGuardrail - 환각 방지 + 신뢰도 검증
4. DeepDiveReport - 상세 리포트 생성

자동화 수준: 하이브리드
- 상세 리포트 생성 (사용자가 읽고 결정)
- 신뢰도 낮은 종목 경고 표시
- Shadow PnL 백그라운드 기록
"""

import json
import os
import hashlib
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field, asdict
import pandas as pd
import numpy as np

# ============================================================================
# 1. 구조화 출력 스키마 (데이터 클래스)
# ============================================================================

@dataclass
class Catalyst:
    """촉매 이벤트"""
    type: str  # 'short', 'mid', 'long'
    event: str
    date: str = ""
    impact: str = ""  # 'positive', 'negative', 'neutral'

@dataclass
class Risk:
    """리스크 요소"""
    category: str  # '경쟁', '규제', '매크로', '밸류에이션', '실적', '기술'
    description: str
    severity: str = "medium"  # 'low', 'medium', 'high'

@dataclass 
class ValuationView:
    """밸류에이션 평가"""
    current_pe: float = 0.0
    current_ps: float = 0.0
    historical_band: str = "중간"  # '저점', '중간', '고점'
    peer_comparison: str = ""
    verdict: str = "fair"  # 'undervalued', 'fair', 'overvalued'

@dataclass
class DeepDiveResult:
    """AI 심층 분석 결과"""
    ticker: str
    company_name: str = ""
    analysis_date: str = field(default_factory=lambda: datetime.now().strftime('%Y-%m-%d'))
    
    # 핵심 분석
    thesis: str = ""  # 한 줄 투자논리
    thesis_detail: str = ""  # 상세 투자논리 (기존)
    full_report: str = ""  # [NEW] 상세 종목 분석 리포트 (Gemini Native Style)
    catalysts: List[Catalyst] = field(default_factory=list)
    risks: List[Risk] = field(default_factory=list)
    invalidation: str = ""  # 반증 조건
    
    # 밸류에이션
    valuation: ValuationView = field(default_factory=ValuationView)
    
    # 타이밍
    timing: str = ""  # '진입 적기', '분할 매수', '관망', '매도 권고'
    timing_reason: str = ""
    
    # 점수/신뢰도
    score: int = 0  # 0-100
    confidence: float = 0.0  # 0.0-1.0
    abstain: bool = False  # 데이터 부족 시 True
    abstain_reason: str = ""
    
    # [2순위 신규] 체크리스트 신호 (구조화된 숫자+근거+confidence)
    # 고수의 체크리스트를 시스템 입력으로 사용
    # AI 결론(추천)은 참고용만, 실제 로직에는 이 신호만 사용
    checklist_signals: dict = field(default_factory=lambda: {
        'growth': {'score': 0, 'basis': '', 'confidence': 0.0},
        'profitability': {'score': 0, 'basis': '', 'confidence': 0.0},
        'financial_health': {'score': 0, 'basis': '', 'confidence': 0.0},
        'valuation': {'score': 0, 'basis': '', 'confidence': 0.0},
        'industry_outlook': {'score': 0, 'basis': '', 'confidence': 0.0},
        'risk_events': {'score': 0, 'basis': '', 'confidence': 0.0},
        'counter_thesis': {'score': 0, 'basis': '', 'confidence': 0.0}
    })
    
    # 메타데이터
    sources: List[str] = field(default_factory=list)
    screener_rank: int = 0
    screener_score: float = 0.0
    data_hash: str = ""
    is_fallback: bool = False  # [5-1 Fix] Fallback 분석 결과 플래그 (Top Picks 제외용)
    
    # [P1-1 Fix] 주장-근거 구조 (헌법 2.1 - 데이터 번들 밖 사실 생성 금지)
    # claims: [{claim: str, evidence_paths: [str], severity: str}]
    # evidence_paths는 data_bundle 내 경로만 허용 (예: 'price.last_close', 'fundamentals.revenue_yoy')
    claims: List[dict] = field(default_factory=list)
    
    # [2순위 신규] AI 결론은 참고용 경고
    _recommendation_warning: str = "AI 결론(recommendation)은 참고용입니다. 선정/승격/매매 로직에 직접 사용 금지."
    
    def to_dict(self) -> dict:
        """딕셔너리 변환 (JSON 저장용)"""
        result = asdict(self)
        result['catalysts'] = [asdict(c) for c in self.catalysts]
        result['risks'] = [asdict(r) for r in self.risks]
        result['valuation'] = asdict(self.valuation)
        return result
    
    @property
    def confidence_level(self) -> str:
        """신뢰도 레벨 (경고 표시용)"""
        if self.confidence >= 0.8:
            return "HIGH"
        elif self.confidence >= 0.6:
            return "MEDIUM"
        else:
            return "LOW"


# ============================================================================
# 2. StockDataBundle - 데이터 패킷 생성기
# ============================================================================

class StockDataBundle:
    """
    종목별 RAG 데이터 패킷 생성
    
    LLM에게 제공할 모든 맥락 정보를 수집하여 구조화합니다.
    """
    
    def __init__(self, cache_dir: str = 'ai_analysis_cache'):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(exist_ok=True)
        self.cache_ttl_hours = 24
    
    def collect(self, ticker: str, 
                screener_data: dict = None,
                force_refresh: bool = False) -> dict:
        """
        종목 데이터 번들 수집
        
        Args:
            ticker: 종목 심볼
            screener_data: 스크리너에서 전달된 데이터 (점수, 기여 피처 등)
            force_refresh: 캐시 무시하고 새로 수집
            
        Returns:
            데이터 번들 딕셔너리
        """
        # 캐시 확인
        cache_path = self.cache_dir / f"{ticker}_{datetime.now().strftime('%Y%m%d')}.json"
        if not force_refresh and cache_path.exists():
            try:
                with open(cache_path, 'r', encoding='utf-8') as f:
                    cached = json.load(f)
                    cache_age = datetime.now() - datetime.fromisoformat(cached.get('collected_at', '2000-01-01'))
                    if cache_age.total_seconds() < self.cache_ttl_hours * 3600:
                        print(f"[DataBundle] Using cached data for {ticker}")
                        return cached
            except Exception:
                pass
        
        print(f"[DataBundle] Collecting data for {ticker}...")
        
        bundle = {
            'ticker': ticker,
            'collected_at': datetime.now().isoformat(),
            'price': self._collect_price_data(ticker),
            'fundamentals': self._collect_fundamentals(ticker),
            'valuation': self._collect_valuation(ticker),
            'events': self._collect_events(ticker),
            'risks': self._collect_risk_factors(ticker),
            'screener_context': screener_data or {},
            'data_quality': {}
        }
        
        # 데이터 품질 평가
        bundle['data_quality'] = self._assess_data_quality(bundle)
        bundle['data_hash'] = self._compute_hash(bundle)
        
        # 캐시 저장
        try:
            with open(cache_path, 'w', encoding='utf-8') as f:
                json.dump(bundle, f, indent=2, ensure_ascii=False, default=str)
        except Exception as e:
            print(f"[DataBundle] Cache save failed: {e}")
        
        return bundle
    
    def _collect_price_data(self, ticker: str) -> dict:
        """가격 데이터 수집 (yfinance)"""
        try:
            import yfinance as yf
            
            stock = yf.Ticker(ticker)
            hist = stock.history(period='1y')
            
            if hist.empty:
                return {'error': 'No price data', 'available': False}
            
            close = hist['Close']
            
            # 수익률 계산
            ret_1m = (close.iloc[-1] / close.iloc[-22] - 1) if len(close) > 22 else 0
            ret_3m = (close.iloc[-1] / close.iloc[-66] - 1) if len(close) > 66 else 0
            ret_6m = (close.iloc[-1] / close.iloc[-132] - 1) if len(close) > 132 else 0
            ret_1y = (close.iloc[-1] / close.iloc[0] - 1) if len(close) > 200 else 0
            
            # 변동성
            daily_ret = close.pct_change().dropna()
            volatility = daily_ret.std() * np.sqrt(252)
            
            # MDD
            peak = close.cummax()
            drawdown = (close - peak) / peak
            mdd = drawdown.min()
            
            # 추세 (이동평균)
            ma20 = close.rolling(20).mean().iloc[-1] if len(close) >= 20 else close.iloc[-1]
            ma50 = close.rolling(50).mean().iloc[-1] if len(close) >= 50 else close.iloc[-1]
            ma200 = close.rolling(200).mean().iloc[-1] if len(close) >= 200 else close.iloc[-1]
            
            current_price = close.iloc[-1]
            
            return {
                'available': True,
                'current_price': round(current_price, 2),
                'returns': {
                    '1m': round(ret_1m * 100, 2),
                    '3m': round(ret_3m * 100, 2),
                    '6m': round(ret_6m * 100, 2),
                    '1y': round(ret_1y * 100, 2)
                },
                'volatility': round(volatility * 100, 2),
                'mdd': round(mdd * 100, 2),
                'trend': {
                    'above_ma20': current_price > ma20,
                    'above_ma50': current_price > ma50,
                    'above_ma200': current_price > ma200,
                    'ma20': round(ma20, 2),
                    'ma50': round(ma50, 2),
                    'ma200': round(ma200, 2)
                },
                'volume_avg_20d': int(hist['Volume'].tail(20).mean()) if 'Volume' in hist.columns else 0
            }
            
        except Exception as e:
            return {'error': str(e), 'available': False}
    
    def _collect_fundamentals(self, ticker: str) -> dict:
        """펀더멘털 데이터 수집"""
        try:
            import yfinance as yf
            
            stock = yf.Ticker(ticker)
            info = stock.info
            
            return {
                'available': True,
                'sector': info.get('sector', 'Unknown'),
                'industry': info.get('industry', 'Unknown'),
                'market_cap': info.get('marketCap', 0),
                'market_cap_formatted': self._format_market_cap(info.get('marketCap', 0)),
                'revenue_growth': info.get('revenueGrowth', 0),
                'earnings_growth': info.get('earningsGrowth', 0),
                'profit_margin': info.get('profitMargins', 0),
                'operating_margin': info.get('operatingMargins', 0),
                'roe': info.get('returnOnEquity', 0),
                'roa': info.get('returnOnAssets', 0),
                'debt_to_equity': info.get('debtToEquity', 0),
                'current_ratio': info.get('currentRatio', 0),
                'free_cash_flow': info.get('freeCashflow', 0),
                'dividend_yield': info.get('dividendYield', 0)
            }
            
        except Exception as e:
            return {'error': str(e), 'available': False}
    
    def _collect_valuation(self, ticker: str) -> dict:
        """밸류에이션 데이터 수집"""
        try:
            import yfinance as yf
            
            stock = yf.Ticker(ticker)
            info = stock.info
            
            pe = info.get('trailingPE', 0) or info.get('forwardPE', 0)
            ps = info.get('priceToSalesTrailing12Months', 0)
            pb = info.get('priceToBook', 0)
            ev_ebitda = info.get('enterpriseToEbitda', 0)
            peg = info.get('pegRatio', 0)
            
            return {
                'available': True,
                'pe_ratio': round(pe, 2) if pe else None,
                'forward_pe': round(info.get('forwardPE', 0), 2) if info.get('forwardPE') else None,
                'ps_ratio': round(ps, 2) if ps else None,
                'pb_ratio': round(pb, 2) if pb else None,
                'ev_ebitda': round(ev_ebitda, 2) if ev_ebitda else None,
                'peg_ratio': round(peg, 2) if peg else None,
                'target_price': info.get('targetMeanPrice', None),
                'analyst_rating': info.get('recommendationKey', 'none')
            }
            
        except Exception as e:
            return {'error': str(e), 'available': False}
    
    def _collect_events(self, ticker: str) -> dict:
        """이벤트/일정 수집"""
        try:
            import yfinance as yf
            
            stock = yf.Ticker(ticker)
            calendar = stock.calendar
            
            events = {
                'available': True,
                'earnings_date': None,
                'ex_dividend_date': None,
                'news_headlines': []
            }
            
            # 실적 발표일
            if calendar is not None:
                # [Fix] yfinance calendar type safety (DataFrame vs Dict)
                is_df = isinstance(calendar, pd.DataFrame)
                is_dict = isinstance(calendar, dict)
                
                has_data = False
                if is_df:
                    has_data = not calendar.empty
                elif is_dict:
                    has_data = bool(calendar)  # Empty dict is False
                
                if has_data:
                    # Case 1: DataFrame (Official yfinance)
                    if is_df and 'Earnings Date' in calendar.index:
                        earnings = calendar.loc['Earnings Date']
                        if isinstance(earnings, pd.Series):
                            events['earnings_date'] = str(earnings.iloc[0]) if len(earnings) > 0 else None
                        else:
                            events['earnings_date'] = str(earnings) if earnings else None
                            
                    # Case 2: Dictionary (Unofficial/patched yfinance)
                    elif is_dict and 'Earnings Date' in calendar:
                        earnings = calendar['Earnings Date']
                        # Handle list vs value
                        if isinstance(earnings, list) and len(earnings) > 0:
                             events['earnings_date'] = str(earnings[0])
                        else:
                             events['earnings_date'] = str(earnings)
            
            # 뉴스 헤드라인 (Top 5)
            try:
                news = stock.news
                if news:
                    events['news_headlines'] = [
                        {
                            'title': n.get('title', ''),
                            'publisher': n.get('publisher', ''),
                            'date': datetime.fromtimestamp(n.get('providerPublishTime', 0)).strftime('%Y-%m-%d')
                        }
                        for n in news[:5]
                    ]
            except Exception:
                pass
            
            return events
            
        except Exception as e:
            return {'error': str(e), 'available': False}
    
    def _collect_risk_factors(self, ticker: str) -> dict:
        """리스크 요소 수집 (기본 구조)"""
        # 실제 구현에서는 뉴스 분석, 섹터 리스크 DB 등을 활용
        return {
            'available': True,
            'sector_risk': 'medium',
            'macro_sensitivity': 'medium',
            'liquidity_risk': 'low',
            'regulatory_risk': 'low',
            'notes': 'Risk factors require manual review or news API integration'
        }
    
    def _assess_data_quality(self, bundle: dict) -> dict:
        """데이터 품질 평가"""
        quality = {
            'overall': 'good',
            'missing_fields': [],
            'stale_data': False
        }
        
        # 필수 데이터 체크
        if not bundle['price'].get('available'):
            quality['missing_fields'].append('price')
        if not bundle['fundamentals'].get('available'):
            quality['missing_fields'].append('fundamentals')
        if not bundle['valuation'].get('available'):
            quality['missing_fields'].append('valuation')
        
        # 품질 레벨 결정
        if len(quality['missing_fields']) >= 2:
            quality['overall'] = 'poor'
        elif len(quality['missing_fields']) == 1:
            quality['overall'] = 'fair'
        
        return quality
    
    def _compute_hash(self, bundle: dict) -> str:
        """데이터 해시 (캐시 및 재현성용)"""
        content = json.dumps(bundle, sort_keys=True, default=str)
        return hashlib.sha256(content.encode()).hexdigest()[:12]
    
    def _format_market_cap(self, value: float) -> str:
        """시가총액 포맷팅"""
        if value >= 1e12:
            return f"${value/1e12:.1f}T"
        elif value >= 1e9:
            return f"${value/1e9:.1f}B"
        elif value >= 1e6:
            return f"${value/1e6:.1f}M"
        else:
            return f"${value:,.0f}"


# ============================================================================
# 3. AIDeepDiveAnalyzer - LLM 분석 엔진
# ============================================================================

class AIDeepDiveAnalyzer:
    """
    OpenAI GPT-4 기반 심층 분석 엔진
    
    데이터 번들을 입력으로 받아 구조화된 투자 분석을 생성합니다.
    """
    
    # 분석 프롬프트 템플릿
    SYSTEM_PROMPT = """You are an expert investment analyst providing structured stock analysis.
Your analysis must be:
1. Based ONLY on the provided data - no hallucination
2. Objective and balanced (cover both opportunities and risks)
3. Actionable with clear timing guidance
4. Conservative when data is insufficient

CRITICAL RULES:
- If data is insufficient, set "abstain": true and explain why
- Never predict specific price targets
- Always cite which data point supports each claim
- Express uncertainty when appropriate"""

    ANALYSIS_PROMPT_TEMPLATE = """Analyze the following stock and provide a structured investment assessment.

## Stock Data Bundle
{data_bundle}

## Required Output Format (JSON)
{{
    "thesis": "One-line investment thesis in Korean",
    "thesis_detail": "Detailed investment thesis (2-3 sentences) in Korean",
    "full_report": "A comprehensive, professional investment report in Korean. Use markdown with headers (###). Include detailed analysis of the Business, Investment Logic, Key Risks, and technical/fundamental assessment. Write as if you are a top-tier equity analyst explaining this stock to a portfolio manager. Be verbose and detailed.",
    "catalysts": [
        {{"type": "short|mid|long", "event": "description", "date": "YYYY-MM or N/A", "impact": "positive|negative|neutral"}}
    ],
    "risks": [
        {{"category": "경쟁|규제|매크로|밸류에이션|실적|기술", "description": "description", "severity": "low|medium|high"}}
    ],
    "invalidation": "Condition that would invalidate the thesis in Korean",
    "valuation_view": {{
        "historical_band": "저점|중간|고점",
        "peer_comparison": "comparison note",
        "verdict": "undervalued|fair|overvalued"
    }},
    "timing": "진입 적기|분할 매수|관망|매도 권고",
    "timing_reason": "Reason for timing recommendation in Korean",
    "score": 0-100,
    "confidence": 0.0-1.0,
    "abstain": false,
    "abstain_reason": "",
    
    "checklist_signals": {{
        "growth": {{"score": 0-10, "basis": "Brief evidence from data (e.g., 'Revenue +25% YoY')", "confidence": 0.0-1.0}},
        "profitability": {{"score": 0-10, "basis": "Brief evidence (e.g., 'ROE 18%, margin expanding')", "confidence": 0.0-1.0}},
        "financial_health": {{"score": 0-10, "basis": "Brief evidence (e.g., 'D/E 0.3, strong FCF')", "confidence": 0.0-1.0}},
        "valuation": {{"score": 0-10, "basis": "Brief evidence (e.g., 'PER 15x vs sector 22x')", "confidence": 0.0-1.0}},
        "industry_outlook": {{"score": 0-10, "basis": "Brief assessment (e.g., 'AI chip demand surge')", "confidence": 0.0-1.0}},
        "risk_events": {{"score": 0-10, "basis": "Key risks (e.g., 'China tariff risk - HIGH')", "confidence": 0.0-1.0}},
        "counter_thesis": {{"score": 0-10, "basis": "Main bear case (e.g., 'Competition may compress margins')", "confidence": 0.0-1.0}}
    }},
    
    "_recommendation_warning": "This AI conclusion is for REFERENCE ONLY. Do NOT use directly in selection/promotion/trading logic."
}}

IMPORTANT:
- checklist_signals scores are 0-10 (0=very bad, 5=neutral, 10=excellent)
- Each signal must have a brief 'basis' citing specific data from the bundle
- 'confidence' indicates how certain you are about this assessment (0.0-1.0)

Respond with ONLY the JSON object, no markdown formatting (except inside the 'full_report' string)."""

    TOP_PICK_PROMPT_TEMPLATE = """You are a Lead Portfolio Manager. Review the summaries of the top candidate stocks below and select the single BEST investment opportunity ("One Pick").

## Candidate Summaries
{candidates_text}

## Task
Select ONE top pick and write a detailed recommendation letter in Korean.

## Required Output Format (Markdown)
**[TICKER] 종목명** - 최선호주 선정

### 1. 선정 배경 (Investment Thesis)
(Detailed explanation of why this stock is the best choice among the candidates. Compare it with others if necessary.)

### 2. 핵심 투자 포인트
- (Point 1)
- (Point 2)
- (Point 3)

### 3. 리스크 및 대응 전략
(Critical risks and how to manage them)

### 4. 기술적 분석 및 진입 전략
(Timing and entry strategy based on the provided technical data)

### 5. 종합 의견 (Score)
AI Score: [SCORE] / 100
(Final verdict)
"""

    def __init__(self, api_key: str = None, model: str = "gpt-4-turbo"):
        """
        Args:
            api_key: OpenAI API 키 (없으면 환경변수 OPENAI_API_KEY 사용)
            model: 사용할 모델 (gpt-4-turbo, gpt-4, gpt-3.5-turbo)
        """
        self.api_key = api_key or os.environ.get('OPENAI_API_KEY')
        self.model = model
        # [SECURE] Load API Key from file if available (Priority 1)
        # Check 'google_api.txt' first for Gemini
        self.gemini_key = None
        
        g_key_file = Path('google_api.txt')
        if g_key_file.exists():
            try:
                with open(g_key_file, 'r', encoding='utf-8') as f:
                    self.gemini_key = f.read().strip()
                    print(f"[AIAnalyzer] Loaded Google API Key from {g_key_file}")
                    self.provider = "google"
            except: pass
            
        # Check 'openai_api.txt' if Gemini not found
        if not self.gemini_key:
            key_file = Path('openai_api.txt')
            if key_file.exists():
                try:
                    with open(key_file, 'r', encoding='utf-8') as f:
                        file_key = f.read().strip()
                        if file_key.startswith("sk-"):
                            self.api_key = file_key
                            self.provider = "openai"
                            print(f"[AIAnalyzer] Loaded OpenAI Key from {key_file}")
                except Exception as e:
                    print(f"[AIAnalyzer] Failed to read key file: {e}")

        if not self.api_key and not self.gemini_key:
            print("[AIAnalyzer] ⚠️ WARNING: No API Key found (Mock Mode will be used)")
            self.provider = "mock"
    
    def analyze(self, bundle: dict) -> DeepDiveResult:
        """
        데이터 번들을 분석하여 구조화된 결과 생성
        
        Args:
            bundle: StockDataBundle.collect()의 출력
            
        Returns:
            DeepDiveResult 객체
        """
        ticker = bundle.get('ticker', 'UNKNOWN')
        
        # 데이터 품질 체크
        if bundle.get('data_quality', {}).get('overall') == 'poor':
            return self._create_abstain_result(ticker, "데이터 품질 불량 - 필수 데이터 누락")
        
        # LLM 분석 실행
        try:
            # [PROVIDER SWITCH]
            if self.provider == "google":
                raw_response = self._call_gemini(bundle)
            elif self.provider == "openai" and self.api_key:
                raw_response = self._call_llm(bundle)
            else:
                # [RULE-BASED] If no API Key, use Smart Logic (Free)
                print(f"[AIAnalyzer] No API Key. Using Rule-Based analysis for {ticker}")
                return self._rule_based_analyze(bundle)
                
            parsed = self._parse_response(raw_response)
            result = self._build_result(ticker, bundle, parsed)
            
            return result
            
        except Exception as e:
            print(f"[AIAnalyzer] Analysis failed for {ticker}: {e}")
            return self._create_abstain_result(ticker, f"분석 실패: {str(e)}")
    
    def _call_llm(self, bundle: dict) -> str:
        """OpenAI API 호출"""
        try:
            from openai import OpenAI
            
            client = OpenAI(api_key=self.api_key)
            
            # 데이터 번들을 읽기 쉽게 포맷팅
            bundle_text = self._format_bundle_for_prompt(bundle)
            
            response = client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": self.SYSTEM_PROMPT},
                    {"role": "user", "content": self.ANALYSIS_PROMPT_TEMPLATE.format(data_bundle=bundle_text)}
                ],
                max_tokens=self.max_tokens,
                temperature=self.temperature
            )
            
            return response.choices[0].message.content
            
        except ImportError:
            raise RuntimeError("openai 패키지가 설치되지 않았습니다. pip install openai 실행 필요")
        except Exception as e:
            raise RuntimeError(f"OpenAI API 호출 실패: {e}")

    def _rule_based_analyze(self, bundle: dict) -> DeepDiveResult:
        """API 키 없을 때 사용하는 규칙 기반(Rule-Based) 분석 엔진"""
        ticker = bundle.get('ticker', 'UNKNOWN')
        ctx = bundle.get('screener_context', {})
        score = ctx.get('score', 0)
        
        # 1. Thesis Generation
        thesis_points = []
        if score >= 90: thesis_points.append("매우 강력한 매수 신호(90점 이상)")
        elif score >= 80: thesis_points.append("견고한 상승 추세")
        else: thesis_points.append("잠재적 상승 가능성 보유")
        
        price = bundle.get('price', {})
        if price.get('trend', {}).get('above_ma20'): thesis_points.append("단기 이동평균선 지지")
        if price.get('volatility', 0) < 30: thesis_points.append("안정적인 변동성")
        
        thesis = f"{ticker}는 현재 {' 및 '.join(thesis_points)} 등의 긍정적 시그널을 보이고 있습니다."
        
        # 2. Detailed Detail
        details = []
        fund = bundle.get('fundamentals', {})
        if fund.get('revenue_growth', 0) > 0.1: details.append(f"매출 성장률({fund.get('revenue_growth')*100:.1f}%)이 견조합니다")
        if fund.get('roe', 0) > 0.15: details.append(f"ROE({fund.get('roe')*100:.1f}%)가 우수하여 수익성이 높습니다")
        
        val = bundle.get('valuation', {})
        if val.get('pe_ratio') and val.get('pe_ratio') < 20: details.append(f"PER({val.get('pe_ratio')})가 저평가 구간에 있습니다")
        
        if not details: details.append("기술적 지표가 양호하나 펀더멘털 확인이 필요합니다")
        
        thesis_detail = ", ".join(details) + "."
        
        # 3. Catalysts & Risks
        catalysts = [Catalyst(type='mid', event='기술적 추세 지속', impact='positive')]
        risks = []
        
        if price.get('volatility', 0) > 50:
            risks.append(Risk(category='기술', description='높은 변동성 주의', severity='medium'))
        else:
            risks.append(Risk(category='매크로', description='시장 전반의 변동성', severity='low'))
            
        # 4. Invalidation - 데이터 기반 조건만
        invalidation = "데이터 부족으로 명확한 무효화 조건 설정 불가"
        
        # [P0-4/DEL-1 Fix] 근거 없는 추측 문장 제거
        # 기존: rsi=50 디폴트, "상승 추세가 유효" 등 삭제
        timing = "판단 보류"  # 데이터 부족
        timing_reason = "Rule-Based 분석으로 API 데이터 없음 - 타이밍 판단 불가"
        
        # [P0-3 Fix] abstain=True 강제 (헌법: 0.6 미만 + fallback은 무조건 abstain)
        return DeepDiveResult(
            ticker=ticker,
            company_name=f"{ticker}",
            thesis=f"[데이터 제한] {thesis}",  # 명시적 한계 표시
            thesis_detail=f"⚠️ 이 분석은 API 데이터 없이 Rule-Based로 생성됨. 참고용으로만 활용.\n\n{thesis_detail}",
            catalysts=catalysts,
            risks=risks,
            invalidation=invalidation,
            valuation=ValuationView(verdict='unknown', historical_band='데이터 없음'),
            timing=timing,
            timing_reason=timing_reason,
            score=int(score),
            confidence=0.0,  # [P0-3 Fix] 0.4→0.0 (fallback은 신뢰도 0)
            abstain=True,    # [P0-3 Fix] abstain=True 강제
            abstain_reason="Rule-Based fallback 결과 - AI 분석 API 없음",
            sources=['Rule-Based Engine (데이터 제한 - 참고용으로만 활용)'],
            is_fallback=True
        )
            
    def synthesize_top_pick(self, results: List[DeepDiveResult]) -> str:
        """
        [NEW] One Pick Selection Logic (LLM Enhanced)
        여러 종목 분석 결과를 종합하여 최선호주 1개를 선정하고 근거를 제시
        """
        if not results: return "분석된 종목이 없습니다."
        
        # [5-2 Fix] Fallback 결과와 실제 분석 결과 분리
        # 1. Filter valid results (not abstain AND not fallback)
        valid_results = [r for r in results if not r.abstain and not r.is_fallback]
        
        # Fallback만 있는 경우 경고 메시지
        fallback_only = [r for r in results if not r.abstain and r.is_fallback]
        if not valid_results and fallback_only:
            return f"⚠️ 실제 AI 분석 결과 없음. {len(fallback_only)}개 종목은 Rule-Based (참고용)입니다."
        
        if not valid_results:
             return "추천할 만한 종목이 없습니다. (모든 종목 데이터 부족 또는 리스크 과다)"
             
        # 2. Sort by Score * Confidence to find technical leader
        valid_results.sort(key=lambda x: x.score * x.confidence, reverse=True)
        top_candidates = valid_results[:3] # Consider top 3 for the LLM review

        # [LLM SYNTHESIS] If provider is active, ask LLM to pick/write
        if (self.api_key and self.provider == "openai") or (self.gemini_key and self.provider == "google"):
            try:
                candidates_text = ""
                for r in top_candidates:
                    candidates_text += f"\n--- Candidate: {r.ticker} ---\n"
                    candidates_text += f"Score: {r.score}, Confidence: {r.confidence}\n"
                    candidates_text += f"Thesis: {r.thesis}\n"
                    candidates_text += f"Details: {r.thesis_detail}\n"
                    candidates_text += f"Valuation: {r.valuation}\n"
                    candidates_text += f"Risks: {r.risks}\n"
                
                prompt = self.TOP_PICK_PROMPT_TEMPLATE.format(candidates_text=candidates_text)
                
                # Call LLM directly (bypass _call_llm/_call_gemini wrapper to use custom prompt)
                if self.provider == "google":
                    import google.generativeai as genai
                    genai.configure(api_key=self.gemini_key)
                    model = genai.GenerativeModel('gemini-flash-latest')
                    response = model.generate_content(prompt)
                    return response.text
                elif self.provider == "openai":
                    from openai import OpenAI
                    client = OpenAI(api_key=self.api_key)
                    response = client.chat.completions.create(
                        model=self.model,
                        messages=[{"role": "user", "content": prompt}],
                        temperature=0.7
                    )
                    return response.choices[0].message.content
                    
            except Exception as e:
                print(f"[AIAnalyzer] Top Pick Synthesis Failed: {e}. Fallback to logic.")

        # [FALLBACK] Logic-Based Reasoning
        best = valid_results[0]
        
        try:
            # Logic-Based Reasoning Construction
            reason = f"**[{best.ticker}]**를 최선호주(One Pick)로 선정합니다. (Rule-Based Selection)\n\n"
            reason += f"1. **선정 배경**: {best.thesis}\n"
            reason += f"2. **기술적 매력**: {best.timing_reason}\n"
            reason += f"3. **종합 평점**: AI Score {best.score}점 (시스템 신뢰도 {best.confidence_level})"
            
            # Add comparative edge if possible
            if len(valid_results) > 1:
                runner_up = valid_results[1]
                diff = best.score - runner_up.score
                if diff > 5:
                    reason += f"\n\n(참고: 2위 종목 {runner_up.ticker} 대비 {diff}점 높은 점수를 기록했습니다.)"
        except Exception:
            reason = f"**[{best.ticker}]**가 가장 높은 점수({best.score}점)를 기록하여 선정되었습니다."
            
        return reason
    
    def _call_gemini(self, bundle: dict) -> str:
        """Google Gemini API 호출"""
        try:
            import google.generativeai as genai
            
            genai.configure(api_key=self.gemini_key)
            
            # Gemini Model (Flash is fast & free tier)
            # [Fix] 2.0-flash blocked by quota, using flash-latest which works
            model = genai.GenerativeModel('gemini-flash-latest')
            
            bundle_text = self._format_bundle_for_prompt(bundle)
            full_prompt = f"{self.SYSTEM_PROMPT}\n\n{self.ANALYSIS_PROMPT_TEMPLATE.format(data_bundle=bundle_text)}"
            
            response = model.generate_content(full_prompt)
            return response.text
            
        except ImportError:
            raise RuntimeError("google-generativeai 패키지가 설치되지 않았습니다.")
        except Exception as e:
            raise RuntimeError(f"Google Gemini API 호출 실패: {e}")

    def _format_bundle_for_prompt(self, bundle: dict) -> str:
        """데이터 번들을 프롬프트용 텍스트로 변환"""
        ticker = bundle.get('ticker', 'N/A')
        lines = [f"# {ticker} Analysis Data\n"]
        
        # 가격 데이터
        price = bundle.get('price', {})
        if price.get('available'):
            lines.append("## Price & Performance")
            lines.append(f"- Current Price: ${price.get('current_price', 'N/A')}")
            rets = price.get('returns', {})
            lines.append(f"- Returns: 1M {rets.get('1m', 'N/A')}%, 3M {rets.get('3m', 'N/A')}%, 6M {rets.get('6m', 'N/A')}%, 1Y {rets.get('1y', 'N/A')}%")
            lines.append(f"- Volatility: {price.get('volatility', 'N/A')}%")
            lines.append(f"- Max Drawdown: {price.get('mdd', 'N/A')}%")
            trend = price.get('trend', {})
            lines.append(f"- Above MA20/50/200: {trend.get('above_ma20')}/{trend.get('above_ma50')}/{trend.get('above_ma200')}")
        
        # 펀더멘털
        fund = bundle.get('fundamentals', {})
        if fund.get('available'):
            lines.append("\n## Fundamentals")
            lines.append(f"- Sector: {fund.get('sector', 'N/A')} / {fund.get('industry', 'N/A')}")
            lines.append(f"- Market Cap: {fund.get('market_cap_formatted', 'N/A')}")
            lines.append(f"- Revenue Growth: {self._pct(fund.get('revenue_growth'))}")
            lines.append(f"- Earnings Growth: {self._pct(fund.get('earnings_growth'))}")
            lines.append(f"- Profit Margin: {self._pct(fund.get('profit_margin'))}")
            lines.append(f"- ROE: {self._pct(fund.get('roe'))}")
            lines.append(f"- Debt/Equity: {fund.get('debt_to_equity', 'N/A')}")
        
        # 밸류에이션
        val = bundle.get('valuation', {})
        if val.get('available'):
            lines.append("\n## Valuation")
            lines.append(f"- P/E: {val.get('pe_ratio', 'N/A')} (Fwd: {val.get('forward_pe', 'N/A')})")
            lines.append(f"- P/S: {val.get('ps_ratio', 'N/A')}")
            lines.append(f"- P/B: {val.get('pb_ratio', 'N/A')}")
            lines.append(f"- EV/EBITDA: {val.get('ev_ebitda', 'N/A')}")
            lines.append(f"- PEG: {val.get('peg_ratio', 'N/A')}")
            lines.append(f"- Analyst Target: ${val.get('target_price', 'N/A')}")
            lines.append(f"- Rating: {val.get('analyst_rating', 'N/A')}")
        
        # 이벤트
        events = bundle.get('events', {})
        if events.get('available'):
            lines.append("\n## Events & News")
            if events.get('earnings_date'):
                lines.append(f"- Earnings Date: {events['earnings_date']}")
            news = events.get('news_headlines', [])
            if news:
                lines.append("- Recent Headlines:")
                for n in news[:3]:
                    lines.append(f"  - [{n.get('date', '')}] {n.get('title', '')}")
        
        # 스크리너 컨텍스트
        ctx = bundle.get('screener_context', {})
        if ctx:
            lines.append("\n## Screener Context")
            lines.append(f"- Screener Score: {ctx.get('score', 'N/A')}")
            lines.append(f"- Rank: {ctx.get('rank', 'N/A')}")
            if ctx.get('top_factors'):
                lines.append(f"- Top Contributing Factors: {', '.join(ctx.get('top_factors', []))}")
        
        return '\n'.join(lines)
    
    def _pct(self, value) -> str:
        """퍼센트 포맷팅"""
        if value is None or value == 0:
            return 'N/A'
        return f"{value * 100:.1f}%"
    
    def _parse_response(self, raw: str) -> dict:
        """LLM 응답 파싱"""
        # JSON 추출 (마크다운 코드블록 제거)
        content = raw.strip()
        if content.startswith('```'):
            lines = content.split('\n')
            content = '\n'.join(lines[1:-1])
        
        try:
            return json.loads(content)
        except json.JSONDecodeError as e:
            raise ValueError(f"JSON 파싱 실패: {e}\nRaw response: {raw[:500]}")
    
    def _build_result(self, ticker: str, bundle: dict, parsed: dict) -> DeepDiveResult:
        """파싱된 결과를 DeepDiveResult로 변환"""
        # 촉매 변환
        catalysts = []
        for c in parsed.get('catalysts', []):
            catalysts.append(Catalyst(
                type=c.get('type', 'mid'),
                event=c.get('event', ''),
                date=c.get('date', ''),
                impact=c.get('impact', 'neutral')
            ))
        
        # 리스크 변환
        risks = []
        for r in parsed.get('risks', []):
            risks.append(Risk(
                category=r.get('category', '기타'),
                description=r.get('description', ''),
                severity=r.get('severity', 'medium')
            ))
        
        # 밸류에이션 변환
        val_view = parsed.get('valuation_view', {})
        val_data = bundle.get('valuation', {})
        valuation = ValuationView(
            current_pe=val_data.get('pe_ratio', 0) or 0,
            current_ps=val_data.get('ps_ratio', 0) or 0,
            historical_band=val_view.get('historical_band', '중간'),
            peer_comparison=val_view.get('peer_comparison', ''),
            verdict=val_view.get('verdict', 'fair')
        )
        
        return DeepDiveResult(
            ticker=ticker,
            company_name=bundle.get('fundamentals', {}).get('sector', ''),
            thesis=parsed.get('thesis', ''),
            thesis_detail=parsed.get('thesis_detail', ''),
            full_report=parsed.get('full_report', ''),
            catalysts=catalysts,
            risks=risks,
            invalidation=parsed.get('invalidation', ''),
            valuation=valuation,
            timing=parsed.get('timing', '관망'),
            timing_reason=parsed.get('timing_reason', ''),
            score=int(parsed.get('score', 0)),
            confidence=float(parsed.get('confidence', 0)),
            abstain=parsed.get('abstain', False),
            abstain_reason=parsed.get('abstain_reason', ''),
            checklist_signals=self._parse_checklist_signals(parsed, bundle),
            sources=['yfinance', 'openai'],
            screener_rank=bundle.get('screener_context', {}).get('rank', 0),
            screener_score=bundle.get('screener_context', {}).get('score', 0),
            data_hash=bundle.get('data_hash', '')
        )
    
    def _parse_checklist_signals(self, parsed: dict, bundle: dict) -> dict:
        """체크리스트 신호 파싱 (LLM 응답 또는 데이터 기반 폴백)"""
        default_signals = {
            'growth': {'score': 5, 'basis': '', 'confidence': 0.5},
            'profitability': {'score': 5, 'basis': '', 'confidence': 0.5},
            'financial_health': {'score': 5, 'basis': '', 'confidence': 0.5},
            'valuation': {'score': 5, 'basis': '', 'confidence': 0.5},
            'industry_outlook': {'score': 5, 'basis': '', 'confidence': 0.5},
            'risk_events': {'score': 5, 'basis': '', 'confidence': 0.5},
            'counter_thesis': {'score': 5, 'basis': '', 'confidence': 0.5}
        }
        
        # LLM이 반환한 checklist_signals가 있으면 사용
        if 'checklist_signals' in parsed:
            llm_signals = parsed['checklist_signals']
            for key in default_signals:
                if key in llm_signals and isinstance(llm_signals[key], dict):
                    # 값 검증 및 정규화
                    signal = llm_signals[key]
                    default_signals[key] = {
                        'score': max(0, min(10, int(signal.get('score', 5)))),
                        'basis': str(signal.get('basis', ''))[:200],  # 최대 200자
                        'confidence': max(0.0, min(1.0, float(signal.get('confidence', 0.5))))
                    }
        else:
            # 폴백: 데이터 번들에서 자동 생성
            default_signals = self._generate_signals_from_bundle(bundle)
        
        return default_signals
    
    def _generate_signals_from_bundle(self, bundle: dict) -> dict:
        """데이터 번들에서 체크리스트 신호 자동 생성 (폴백)"""
        signals = {
            'growth': {'score': 5, 'basis': '', 'confidence': 0.5},
            'profitability': {'score': 5, 'basis': '', 'confidence': 0.5},
            'financial_health': {'score': 5, 'basis': '', 'confidence': 0.5},
            'valuation': {'score': 5, 'basis': '', 'confidence': 0.5},
            'industry_outlook': {'score': 5, 'basis': '', 'confidence': 0.4},
            'risk_events': {'score': 5, 'basis': '', 'confidence': 0.4},
            'counter_thesis': {'score': 5, 'basis': '', 'confidence': 0.4}
        }
        
        fund = bundle.get('fundamentals', {})
        val = bundle.get('valuation', {})
        price = bundle.get('price', {})
        
        # Growth
        rev_growth = fund.get('revenue_growth', 0) or 0
        if rev_growth > 0.2:
            signals['growth'] = {'score': 8, 'basis': f'Revenue growth {rev_growth*100:.1f}%', 'confidence': 0.7}
        elif rev_growth > 0.1:
            signals['growth'] = {'score': 6, 'basis': f'Revenue growth {rev_growth*100:.1f}%', 'confidence': 0.7}
        elif rev_growth < 0:
            signals['growth'] = {'score': 3, 'basis': f'Revenue declining', 'confidence': 0.7}
        
        # Profitability
        roe = fund.get('roe', 0) or 0
        if roe > 0.20:
            signals['profitability'] = {'score': 8, 'basis': f'ROE {roe*100:.1f}% (excellent)', 'confidence': 0.8}
        elif roe > 0.12:
            signals['profitability'] = {'score': 6, 'basis': f'ROE {roe*100:.1f}%', 'confidence': 0.8}
        elif roe < 0.05:
            signals['profitability'] = {'score': 3, 'basis': f'Low ROE {roe*100:.1f}%', 'confidence': 0.8}
        
        # Financial Health
        de = fund.get('debt_to_equity', 0) or 0
        if de < 30:
            signals['financial_health'] = {'score': 8, 'basis': f'Low D/E {de:.1f}', 'confidence': 0.7}
        elif de > 100:
            signals['financial_health'] = {'score': 3, 'basis': f'High D/E {de:.1f}', 'confidence': 0.7}
        
        # Valuation
        pe = val.get('pe_ratio', 0) or 0
        if pe and pe < 15:
            signals['valuation'] = {'score': 8, 'basis': f'Low PER {pe:.1f}x', 'confidence': 0.6}
        elif pe and pe > 40:
            signals['valuation'] = {'score': 3, 'basis': f'High PER {pe:.1f}x', 'confidence': 0.6}
        
        return signals
    
    def _create_abstain_result(self, ticker: str, reason: str) -> DeepDiveResult:
        """기권(abstain) 결과 생성"""
        return DeepDiveResult(
            ticker=ticker,
            abstain=True,
            abstain_reason=reason,
            confidence=0.0,
            score=0
        )


# ============================================================================
# 4. AnalysisGuardrail - 환각 방지
# ============================================================================

class AnalysisGuardrail:
    """
    AI 분석 결과 검증 및 환각 방지
    
    [Audit Fix] Severity Levels:
    - ❌ ERROR: validation fails, is_valid=False
    - ⚠️ WARN: warning only, is_valid=True
    """
    
    # [Audit Fix] Severity Prefixes
    ERROR = '❌'  # Fails validation
    WARN = '⚠️'   # Warning only
    
    # 검증 규칙
    RULES = {
        'min_confidence_for_recommendation': 0.6,  # [P0-2 Fix] 헌법 기준 0.6으로 상향
        'max_score_without_data': 30,
        'required_fields': ['thesis', 'timing'],
        'forbidden_phrases': ['확실히', '반드시', '무조건', 'guaranteed', 'definitely']
    }
    
    def validate(self, result: DeepDiveResult, bundle: dict) -> Tuple[bool, List[str], DeepDiveResult]:
        """
        분석 결과 검증
        
        Args:
            result: AI 분석 결과
            bundle: 원본 데이터 번들
            
        Returns:
            (is_valid, warnings, corrected_result)
        """
        warnings = []
        corrected = result
        
        # 1. 데이터 없는데 높은 점수 체크
        data_quality = bundle.get('data_quality', {}).get('overall', 'good')
        if data_quality == 'poor' and result.score > self.RULES['max_score_without_data']:
            warnings.append(f"{self.WARN} 데이터 부족인데 높은 점수 ({result.score}점)")
            corrected.score = min(corrected.score, self.RULES['max_score_without_data'])
            corrected.confidence *= 0.5
        
        # 2. 신뢰도 너무 낮으면 abstain 강제
        if result.confidence < self.RULES['min_confidence_for_recommendation'] and not result.abstain:
            warnings.append(f"{self.WARN} 낮은 신뢰도로 인한 abstain 처리 ({result.confidence:.2f})")
            corrected.abstain = True
            corrected.abstain_reason = f"신뢰도 {result.confidence:.1%} < 기준 {self.RULES['min_confidence_for_recommendation']:.0%}"
        
        # 3. 필수 필드 체크 - [Audit Fix] ERROR severity
        for field in self.RULES['required_fields']:
            if not getattr(result, field, None):
                warnings.append(f"{self.ERROR} 필수 필드 누락: {field}")
        
        # 4. 금지 표현 체크 - [Audit Fix] ERROR severity for overconfidence
        all_text = f"{result.thesis} {result.thesis_detail} {result.timing_reason}"
        for phrase in self.RULES['forbidden_phrases']:
            if phrase in all_text:
                warnings.append(f"{self.ERROR} 과신 표현 감지: '{phrase}'")
        
        # 5. 리스크 없이 높은 점수 경고
        if result.score > 80 and len(result.risks) == 0:
            warnings.append(f"{self.WARN} 높은 점수인데 리스크 분석 없음")
        
        # [P1-2 Fix] claims의 evidence_paths 검증 (헌법: 데이터 번들 밖 사실 금지)
        if hasattr(result, 'claims') and result.claims:
            valid_bundle_keys = self._get_valid_bundle_keys(bundle)
            for claim_obj in result.claims:
                if not isinstance(claim_obj, dict):
                    continue
                evidence_paths = claim_obj.get('evidence_paths', [])
                claim_text = claim_obj.get('claim', '')[:30]
                
                if not evidence_paths:
                    warnings.append(f"{self.ERROR} 근거 없는 주장: '{claim_text}...'")
                else:
                    for path in evidence_paths:
                        if not self._is_valid_evidence_path(path, valid_bundle_keys):
                            warnings.append(f"{self.ERROR} 번들 외 근거 참조: '{path}' in claim '{claim_text}...'")
        
        # [Audit Fix] is_valid = True only if NO ERROR (❌) warnings exist
        is_valid = len([w for w in warnings if self.ERROR in w]) == 0
        
        return is_valid, warnings, corrected
    
    def _get_valid_bundle_keys(self, bundle: dict, prefix: str = '') -> set:
        """
        [P1-2 Fix] 데이터 번들의 유효한 경로 추출 (재귀)
        """
        keys = set()
        for key, value in bundle.items():
            full_key = f"{prefix}.{key}" if prefix else key
            keys.add(full_key)
            if isinstance(value, dict):
                keys.update(self._get_valid_bundle_keys(value, full_key))
        return keys
    
    def _is_valid_evidence_path(self, path: str, valid_keys: set) -> bool:
        """
        [P1-2 Fix] evidence_path가 유효한 번들 경로인지 확인
        """
        # 정확 일치 또는 상위 경로 일치
        if path in valid_keys:
            return True
        # 상위 경로 체크 (예: 'price'가 있으면 'price.close'도 허용)
        for key in valid_keys:
            if path.startswith(key + '.') or key.startswith(path + '.'):
                return True
        return False


# ============================================================================
# 5. DeepDiveReporter - 리포트 생성
# ============================================================================

class DeepDiveReporter:
    """
    AI 분석 결과 리포트 생성 (Excel/HTML)
    """
    
    def __init__(self, output_dir: str = 'ai_reports'):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True)
    
    def generate_report(self, 
                       results: List[DeepDiveResult],
                       output_format: str = 'both') -> dict:
        """
        분석 결과 리포트 생성
        
        Args:
            results: DeepDiveResult 리스트
            output_format: 'excel', 'html', 'both'
            
        Returns:
            {'excel_path': ..., 'html_path': ...}
        """
        timestamp = datetime.now().strftime('%Y%m%d_%H%M')
        paths = {}
        
        # 결과 정렬 (점수 + 신뢰도 기준)
        sorted_results = sorted(
            results, 
            key=lambda x: (not x.abstain, x.score * x.confidence),
            reverse=True
        )
        
        if output_format in ('excel', 'both'):
            paths['excel'] = self._generate_excel(sorted_results, timestamp)
        
        if output_format in ('html', 'both'):
            paths['html'] = self._generate_html(sorted_results, timestamp)
        
        # JSON 저장 (항상)
        paths['json'] = self._save_json(sorted_results, timestamp)
        
        return paths
    
    def _generate_excel(self, results: List[DeepDiveResult], timestamp: str) -> str:
        """Excel 리포트 생성"""
        excel_path = self.output_dir / f"AI_DeepDive_{timestamp}.xlsx"
        
        # Summary 시트
        summary_data = []
        for r in results:
            status = "🚫 ABSTAIN" if r.abstain else self._get_timing_emoji(r.timing)
            conf_level = r.confidence_level
            conf_warning = "⚠️" if conf_level == "LOW" else ""
            
            summary_data.append({
                '순위': r.screener_rank,
                '종목': r.ticker,
                '상태': status,
                'AI 점수': r.score,
                '신뢰도': f"{r.confidence:.0%} {conf_warning}",
                '투자논리': r.thesis[:50] + '...' if len(r.thesis) > 50 else r.thesis,
                '타이밍': r.timing,
                '밸류에이션': r.valuation.verdict
            })
        
        summary_df = pd.DataFrame(summary_data)
        
        # Detail 시트
        detail_data = []
        for r in results:
            catalysts_str = '\n'.join([f"[{c.type}] {c.event}" for c in r.catalysts[:3]])
            risks_str = '\n'.join([f"[{ri.severity}] {ri.description}" for ri in r.risks[:3]])
            
            detail_data.append({
                '종목': r.ticker,
                '투자논리 (상세)': r.thesis_detail,
                '촉매': catalysts_str,
                '리스크': risks_str,
                '반증 조건': r.invalidation,
                '타이밍 근거': r.timing_reason,
                'P/E': r.valuation.current_pe,
                '밴드 위치': r.valuation.historical_band
            })
        
        detail_df = pd.DataFrame(detail_data)
        
        # Excel 저장
        with pd.ExcelWriter(excel_path, engine='openpyxl') as writer:
            summary_df.to_excel(writer, sheet_name='Summary', index=False)
            detail_df.to_excel(writer, sheet_name='Detail', index=False)
        
        print(f"[Report] Excel saved: {excel_path}")
        return str(excel_path)
    
    def _generate_html(self, results: List[DeepDiveResult], timestamp: str) -> str:
        """HTML 리포트 생성"""
        html_path = self.output_dir / f"AI_DeepDive_{timestamp}.html"
        
        html_content = self._build_html(results, timestamp)
        
        with open(html_path, 'w', encoding='utf-8') as f:
            f.write(html_content)
        
        print(f"[Report] HTML saved: {html_path}")
        return str(html_path)
    
    def _build_html(self, results: List[DeepDiveResult], timestamp: str) -> str:
        """HTML 콘텐츠 생성"""
        cards = []
        for r in results:
            conf_color = '#2ecc71' if r.confidence >= 0.8 else '#f39c12' if r.confidence >= 0.6 else '#e74c3c'
            status_color = '#e74c3c' if r.abstain else '#3498db'
            
            catalysts_html = ''.join([
                f'<li><span class="badge badge-{c.type}">{c.type}</span> {c.event}</li>'
                for c in r.catalysts[:3]
            ])
            
            risks_html = ''.join([
                f'<li><span class="badge badge-{ri.severity}">{ri.severity}</span> {ri.description}</li>'
                for ri in r.risks[:3]
            ])
            
            card = f'''
            <div class="stock-card {'abstain' if r.abstain else ''}">
                <div class="card-header">
                    <h2>{r.ticker}</h2>
                    <div class="scores">
                        <span class="score">점수: {r.score}</span>
                        <span class="confidence" style="background-color: {conf_color}">
                            신뢰도: {r.confidence:.0%}
                        </span>
                    </div>
                </div>
                
                <div class="thesis">
                    <h3>💡 투자논리</h3>
                    <p class="thesis-main">{r.thesis}</p>
                    <p class="thesis-detail">{r.thesis_detail}</p>
                </div>
                
                <div class="section catalysts">
                    <h3>🚀 촉매</h3>
                    <ul>{catalysts_html or '<li>없음</li>'}</ul>
                </div>
                
                <div class="section risks">
                    <h3>⚠️ 리스크</h3>
                    <ul>{risks_html or '<li>없음</li>'}</ul>
                    <p class="invalidation"><strong>반증 조건:</strong> {r.invalidation or 'N/A'}</p>
                </div>
                
                <div class="section timing">
                    <h3>⏰ 타이밍</h3>
                    <p class="timing-verdict" style="color: {status_color}">{self._get_timing_emoji(r.timing)} {r.timing}</p>
                    <p>{r.timing_reason}</p>
                </div>
                
                <div class="section valuation">
                    <h3>💰 밸류에이션</h3>
                    <p>P/E: {r.valuation.current_pe} | 밴드: {r.valuation.historical_band} | 판정: {r.valuation.verdict}</p>
                </div>
            </div>
            '''
            cards.append(card)
        
        return f'''<!DOCTYPE html>
<html lang="ko">
<head>
    <meta charset="UTF-8">
    <title>AI Deep-Dive Report - {timestamp}</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #1a1a2e; color: #eee; margin: 0; padding: 20px; }}
        h1 {{ text-align: center; color: #00d4ff; }}
        .stock-card {{ background: #16213e; border-radius: 12px; padding: 20px; margin: 20px auto; max-width: 800px; box-shadow: 0 4px 20px rgba(0,0,0,0.3); }}
        .stock-card.abstain {{ opacity: 0.6; border: 2px dashed #e74c3c; }}
        .card-header {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #333; padding-bottom: 10px; }}
        .card-header h2 {{ margin: 0; color: #00d4ff; }}
        .scores {{ display: flex; gap: 10px; }}
        .score, .confidence {{ padding: 5px 12px; border-radius: 20px; font-weight: bold; }}
        .score {{ background: #0f3460; }}
        .confidence {{ color: #fff; }}
        .thesis {{ margin: 15px 0; }}
        .thesis-main {{ font-size: 1.2em; color: #00d4ff; }}
        .thesis-detail {{ color: #aaa; }}
        .section {{ margin: 15px 0; padding: 10px; background: #0f3460; border-radius: 8px; }}
        .section h3 {{ margin: 0 0 10px 0; font-size: 1em; }}
        .section ul {{ margin: 5px 0; padding-left: 20px; }}
        .badge {{ padding: 2px 8px; border-radius: 4px; font-size: 0.8em; margin-right: 5px; }}
        .badge-short {{ background: #e74c3c; }}
        .badge-mid {{ background: #f39c12; }}
        .badge-long {{ background: #27ae60; }}
        .badge-low {{ background: #27ae60; }}
        .badge-medium {{ background: #f39c12; }}
        .badge-high {{ background: #e74c3c; }}
        .timing-verdict {{ font-size: 1.3em; font-weight: bold; }}
        .invalidation {{ color: #e74c3c; margin-top: 10px; }}
    </style>
</head>
<body>
    <h1>🔍 AI Deep-Dive Analysis Report</h1>
    <p style="text-align:center; color:#888;">Generated: {timestamp}</p>
    {''.join(cards)}
</body>
</html>'''
    
    def _save_json(self, results: List[DeepDiveResult], timestamp: str) -> str:
        """JSON 저장"""
        json_path = self.output_dir / f"AI_DeepDive_{timestamp}.json"
        
        data = {
            'generated_at': datetime.now().isoformat(),
            'total_analyzed': len(results),
            'abstained': sum(1 for r in results if r.abstain),
            'results': [r.to_dict() for r in results]
        }
        
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        
        return str(json_path)
    
    def _get_timing_emoji(self, timing: str) -> str:
        """타이밍 이모지"""
        mapping = {
            '진입 적기': '✅',
            '분할 매수': '🔄',
            '관망': '⏸️',
            '매도 권고': '🛑'
        }
        return mapping.get(timing, '❓')


# ============================================================================
# 6. Main Entry Point
# ============================================================================

def run_deep_dive_analysis(candidates_df: pd.DataFrame,
                           config: dict = None,
                           top_k: int = 10) -> dict:
    """
    스크리너 결과에 대해 AI 심층 분석 실행
    
    Args:
        candidates_df: 스크리너에서 출력된 후보 DataFrame
        config: 설정 (api_key, model 등)
        top_k: 분석할 상위 종목 수
        
    Returns:
        {
            'results': [DeepDiveResult, ...],
            'reports': {'excel': path, 'html': path, 'json': path},
            'summary': {...}
        }
    """
    config = config or {}
    
    print("\n" + "=" * 60)
    print("🔍 AI Deep-Dive Analysis v1.0")
    print("=" * 60)
    
    # 모듈 초기화
    data_bundler = StockDataBundle()
    analyzer = AIDeepDiveAnalyzer(
        api_key=config.get('openai_api_key'),
        model=config.get('model', 'gpt-4-turbo')
    )
    guardrail = AnalysisGuardrail()
    reporter = DeepDiveReporter()
    
    # 상위 K개 추출
    if 'ticker' in candidates_df.columns:
        ticker_col = 'ticker'
    elif 'Ticker' in candidates_df.columns:
        ticker_col = 'Ticker'
    else:
        raise ValueError("DataFrame에 ticker 컬럼이 없습니다")
    
    tickers = candidates_df[ticker_col].head(top_k).tolist()
    print(f"\n분석 대상: {len(tickers)}개 종목")
    print(f"종목: {', '.join(tickers)}\n")
    
    # 분석 실행
    results = []
    all_warnings = []
    
    for i, ticker in enumerate(tickers):
        print(f"[{i+1}/{len(tickers)}] {ticker} 분석 중...")
        
        # 스크리너 컨텍스트 추출
        row = candidates_df[candidates_df[ticker_col] == ticker].iloc[0]
        screener_context = {
            'rank': i + 1,
            'score': row.get('Total_Score', row.get('Grand_Score', 0)),
            'top_factors': []  # 추후 확장 가능
        }
        
        # 데이터 수집
        bundle = data_bundler.collect(ticker, screener_context)
        
        # AI 분석
        result = analyzer.analyze(bundle)
        
        # 가드레일 검증
        is_valid, warnings, corrected_result = guardrail.validate(result, bundle)
        
        if warnings:
            all_warnings.extend([(ticker, w) for w in warnings])
            for w in warnings:
                print(f"  {w}")
        
        results.append(corrected_result)
        
        # API rate limit 고려
        import time
        time.sleep(1)
    
    # 리포트 생성
    print("\n📄 리포트 생성 중...")
    report_paths = reporter.generate_report(results)
    
    # 요약
    summary = {
        'total_analyzed': len(results),
        'recommended': sum(1 for r in results if not r.abstain and r.score >= 70),
        'abstained': sum(1 for r in results if r.abstain),
        'warnings': len(all_warnings),
        'top_pick': results[0].ticker if results and not results[0].abstain else None
    }
    
    print("\n" + "=" * 60)
    print("📊 분석 완료 요약")
    print("=" * 60)
    print(f"분석 종목: {summary['total_analyzed']}개")
    print(f"추천 종목: {summary['recommended']}개 (점수 70+ & 신뢰도 충분)")
    print(f"기권(Abstain): {summary['abstained']}개")
    print(f"경고 수: {summary['warnings']}개")
    print(f"\n📁 리포트 저장:")
    for fmt, path in report_paths.items():
        print(f"  - {fmt.upper()}: {path}")
    
    return {
        'results': results,
        'reports': report_paths,
        'summary': summary,
        'warnings': all_warnings
    }


# ============================================================================
# 7. Standalone Test
# ============================================================================

if __name__ == "__main__":
    print("=" * 60)
    print("AI Deep-Dive Analysis Module v1.0 - Test")
    print("=" * 60)
    
    # Mock 테스트 (API 키 없이)
    print("\n[1] StockDataBundle Test")
    bundler = StockDataBundle()
    bundle = bundler.collect('AAPL')
    print(f"  Price available: {bundle['price'].get('available')}")
    print(f"  Data quality: {bundle['data_quality']['overall']}")
    print(f"  Data hash: {bundle['data_hash']}")
    
    print("\n[2] AnalysisGuardrail Test")
    test_result = DeepDiveResult(
        ticker='TEST',
        thesis='테스트 투자논리',
        score=90,
        confidence=0.3  # 낮은 신뢰도
    )
    guardrail = AnalysisGuardrail()
    is_valid, warnings, corrected = guardrail.validate(test_result, {'data_quality': {'overall': 'good'}})
    print(f"  Valid: {is_valid}")
    print(f"  Warnings: {warnings}")
    print(f"  Abstain after correction: {corrected.abstain}")
    
    print("\n[OK] AI Deep-Dive Module Ready")
    print("실제 분석을 위해서는 OPENAI_API_KEY 환경변수 설정이 필요합니다.")
