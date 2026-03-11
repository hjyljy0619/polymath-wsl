# -*- coding: utf-8 -*-
"""
AI Red Team v1.0 (역할 3: 레드팀/감사관)
========================================
후보(전략/파라미터)가 어떻게 망가질지를 일부러 찾아냄

목적:
- AI가 만든 "그럴듯한 개선"이 실전에선 망하는 패턴을 사전 차단
- 과최적화, 룩어헤드, 비용 무시, 데이터 편향 탐지
- Gate 개선 제안

출력:
- vulnerabilities: 취약점 목록 (type, severity, evidence)
- failure_scenarios: 실패 시나리오
- gate_suggestions: Gate 개선 제안
- recommendation: REJECT / CONDITIONAL_PASS / PASS

사용:
    red_team = AIRedTeam()
    review = red_team.review_candidate(candidate, backtest_result, data_stats)
"""

import json
import os
from datetime import datetime
from pathlib import Path
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Optional


@dataclass
class Vulnerability:
    """취약점 정보"""
    type: str  # overfitting, cost_blind, regime_specific, look_ahead, data_bias, liquidity_trap
    severity: str  # low, medium, high, critical
    evidence: str
    suggested_fix: str = ""


@dataclass
class RedTeamReview:
    """레드팀 리뷰 결과"""
    candidate_id: str
    review_date: str = field(default_factory=lambda: datetime.now().strftime('%Y-%m-%d %H:%M'))
    
    vulnerabilities: List[Vulnerability] = field(default_factory=list)
    failure_scenarios: List[str] = field(default_factory=list)
    gate_suggestions: List[str] = field(default_factory=list)
    
    confidence: float = 0.7
    recommendation: str = "CONDITIONAL_PASS"  # REJECT, CONDITIONAL_PASS, PASS
    summary: str = ""
    
    def to_dict(self) -> dict:
        result = asdict(self)
        result['vulnerabilities'] = [asdict(v) for v in self.vulnerabilities]
        return result
    
    @property
    def critical_count(self) -> int:
        return sum(1 for v in self.vulnerabilities if v.severity in ('critical', 'high'))


class AIRedTeam:
    """
    AI 레드팀 - Adversarial Reviewer
    
    후보를 통과시키려고가 아니라, 떨어뜨리려고 리뷰합니다.
    """
    
    SYSTEM_PROMPT = """You are an ADVERSARIAL REVIEWER for a quantitative trading system.
Your job is to FIND FLAWS and VULNERABILITIES, not to approve.

LOOK FOR:
1. OVERFITTING: Does performance drop significantly OOS vs IS?
2. REGIME SPECIFICITY: Is it only profitable in certain market conditions?
3. COST BLINDNESS: Is turnover too high without proper cost modeling?
4. LOOK-AHEAD BIAS: Any data leakage signals?
5. SURVIVORSHIP BIAS: Are delisted/bankrupt stocks properly handled?
6. LIQUIDITY TRAPS: Can this actually be executed at assumed prices?
7. CONCENTRATION RISK: Too few stocks or sectors?

BE HARSH. Better to reject a good candidate than approve a bad one.

OUTPUT FORMAT (JSON):
{
  "vulnerabilities": [
    {"type": "overfitting", "severity": "high", "evidence": "...", "suggested_fix": "..."}
  ],
  "failure_scenarios": [
    "VIX spike >40 with simultaneous rate hike → MDD -35%",
    "Low liquidity period → slippage 2x assumed"
  ],
  "gate_suggestions": [
    "Add regime diversity check",
    "Increase turnover penalty"
  ],
  "confidence": 0.0-1.0,
  "recommendation": "REJECT|CONDITIONAL_PASS|PASS",
  "summary": "Overall assessment in Korean"
}
"""
    
    # 규칙 기반 취약점 탐지 임계값
    THRESHOLDS = {
        'oos_is_sharpe_drop': 0.4,  # OOS Sharpe가 IS의 40% 이상 하락하면 과최적화
        'max_turnover': 0.8,        # 연 80% 이상 회전율은 비용 위험
        'min_regime_count': 2,       # 최소 2개 레짐에서 수익이어야 함
        'max_single_stock_pct': 0.25,  # 단일 종목 25% 이상 집중 위험
        'max_sector_pct': 0.50,      # 단일 섹터 50% 이상 집중 위험
        'min_trade_count': 20,       # 최소 거래 횟수
    }
    
    def __init__(self, config_path: str = 'deployment_config.json'):
        self.config_path = Path(config_path)
        self.config = self._load_config()
        self.review_history = []
    
    def _load_config(self) -> dict:
        if self.config_path.exists():
            try:
                with open(self.config_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except:
                pass
        return {}
    
    def review_candidate(self, 
                         candidate: dict,
                         backtest_result: dict,
                         data_stats: dict = None) -> RedTeamReview:
        """
        후보에 대한 적대적 리뷰 수행
        
        Args:
            candidate: 후보 파라미터 {'id': ..., 'params': {...}, ...}
            backtest_result: 백테스트 결과 {'sharpe': ..., 'mdd': ..., ...}
            data_stats: 데이터 통계 (종목 수, 결측률 등)
            
        Returns:
            RedTeamReview 객체
        """
        candidate_id = str(candidate.get('id', 'unknown'))
        
        # 1. 규칙 기반 취약점 탐지
        vulnerabilities = self._detect_vulnerabilities(candidate, backtest_result, data_stats or {})
        
        # 2. 실패 시나리오 생성
        failure_scenarios = self._generate_failure_scenarios(candidate, backtest_result)
        
        # 3. Gate 개선 제안
        gate_suggestions = self._suggest_gate_improvements(vulnerabilities)
        
        # 4. LLM 강화 리뷰 (가능한 경우)
        llm_review = self._call_llm_review(candidate, backtest_result, data_stats)
        if llm_review:
            # LLM 결과 병합
            vulnerabilities.extend(llm_review.get('vulnerabilities', []))
            failure_scenarios.extend(llm_review.get('failure_scenarios', []))
            gate_suggestions.extend(llm_review.get('gate_suggestions', []))
        
        # 5. 최종 판정
        recommendation, confidence = self._make_recommendation(vulnerabilities)
        
        review = RedTeamReview(
            candidate_id=candidate_id,
            vulnerabilities=vulnerabilities,
            failure_scenarios=failure_scenarios[:5],  # 최대 5개
            gate_suggestions=list(set(gate_suggestions))[:5],  # 중복 제거, 최대 5개
            confidence=confidence,
            recommendation=recommendation,
            summary=self._generate_summary(vulnerabilities, recommendation)
        )
        
        # 이력 저장
        self._save_review(review)
        
        return review
    
    def _detect_vulnerabilities(self, candidate: dict, result: dict, data_stats: dict) -> List[Vulnerability]:
        """규칙 기반 취약점 탐지"""
        vulnerabilities = []
        
        # 1. 과최적화 체크 (IS vs OOS)
        is_sharpe = result.get('is_sharpe', result.get('sharpe', 0))
        oos_sharpe = result.get('oos_sharpe', result.get('sharpe', 0))
        
        if is_sharpe > 0 and oos_sharpe / is_sharpe < (1 - self.THRESHOLDS['oos_is_sharpe_drop']):
            vulnerabilities.append(Vulnerability(
                type='overfitting',
                severity='high',
                evidence=f"OOS Sharpe ({oos_sharpe:.2f}) is {(1-oos_sharpe/is_sharpe)*100:.0f}% lower than IS ({is_sharpe:.2f})",
                suggested_fix="Add regularization, reduce parameter count, or shorten IS period"
            ))
        
        # 2. 비용 무시 체크
        turnover = result.get('turnover', 0)
        if turnover > self.THRESHOLDS['max_turnover']:
            vulnerabilities.append(Vulnerability(
                type='cost_blind',
                severity='medium' if turnover < 1.0 else 'high',
                evidence=f"High turnover {turnover*100:.0f}% may incur significant trading costs",
                suggested_fix="Increase turnover penalty or add time_stop_days constraint"
            ))
        
        # 3. 레짐 특이성 체크
        regime_returns = result.get('regime_returns', {})
        profitable_regimes = sum(1 for r in regime_returns.values() if r > 0)
        if profitable_regimes < self.THRESHOLDS['min_regime_count'] and regime_returns:
            vulnerabilities.append(Vulnerability(
                type='regime_specific',
                severity='high',
                evidence=f"Only profitable in {profitable_regimes} regime(s): {[k for k,v in regime_returns.items() if v > 0]}",
                suggested_fix="Add regime diversity gate or adjust regime-specific parameters"
            ))
        
        # 4. MDD 위험
        mdd = abs(result.get('mdd', 0))
        if mdd > 0.25:
            vulnerabilities.append(Vulnerability(
                type='tail_risk',
                severity='high' if mdd > 0.35 else 'medium',
                evidence=f"Maximum drawdown {mdd*100:.1f}% exceeds comfort level",
                suggested_fix="Reduce position sizing or add MDD-triggered cash rule"
            ))
        
        # 5. 거래 횟수 부족 (통계적 유의성)
        trade_count = result.get('trade_count', result.get('num_trades', 100))
        if trade_count < self.THRESHOLDS['min_trade_count']:
            vulnerabilities.append(Vulnerability(
                type='insufficient_data',
                severity='medium',
                evidence=f"Only {trade_count} trades - results may not be statistically significant",
                suggested_fix="Extend backtest period or relax filters"
            ))
        
        # 6. 집중도 위험
        max_stock_weight = data_stats.get('max_single_stock_pct', 0)
        if max_stock_weight > self.THRESHOLDS['max_single_stock_pct']:
            vulnerabilities.append(Vulnerability(
                type='concentration_risk',
                severity='medium',
                evidence=f"Single stock weight {max_stock_weight*100:.0f}% is too high",
                suggested_fix="Add max_position_pct constraint"
            ))
        
        # 7. 데이터 품질 문제
        missing_rate = data_stats.get('missing_rate', 0)
        if missing_rate > 0.05:
            vulnerabilities.append(Vulnerability(
                type='data_quality',
                severity='medium' if missing_rate < 0.10 else 'high',
                evidence=f"Data missing rate {missing_rate*100:.1f}% may bias results",
                suggested_fix="Review data sources and handling of missing values"
            ))
        
        return vulnerabilities
    
    def _generate_failure_scenarios(self, candidate: dict, result: dict) -> List[str]:
        """실패 시나리오 생성"""
        scenarios = []
        
        # 기본 시나리오
        mdd = abs(result.get('mdd', 0.20))
        
        scenarios.append(f"VIX spike to 50+ with rate hike → Estimated MDD -{mdd*1.5*100:.0f}%")
        scenarios.append(f"Flash crash (-10% intraday) → Stop-loss cascade, slippage 3x")
        scenarios.append(f"Sector rotation (tech→value) → Holdings underperform 20%")
        scenarios.append(f"Liquidity crisis → Unable to exit at assumed prices")
        
        # 파라미터 기반 시나리오
        params = candidate.get('params', {})
        if params.get('time_stop_days', 20) < 15:
            scenarios.append(f"Whipsaw market → Frequent stops triggered, high turnover cost")
        
        return scenarios
    
    def _suggest_gate_improvements(self, vulnerabilities: List[Vulnerability]) -> List[str]:
        """Gate 개선 제안"""
        suggestions = []
        
        vuln_types = [v.type for v in vulnerabilities]
        
        if 'overfitting' in vuln_types:
            suggestions.append("Add cross-validation gate with multiple time periods")
        if 'regime_specific' in vuln_types:
            suggestions.append("Add regime diversity check (profitable in ≥2 regimes)")
        if 'cost_blind' in vuln_types:
            suggestions.append("Scale turnover penalty with volatility regime")
        if 'tail_risk' in vuln_types:
            suggestions.append("Add worst-month limit gate (-12% max)")
        if 'concentration_risk' in vuln_types:
            suggestions.append("Enforce max 20% per stock, 40% per sector")
        
        return suggestions
    
    def _call_llm_review(self, candidate: dict, result: dict, data_stats: dict) -> Optional[dict]:
        """LLM 강화 리뷰 (가능한 경우)"""
        try:
            # OpenAI API 체크
            api_key = os.environ.get('OPENAI_API_KEY')
            if not api_key:
                return None
            
            from openai import OpenAI
            client = OpenAI(api_key=api_key)
            
            user_prompt = f"""Review this trading strategy candidate:

Candidate Parameters: {json.dumps(candidate.get('params', {}), indent=2)}

Backtest Results:
- Sharpe: {result.get('sharpe', 'N/A')}
- MDD: {result.get('mdd', 'N/A')}
- Turnover: {result.get('turnover', 'N/A')}
- Total Return: {result.get('total_return', 'N/A')}

Data Statistics:
{json.dumps(data_stats, indent=2, default=str)}

Find vulnerabilities and suggest improvements."""

            response = client.chat.completions.create(
                model="gpt-4-turbo",
                messages=[
                    {"role": "system", "content": self.SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt}
                ],
                max_tokens=1000,
                temperature=0.3
            )
            
            content = response.choices[0].message.content
            
            # JSON 파싱
            if '```json' in content:
                content = content.split('```json')[1].split('```')[0]
            
            parsed = json.loads(content)
            
            # Vulnerability 객체로 변환
            vulns = []
            for v in parsed.get('vulnerabilities', []):
                vulns.append(Vulnerability(
                    type=v.get('type', 'unknown'),
                    severity=v.get('severity', 'medium'),
                    evidence=v.get('evidence', ''),
                    suggested_fix=v.get('suggested_fix', '')
                ))
            
            return {
                'vulnerabilities': vulns,
                'failure_scenarios': parsed.get('failure_scenarios', []),
                'gate_suggestions': parsed.get('gate_suggestions', [])
            }
            
        except Exception as e:
            print(f"[RedTeam] LLM review skipped: {e}")
            return None
    
    def _make_recommendation(self, vulnerabilities: List[Vulnerability]) -> tuple:
        """최종 판정"""
        critical_count = sum(1 for v in vulnerabilities if v.severity == 'critical')
        high_count = sum(1 for v in vulnerabilities if v.severity == 'high')
        medium_count = sum(1 for v in vulnerabilities if v.severity == 'medium')
        
        if critical_count > 0 or high_count >= 3:
            return 'REJECT', 0.8
        elif high_count >= 1 or medium_count >= 3:
            return 'CONDITIONAL_PASS', 0.6
        else:
            return 'PASS', 0.7
    
    def _generate_summary(self, vulnerabilities: List[Vulnerability], recommendation: str) -> str:
        """요약 생성"""
        critical_count = sum(1 for v in vulnerabilities if v.severity == 'critical')
        high_count = sum(1 for v in vulnerabilities if v.severity == 'high')
        
        if recommendation == 'REJECT':
            return f"⛔ 거부 권고: {critical_count}개 치명적, {high_count}개 심각한 취약점 발견. 재설계 필요."
        elif recommendation == 'CONDITIONAL_PASS':
            return f"⚠️ 조건부 통과: {high_count}개 심각한 취약점 있음. 모니터링 강화 필요."
        else:
            return f"✅ 통과: 주요 취약점 없음. 정상 배포 가능."
    
    def _save_review(self, review: RedTeamReview):
        """리뷰 이력 저장"""
        self.review_history.append(review.to_dict())
        
        try:
            history_path = Path('red_team_reviews.json')
            with open(history_path, 'w', encoding='utf-8') as f:
                json.dump(self.review_history[-50:], f, indent=2, ensure_ascii=False)
        except Exception:
            pass


# === Test ===
if __name__ == "__main__":
    print("=" * 60)
    print("AI Red Team v1.0 - Test")
    print("=" * 60)
    
    red_team = AIRedTeam()
    
    # Mock 데이터
    candidate = {
        'id': 'test_001',
        'params': {'time_stop_days': 15, 'min_score_risk_on': 65}
    }
    
    backtest_result = {
        'sharpe': 1.2,
        'is_sharpe': 1.5,
        'oos_sharpe': 0.8,  # 과최적화 신호
        'mdd': -0.28,
        'turnover': 0.9,  # 높은 회전율
        'total_return': 0.35,
        'trade_count': 45
    }
    
    data_stats = {
        'missing_rate': 0.03,
        'max_single_stock_pct': 0.18
    }
    
    print("\n[1] Reviewing candidate...")
    review = red_team.review_candidate(candidate, backtest_result, data_stats)
    
    print(f"\n[2] Results:")
    print(f"   Recommendation: {review.recommendation}")
    print(f"   Confidence: {review.confidence}")
    print(f"   Summary: {review.summary}")
    
    print(f"\n[3] Vulnerabilities ({len(review.vulnerabilities)}):")
    for v in review.vulnerabilities:
        print(f"   [{v.severity.upper()}] {v.type}: {v.evidence[:60]}...")
    
    print(f"\n[4] Failure Scenarios:")
    for s in review.failure_scenarios[:3]:
        print(f"   - {s}")
    
    print(f"\n[5] Gate Suggestions:")
    for g in review.gate_suggestions[:3]:
        print(f"   - {g}")
    
    print("\n[OK] AI Red Team Ready")
