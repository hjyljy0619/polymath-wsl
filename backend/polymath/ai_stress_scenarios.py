# -*- coding: utf-8 -*-
"""
AI Stress Scenarios v1.0 (3D: 스트레스 시나리오 자동 생성)
========================================================
과거 위기 구간 요약 + 유사 스트레스 시나리오 생성

목적:
- 고수는 "이 전략이 어떤 위기에서 죽는지"를 먼저 봄
- "어떤 신호가 깨지면 이 전략이 죽는지" 자동 생산
- Gate 3 (Stress Test) 확장

금지사항:
- 가짜 수익 데이터 생성 ❌
- 스트레스 조건/테스트 프레임만 생성 ✅

출력:
- historical_crises: 과거 위기 요약
- synthetic_scenarios: 생성된 시나리오
- test_framework: 테스트 방법

사용:
    generator = AIStressScenarios()
    scenarios = generator.generate_scenarios(candidate_params)
"""

import json
from datetime import datetime
from pathlib import Path
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Optional


@dataclass
class HistoricalCrisis:
    """과거 위기 사건"""
    name: str
    period: str  # "2008-09 to 2009-03"
    trigger: str
    vix_peak: float
    spx_drawdown: float
    duration_days: int
    key_characteristics: List[str] = field(default_factory=list)


@dataclass
class StressScenario:
    """스트레스 시나리오"""
    name: str
    scenario_type: str  # historical, synthetic, extreme
    conditions: Dict[str, float] = field(default_factory=dict)
    expected_impact: str = ""
    test_method: str = ""


@dataclass
class StressTestFramework:
    """스트레스 테스트 프레임워크"""
    generation_date: str = field(default_factory=lambda: datetime.now().strftime('%Y-%m-%d'))
    
    historical_crises: List[HistoricalCrisis] = field(default_factory=list)
    synthetic_scenarios: List[StressScenario] = field(default_factory=list)
    
    test_instructions: List[str] = field(default_factory=list)
    pass_criteria: Dict[str, float] = field(default_factory=dict)
    
    def to_dict(self) -> dict:
        result = asdict(self)
        result['historical_crises'] = [asdict(c) for c in self.historical_crises]
        result['synthetic_scenarios'] = [asdict(s) for s in self.synthetic_scenarios]
        return result


class AIStressScenarios:
    """
    AI 스트레스 시나리오 생성기
    
    과거 위기를 분석하고 유사 시나리오를 생성합니다.
    """
    
    # 주요 역사적 위기
    HISTORICAL_CRISES = [
        HistoricalCrisis(
            name="2008 금융위기 (GFC)",
            period="2008-09 to 2009-03",
            trigger="서브프라임 모기지 + 리먼 파산",
            vix_peak=80.86,
            spx_drawdown=-0.57,
            duration_days=180,
            key_characteristics=[
                "급격한 유동성 위기",
                "섹터 무차별 하락",
                "상관관계 급등 (diversification 실패)",
                "연속 데이-갭 다운"
            ]
        ),
        HistoricalCrisis(
            name="2020 코로나 크래시",
            period="2020-02 to 2020-03",
            trigger="코로나19 팬데믹 + 유가 전쟁",
            vix_peak=82.69,
            spx_drawdown=-0.34,
            duration_days=33,
            key_characteristics=[
                "초고속 하락 (23일에 -34%)",
                "V자 반등",
                "변동성 극단",
                "섹터별 편차 극심"
            ]
        ),
        HistoricalCrisis(
            name="2022 인플레이션 베어마켓",
            period="2022-01 to 2022-10",
            trigger="금리 급등 + 인플레이션",
            vix_peak=36.45,
            spx_drawdown=-0.25,
            duration_days=280,
            key_characteristics=[
                "완만하지만 지속적 하락",
                "성장주 폭락",
                "채권 동시 하락",
                "Bear market rally 반복"
            ]
        ),
        HistoricalCrisis(
            name="2010 플래시 크래시",
            period="2010-05-06",
            trigger="HFT 알고리즘 + 유동성 붕괴",
            vix_peak=40.95,
            spx_drawdown=-0.09,
            duration_days=1,
            key_characteristics=[
                "장중 -9% 급락 후 회복",
                "스톱로스 연쇄 발동",
                "유동성 증발",
                "호가 스프레드 폭발"
            ]
        ),
        HistoricalCrisis(
            name="2018 Volmageddon",
            period="2018-02-05",
            trigger="변동성 ETP 붕괴",
            vix_peak=50.30,
            spx_drawdown=-0.10,
            duration_days=14,
            key_characteristics=[
                "변동성 숏 전략 폭발",
                "VIX 하루에 2배",
                "기술적 매도 압력",
                "빠른 회복"
            ]
        )
    ]
    
    # 합성 시나리오 템플릿
    SYNTHETIC_TEMPLATES = [
        {
            "name": "금리 쇼크 (Rate Shock)",
            "conditions": {"rate_change_bps": 100, "bond_drawdown": -0.15, "duration_weeks": 4},
            "expected_impact": "성장주 -20%, 금융주 +5%, 채권 -15%",
            "test_method": "Apply rate sensitivity to holdings, measure portfolio MDD"
        },
        {
            "name": "유동성 증발 (Liquidity Drought)",
            "conditions": {"volume_drop_pct": -80, "spread_mult": 5, "duration_days": 5},
            "expected_impact": "슬리피지 5x, 스톱로스 미체결, 강제청산 위험",
            "test_method": "Simulate exit at 2x-3x normal slippage"
        },
        {
            "name": "섹터 로테이션 급변",
            "conditions": {"leader_sector_drop": -0.25, "laggard_sector_rise": 0.15, "rotation_days": 20},
            "expected_impact": "모멘텀 전략 역풍, 집중 포트폴리오 피해",
            "test_method": "Simulate 180-degree sector rotation"
        },
        {
            "name": "상관관계 붕괴",
            "conditions": {"correlation_spike": 0.9, "diversification_failure": True, "all_down": True},
            "expected_impact": "분산투자 무의미, 모든 자산 동시 하락",
            "test_method": "Apply correlation=0.9 to all holdings"
        },
        {
            "name": "블랙스완 (VIX 100+)",
            "conditions": {"vix_level": 100, "daily_moves_pct": 10, "gap_risk": True},
            "expected_impact": "옵션 헤지 붕괴, 갭 손실, 시스템 불능",
            "test_method": "Simulate 2008-level moves with current portfolio"
        },
        {
            "name": "스태그플레이션",
            "conditions": {"inflation_pct": 8, "growth_pct": -2, "rates_high": True, "duration_months": 12},
            "expected_impact": "주식/채권 동반 하락, 가치주 상대 강세",
            "test_method": "Backtest 1970s-style conditions"
        }
    ]
    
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
    
    def generate_scenarios(self, candidate_params: dict = None,
                           focus_areas: List[str] = None) -> StressTestFramework:
        """
        스트레스 시나리오 생성
        
        Args:
            candidate_params: 후보 파라미터 (취약점 분석용)
            focus_areas: 집중할 영역 ['volatility', 'liquidity', 'sector', 'rate']
            
        Returns:
            StressTestFramework 객체
        """
        framework = StressTestFramework()
        
        # 1. 과거 위기 추가
        framework.historical_crises = self.HISTORICAL_CRISES.copy()
        
        # 2. 합성 시나리오 생성
        synthetic = []
        for template in self.SYNTHETIC_TEMPLATES:
            scenario = StressScenario(
                name=template['name'],
                scenario_type='synthetic',
                conditions=template['conditions'],
                expected_impact=template['expected_impact'],
                test_method=template['test_method']
            )
            synthetic.append(scenario)
        
        # 3. 후보 파라미터 기반 맞춤 시나리오
        if candidate_params:
            custom_scenarios = self._generate_custom_scenarios(candidate_params)
            synthetic.extend(custom_scenarios)
        
        framework.synthetic_scenarios = synthetic
        
        # 4. 테스트 지침
        framework.test_instructions = [
            "각 역사적 위기 기간에 대해 백테스트 실행",
            "합성 시나리오 조건 적용 후 MDD 측정",
            "worst-month가 -15% 초과하면 FAIL",
            "VIX 40+ 구간에서 수익이면 BONUS"
        ]
        
        # 5. 통과 기준
        framework.pass_criteria = {
            'max_historical_mdd': -0.35,
            'worst_month_limit': -0.15,
            'min_crisis_survival_rate': 0.8,  # 80% 이상 위기에서 생존
            'max_synthetic_mdd': -0.25
        }
        
        # 저장
        self._save_framework(framework)
        
        return framework
    
    def _generate_custom_scenarios(self, params: dict) -> List[StressScenario]:
        """후보 파라미터 기반 맞춤 시나리오"""
        scenarios = []
        
        # 파라미터에서 취약점 추론
        time_stop = params.get('time_stop_days', 20)
        min_score = params.get('min_score_risk_on', 60)
        
        # 짧은 time_stop = 휩소 취약
        if time_stop < 15:
            scenarios.append(StressScenario(
                name=f"휩소 마켓 (time_stop={time_stop})",
                scenario_type='custom',
                conditions={'whipsaw_pct': 0.05, 'frequency_days': 3, 'duration_weeks': 4},
                expected_impact=f"짧은 time_stop({time_stop}일)으로 인한 과도한 거래",
                test_method="Simulate ±5% moves every 3 days"
            ))
        
        # 낮은 min_score = 품질 종목 부족 시 취약
        if min_score < 65:
            scenarios.append(StressScenario(
                name=f"품질 드라이아웃 (min_score={min_score})",
                scenario_type='custom',
                conditions={'quality_shortage': True, 'candidates_available': 2},
                expected_impact=f"낮은 기준({min_score}점)이 저질 종목 편입 허용",
                test_method="Test with only bottom-tier stocks passing"
            ))
        
        return scenarios
    
    def get_applicable_scenarios(self, current_vix: float, 
                                  current_regime: str) -> List[StressScenario]:
        """현재 상황에 적용 가능한 시나리오"""
        applicable = []
        
        all_scenarios = [
            StressScenario(
                name=c.name, 
                scenario_type='historical',
                conditions={'vix_peak': c.vix_peak, 'spx_drawdown': c.spx_drawdown},
                expected_impact=f"MDD {c.spx_drawdown*100:.0f}%, {c.duration_days}일",
                test_method=f"Backtest {c.period}"
            )
            for c in self.HISTORICAL_CRISES
        ]
        
        all_scenarios.extend([
            StressScenario(
                name=t['name'],
                scenario_type='synthetic',
                conditions=t['conditions'],
                expected_impact=t['expected_impact'],
                test_method=t['test_method']
            )
            for t in self.SYNTHETIC_TEMPLATES
        ])
        
        # VIX 기반 필터링
        for s in all_scenarios:
            vix_in_scenario = s.conditions.get('vix_peak', s.conditions.get('vix_level', 30))
            
            # 현재 VIX보다 높은 시나리오만 (실제 스트레스 테스트)
            if vix_in_scenario > current_vix:
                applicable.append(s)
        
        return applicable[:5]  # 최대 5개
    
    def _save_framework(self, framework: StressTestFramework):
        """프레임워크 저장"""
        try:
            path = Path('stress_test_framework.json')
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(framework.to_dict(), f, indent=2, ensure_ascii=False)
        except:
            pass


# === Test ===
if __name__ == "__main__":
    print("=" * 60)
    print("AI Stress Scenarios v1.0 - Test")
    print("=" * 60)
    
    generator = AIStressScenarios()
    
    # 시나리오 생성
    print("\n[1] Generating stress scenarios...")
    params = {'time_stop_days': 12, 'min_score_risk_on': 55}
    framework = generator.generate_scenarios(candidate_params=params)
    
    print(f"\n[2] Historical Crises ({len(framework.historical_crises)}):")
    for crisis in framework.historical_crises[:3]:
        print(f"   - {crisis.name}: MDD {crisis.spx_drawdown*100:.0f}%, VIX peak {crisis.vix_peak:.0f}")
    
    print(f"\n[3] Synthetic Scenarios ({len(framework.synthetic_scenarios)}):")
    for scenario in framework.synthetic_scenarios[:5]:
        print(f"   - [{scenario.scenario_type.upper()}] {scenario.name}")
        print(f"     Impact: {scenario.expected_impact[:60]}...")
    
    print(f"\n[4] Pass Criteria:")
    for key, val in framework.pass_criteria.items():
        print(f"   - {key}: {val}")
    
    # 현재 상황 적용
    print("\n[5] Applicable scenarios for VIX=22, CAUTION:")
    applicable = generator.get_applicable_scenarios(current_vix=22, current_regime='CAUTION')
    for s in applicable:
        print(f"   - {s.name}")
    
    print("\n[OK] AI Stress Scenarios Ready")
