# -*- coding: utf-8 -*-
"""
AI Operations Monitor v1.0 (3E: 운영 모니터링 AI)
================================================
성과 드리프트, 체결비용 급증, 슬리피지 확대, 신호 빈도 급변, 데이터 결측률 상승 감시

목적:
- 이상 상태 조기 감지
- "왜 위험한지 / 어떤 조치가 필요한지" AI 요약
- 자동 중단/알림 트리거

출력:
- alerts: 경보 목록 (type, severity, detail)
- action_required: 필요 조치
- auto_action: 자동 수행 조치
- summary: AI 요약

사용:
    monitor = AIOpsMonitor()
    status = monitor.check_all()
"""

import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Optional


@dataclass
class Alert:
    """운영 경보"""
    alert_type: str
    severity: str  # info, warning, critical
    detail: str
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    suggested_action: str = ""


@dataclass
class OpsStatus:
    """운영 상태 리포트"""
    check_time: str = field(default_factory=lambda: datetime.now().strftime('%Y-%m-%d %H:%M'))
    overall_status: str = "HEALTHY"  # HEALTHY, WARNING, CRITICAL, HALTED
    
    alerts: List[Alert] = field(default_factory=list)
    
    action_required: str = ""
    auto_action: str = ""
    
    metrics: Dict[str, float] = field(default_factory=dict)
    summary: str = ""
    
    evolution_allowed: bool = True
    trading_allowed: bool = True
    
    def to_dict(self) -> dict:
        result = asdict(self)
        result['alerts'] = [asdict(a) for a in self.alerts]
        return result
    
    @property
    def critical_count(self) -> int:
        return sum(1 for a in self.alerts if a.severity == 'critical')


class AIOpsMonitor:
    """
    AI 운영 모니터링
    
    시스템 상태를 종합 모니터링하고 이상 시 경보 발생
    """
    
    # 모니터링 임계값
    THRESHOLDS = {
        'sharpe_drop_warning': 0.3,      # 베이스라인 대비 30% 하락 시 경고
        'sharpe_drop_critical': 0.5,     # 50% 하락 시 심각
        'mdd_warning': 0.12,             # MDD 12% 경고
        'mdd_critical': 0.18,            # MDD 18% 심각
        'slippage_mult_warning': 2.0,    # 예상 슬리피지의 2배 경고
        'slippage_mult_critical': 3.0,   # 3배 심각
        'turnover_spike': 1.5,           # 평균 대비 1.5배 이상 경고
        'data_missing_warning': 0.05,    # 5% 이상 결측 경고
        'data_missing_critical': 0.15,   # 15% 이상 심각
        'signal_freq_change': 0.5,       # 신호 빈도 50% 이상 변화 경고
    }
    
    def __init__(self, config_path: str = 'deployment_config.json'):
        self.config_path = Path(config_path)
        self.config = self._load_config()
        self.baseline = self._load_baseline()
    
    def _load_config(self) -> dict:
        if self.config_path.exists():
            try:
                with open(self.config_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except:
                pass
        return {}
    
    def _load_baseline(self) -> dict:
        """베이스라인 메트릭 로드"""
        baseline_path = Path('ops_baseline.json')
        if baseline_path.exists():
            try:
                with open(baseline_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except:
                pass
        return {
            'sharpe': 1.0,
            'mdd': 0.10,
            'avg_slippage_bps': 20,
            'avg_turnover': 0.5,
            'signal_frequency': 10  # 월 평균 신호 수
        }
    
    def check_all(self, 
                  current_metrics: dict = None,
                  data_quality: dict = None,
                  trading_stats: dict = None) -> OpsStatus:
        """
        전체 운영 상태 체크
        
        Args:
            current_metrics: 현재 성과 메트릭
            data_quality: 데이터 품질 정보
            trading_stats: 거래 통계
            
        Returns:
            OpsStatus 객체
        """
        status = OpsStatus()
        alerts = []
        
        # 1. 성과 드리프트 체크
        if current_metrics:
            perf_alerts = self._check_performance_drift(current_metrics)
            alerts.extend(perf_alerts)
        
        # 2. 거래 비용 체크
        if trading_stats:
            cost_alerts = self._check_trading_costs(trading_stats)
            alerts.extend(cost_alerts)
        
        # 3. 데이터 품질 체크
        if data_quality:
            data_alerts = self._check_data_quality(data_quality)
            alerts.extend(data_alerts)
        
        # 4. 시스템 상태 체크
        system_alerts = self._check_system_status()
        alerts.extend(system_alerts)
        
        # 5. 파일 기반 상태 체크
        file_alerts = self._check_file_status()
        alerts.extend(file_alerts)
        
        status.alerts = alerts
        
        # 전체 상태 결정
        critical_count = sum(1 for a in alerts if a.severity == 'critical')
        warning_count = sum(1 for a in alerts if a.severity == 'warning')
        
        if critical_count > 0:
            status.overall_status = 'CRITICAL'
            status.evolution_allowed = False
            status.auto_action = "Evolution HALTED due to critical alerts"
        elif warning_count >= 3:
            status.overall_status = 'WARNING'
            status.evolution_allowed = False
            status.auto_action = "Evolution PAUSED for review"
        elif warning_count > 0:
            status.overall_status = 'WARNING'
        else:
            status.overall_status = 'HEALTHY'
        
        # 조치 필요 사항
        if critical_count > 0:
            status.action_required = f"URGENT: {critical_count} critical issues require immediate attention"
        elif warning_count > 0:
            status.action_required = f"Review recommended: {warning_count} warnings detected"
        
        # 요약 생성
        status.summary = self._generate_summary(status)
        status.metrics = current_metrics or {}
        
        # 저장
        self._save_status(status)
        
        return status
    
    def _check_performance_drift(self, metrics: dict) -> List[Alert]:
        """성과 드리프트 체크"""
        alerts = []
        
        current_sharpe = metrics.get('sharpe', 0)
        baseline_sharpe = self.baseline.get('sharpe', 1.0)
        
        if baseline_sharpe > 0:
            sharpe_drop = 1 - (current_sharpe / baseline_sharpe)
            
            if sharpe_drop > self.THRESHOLDS['sharpe_drop_critical']:
                alerts.append(Alert(
                    alert_type='performance_drift',
                    severity='critical',
                    detail=f"Sharpe dropped {sharpe_drop*100:.0f}% from baseline ({baseline_sharpe:.2f} → {current_sharpe:.2f})",
                    suggested_action="Review recent changes, consider rollback"
                ))
            elif sharpe_drop > self.THRESHOLDS['sharpe_drop_warning']:
                alerts.append(Alert(
                    alert_type='performance_drift',
                    severity='warning',
                    detail=f"Sharpe dropped {sharpe_drop*100:.0f}% from baseline",
                    suggested_action="Monitor closely"
                ))
        
        # MDD 체크
        current_mdd = abs(metrics.get('mdd', 0))
        
        if current_mdd > self.THRESHOLDS['mdd_critical']:
            alerts.append(Alert(
                alert_type='mdd_exceeded',
                severity='critical',
                detail=f"MDD {current_mdd*100:.1f}% exceeds critical threshold",
                suggested_action="Reduce exposure immediately"
            ))
        elif current_mdd > self.THRESHOLDS['mdd_warning']:
            alerts.append(Alert(
                alert_type='mdd_exceeded',
                severity='warning',
                detail=f"MDD {current_mdd*100:.1f}% approaching limit",
                suggested_action="Consider position reduction"
            ))
        
        return alerts
    
    def _check_trading_costs(self, stats: dict) -> List[Alert]:
        """거래 비용 체크"""
        alerts = []
        
        # 슬리피지 체크
        actual_slippage = stats.get('avg_slippage_bps', 0)
        expected_slippage = self.baseline.get('avg_slippage_bps', 20)
        
        if expected_slippage > 0:
            slippage_mult = actual_slippage / expected_slippage
            
            if slippage_mult > self.THRESHOLDS['slippage_mult_critical']:
                alerts.append(Alert(
                    alert_type='cost_spike',
                    severity='critical',
                    detail=f"Slippage {slippage_mult:.1f}x expected ({actual_slippage:.0f} vs {expected_slippage:.0f} bps)",
                    suggested_action="Review execution venues, reduce order sizes"
                ))
            elif slippage_mult > self.THRESHOLDS['slippage_mult_warning']:
                alerts.append(Alert(
                    alert_type='cost_spike',
                    severity='warning',
                    detail=f"Slippage {slippage_mult:.1f}x expected",
                    suggested_action="Monitor execution quality"
                ))
        
        # 턴오버 스파이크
        current_turnover = stats.get('turnover', 0)
        avg_turnover = self.baseline.get('avg_turnover', 0.5)
        
        if avg_turnover > 0 and current_turnover / avg_turnover > self.THRESHOLDS['turnover_spike']:
            alerts.append(Alert(
                alert_type='turnover_spike',
                severity='warning',
                detail=f"Turnover {current_turnover/avg_turnover:.1f}x average",
                suggested_action="Review signal frequency"
            ))
        
        return alerts
    
    def _check_data_quality(self, quality: dict) -> List[Alert]:
        """데이터 품질 체크"""
        alerts = []
        
        missing_rate = quality.get('missing_rate', 0)
        
        if missing_rate > self.THRESHOLDS['data_missing_critical']:
            alerts.append(Alert(
                alert_type='data_quality',
                severity='critical',
                detail=f"Data missing rate {missing_rate*100:.1f}%",
                suggested_action="Halt trading, check data sources"
            ))
        elif missing_rate > self.THRESHOLDS['data_missing_warning']:
            alerts.append(Alert(
                alert_type='data_quality',
                severity='warning',
                detail=f"Data missing rate {missing_rate*100:.1f}%",
                suggested_action="Review data pipeline"
            ))
        
        # 제외 종목 수
        excluded_count = quality.get('excluded_count', 0)
        if excluded_count > 5:
            alerts.append(Alert(
                alert_type='data_quality',
                severity='warning',
                detail=f"{excluded_count} tickers excluded due to data issues",
                suggested_action="Review universe composition"
            ))
        
        return alerts
    
    def _check_system_status(self) -> List[Alert]:
        """시스템 상태 체크"""
        alerts = []
        
        # 쿨다운 파일 체크
        cooldown_file = Path('shadow_degradation_cooldown.json')
        if cooldown_file.exists():
            try:
                with open(cooldown_file, 'r', encoding='utf-8') as f:
                    cooldown = json.load(f)
                expires = datetime.fromisoformat(cooldown['expires_at'])
                if datetime.now() < expires:
                    days_left = (expires - datetime.now()).days
                    alerts.append(Alert(
                        alert_type='cooldown_active',
                        severity='info',
                        detail=f"Evolution cooldown active ({days_left} days remaining)",
                        suggested_action="Wait for cooldown to expire"
                    ))
            except:
                pass
        
        return alerts
    
    def _check_file_status(self) -> List[Alert]:
        """파일 기반 상태 체크"""
        alerts = []
        
        # 레드팀 리뷰 체크
        red_team_file = Path('red_team_reviews.json')
        if red_team_file.exists():
            try:
                with open(red_team_file, 'r', encoding='utf-8') as f:
                    reviews = json.load(f)
                if reviews:
                    latest = reviews[-1]
                    if latest.get('recommendation') == 'REJECT':
                        alerts.append(Alert(
                            alert_type='red_team_reject',
                            severity='warning',
                            detail=f"Latest candidate rejected by Red Team",
                            suggested_action="Review vulnerabilities before next evolution"
                        ))
            except:
                pass
        
        # 데이터 품질 리포트 체크
        dq_file = Path('data_quality_report.json')
        if dq_file.exists():
            try:
                with open(dq_file, 'r', encoding='utf-8') as f:
                    report = json.load(f)
                score = report.get('data_quality_score', 1.0)
                if score < 0.7:
                    alerts.append(Alert(
                        alert_type='data_quality_low',
                        severity='warning',
                        detail=f"Data quality score {score*100:.0f}%",
                        suggested_action="Review data issues before trading"
                    ))
            except:
                pass
        
        return alerts
    
    def _generate_summary(self, status: OpsStatus) -> str:
        """요약 생성"""
        alert_counts = {}
        for a in status.alerts:
            alert_counts[a.severity] = alert_counts.get(a.severity, 0) + 1
        
        status_emoji = {
            'HEALTHY': '✅',
            'WARNING': '⚠️',
            'CRITICAL': '⛔',
            'HALTED': '🛑'
        }
        
        summary = f"{status_emoji.get(status.overall_status, '❓')} 시스템 상태: {status.overall_status}\n"
        
        if status.alerts:
            summary += f"- 경보: {alert_counts.get('critical', 0)} critical, {alert_counts.get('warning', 0)} warning\n"
        
        if not status.evolution_allowed:
            summary += "- ⚠️ 진화 중단됨\n"
        
        if status.auto_action:
            summary += f"- 자동 조치: {status.auto_action}\n"
        
        return summary
    
    def _save_status(self, status: OpsStatus):
        """상태 저장"""
        try:
            path = Path('ops_status.json')
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(status.to_dict(), f, indent=2, ensure_ascii=False)
        except:
            pass
    
    def is_evolution_allowed(self) -> bool:
        """진화 허용 여부"""
        status = self.check_all()
        return status.evolution_allowed
    
    def set_baseline(self, metrics: dict):
        """베이스라인 설정"""
        self.baseline = metrics
        try:
            path = Path('ops_baseline.json')
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(metrics, f, indent=2)
        except:
            pass


# === Test ===
if __name__ == "__main__":
    print("=" * 60)
    print("AI Operations Monitor v1.0 - Test")
    print("=" * 60)
    
    monitor = AIOpsMonitor()
    
    # 정상 상태 테스트
    print("\n[1] Normal state test:")
    normal_metrics = {'sharpe': 0.95, 'mdd': -0.08}
    status = monitor.check_all(current_metrics=normal_metrics)
    print(f"   Status: {status.overall_status}")
    print(f"   Evolution allowed: {status.evolution_allowed}")
    
    # 경고 상태 테스트
    print("\n[2] Warning state test:")
    warning_metrics = {'sharpe': 0.6, 'mdd': -0.14}
    warning_trading = {'avg_slippage_bps': 50, 'turnover': 0.9}
    status = monitor.check_all(current_metrics=warning_metrics, trading_stats=warning_trading)
    print(f"   Status: {status.overall_status}")
    print(f"   Alerts: {len(status.alerts)}")
    for a in status.alerts:
        print(f"   - [{a.severity.upper()}] {a.alert_type}: {a.detail[:50]}...")
    
    # 심각 상태 테스트
    print("\n[3] Critical state test:")
    critical_metrics = {'sharpe': 0.3, 'mdd': -0.22}
    status = monitor.check_all(current_metrics=critical_metrics)
    print(f"   Status: {status.overall_status}")
    print(f"   Evolution allowed: {status.evolution_allowed}")
    print(f"   Auto action: {status.auto_action}")
    
    print(f"\n[4] Summary:")
    print(status.summary)
    
    print("\n[OK] AI Operations Monitor Ready")
