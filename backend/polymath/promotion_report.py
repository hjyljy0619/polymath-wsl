# -*- coding: utf-8 -*-
"""
Promotion Report Generator v1.0 (ADD-3)
=======================================
[ADD-3] 프로모션(승격) 원클릭 리포트

목적:
- Gate1~4 결과 + ShadowHoldout 결과
- 변경 diff + 기대효용(비용 포함)
- HTML/MD 자동 생성

사용:
    reporter = PromotionReportGenerator()
    report_path = reporter.generate(
        champion={'id': 1, 'params': {...}},
        gate_results={...},
        shadow_result={...}
    )
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional


class PromotionReportGenerator:
    """
    [ADD-3] 승격 리포트 생성기
    
    Gate 통과 결과, Shadow 검증 결과, 파라미터 변경 diff 등을
    HTML/MD 포맷으로 자동 생성합니다.
    """
    
    REPORT_DIR = Path('promotion_reports')
    
    def __init__(self, output_dir: str = None):
        self.output_dir = Path(output_dir) if output_dir else self.REPORT_DIR
        self.output_dir.mkdir(exist_ok=True)
    
    def generate(self, 
                 champion: dict,
                 gate_results: Dict[str, dict],
                 shadow_result: dict = None,
                 config_diff: dict = None,
                 expected_utility: dict = None,
                 format: str = 'md') -> str:
        """
        승격 리포트 생성
        
        Args:
            champion: 승격 후보 정보
            gate_results: Gate별 검증 결과
            shadow_result: Shadow Holdout 검증 결과
            config_diff: 설정 변경 내용
            expected_utility: 기대 효용 (비용 포함)
            format: 출력 포맷 ('md' or 'html')
            
        Returns:
            생성된 리포트 파일 경로
        """
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        champion_id = champion.get('id', 'unknown')
        
        if format == 'md':
            content = self._generate_markdown(champion, gate_results, shadow_result, 
                                              config_diff, expected_utility)
            filename = f"promotion_{champion_id}_{timestamp}.md"
        else:
            content = self._generate_html(champion, gate_results, shadow_result,
                                          config_diff, expected_utility)
            filename = f"promotion_{champion_id}_{timestamp}.html"
        
        filepath = self.output_dir / filename
        
        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(content)
            print(f"[PromotionReport] Generated: {filepath}")
            return str(filepath)
        except Exception as e:
            print(f"[PromotionReport] Failed to save: {e}")
            return None
    
    def _generate_markdown(self, champion, gate_results, shadow_result, 
                           config_diff, expected_utility) -> str:
        """Markdown 리포트 생성"""
        lines = []
        
        # 헤더
        lines.append(f"# Champion Promotion Report")
        lines.append(f"\n**Champion ID**: {champion.get('id', 'N/A')}")
        lines.append(f"**Generated**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append("")
        
        # Gate 결과
        lines.append("## Gate Validation Results\n")
        lines.append("| Gate | Status | Details |")
        lines.append("|------|--------|---------|")
        
        gate_order = ['Gate0_MetaPolicy', 'Gate1_Safety', 'Gate2_WalkForward', 
                      'Gate3_StressTest', 'Gate4_FrozenEval']
        for gate in gate_order:
            if gate in gate_results:
                result = gate_results[gate]
                status = "✅ PASS" if result.get('passed', False) else "❌ FAIL"
                details = result.get('reason', result.get('message', '-'))[:50]
                lines.append(f"| {gate.replace('_', ' ')} | {status} | {details} |")
        
        lines.append("")
        
        # Shadow Holdout 결과
        if shadow_result:
            lines.append("## Shadow Holdout Result\n")
            degradation = shadow_result.get('no_degradation', True)
            lines.append(f"- **Status**: {'✅ No Degradation' if degradation else '⚠️ Degradation Detected'}")
            
            if shadow_result.get('current_metrics'):
                metrics = shadow_result['current_metrics']
                lines.append(f"- **Sharpe**: {metrics.get('sharpe', 'N/A'):.2f}")
                lines.append(f"- **MDD**: {metrics.get('mdd', 'N/A'):.1%}")
                lines.append(f"- **Return**: {metrics.get('total_return', 'N/A'):.1%}")
            
            if shadow_result.get('warnings'):
                lines.append("\n**Warnings**:")
                for w in shadow_result['warnings'][:3]:
                    lines.append(f"- ⚠️ {w}")
            
            lines.append("")
        
        # Config 변경 내용
        if config_diff:
            lines.append("## Parameter Changes\n")
            lines.append("| Parameter | Before | After | Change |")
            lines.append("|-----------|--------|-------|--------|")
            
            for param, values in config_diff.items():
                before = values.get('before', 'N/A')
                after = values.get('after', 'N/A')
                try:
                    change = f"{float(after) - float(before):+.4f}"
                except:
                    change = "N/A"
                lines.append(f"| {param} | {before} | {after} | {change} |")
            
            lines.append("")
        
        # 기대 효용
        if expected_utility:
            lines.append("## Expected Utility (Net of Costs)\n")
            lines.append(f"- **Expected Annual Return**: {expected_utility.get('expected_return', 'N/A'):.1%}")
            lines.append(f"- **Expected MDD**: {expected_utility.get('expected_mdd', 'N/A'):.1%}")
            lines.append(f"- **Annual Cost Deduction**: {expected_utility.get('cost_deduction', 'N/A'):.2%}")
            lines.append(f"- **Net Expected Return**: {expected_utility.get('net_return', 'N/A'):.1%}")
            lines.append("")
        
        # 권장 조치
        all_passed = all(r.get('passed', False) for r in gate_results.values())
        shadow_ok = shadow_result.get('no_degradation', True) if shadow_result else True
        
        lines.append("## Recommendation\n")
        if all_passed and shadow_ok:
            lines.append("✅ **APPROVED FOR PROMOTION**")
            lines.append("\nAll gates passed and no shadow degradation detected.")
        elif all_passed and not shadow_ok:
            lines.append("⚠️ **MANUAL REVIEW REQUIRED**")
            lines.append("\nAll gates passed but shadow degradation detected.")
            lines.append("Recommend monitoring for additional 2 weeks before full promotion.")
        else:
            lines.append("❌ **NOT RECOMMENDED FOR PROMOTION**")
            lines.append("\nOne or more gates failed. Review gate results above.")
        
        lines.append("\n---")
        lines.append(f"*Report generated by PromotionReportGenerator v1.0*")
        
        return "\n".join(lines)
    
    def _generate_html(self, champion, gate_results, shadow_result,
                       config_diff, expected_utility) -> str:
        """HTML 리포트 생성"""
        md_content = self._generate_markdown(champion, gate_results, shadow_result,
                                             config_diff, expected_utility)
        
        # 간단한 HTML 래핑
        html = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>Champion Promotion Report</title>
    <style>
        body {{ font-family: Arial, sans-serif; max-width: 800px; margin: 40px auto; padding: 0 20px; }}
        h1 {{ color: #333; border-bottom: 2px solid #007bff; padding-bottom: 10px; }}
        h2 {{ color: #555; margin-top: 30px; }}
        table {{ border-collapse: collapse; width: 100%; margin: 10px 0; }}
        th, td {{ border: 1px solid #ddd; padding: 8px; text-align: left; }}
        th {{ background-color: #f2f2f2; }}
        .pass {{ color: green; }}
        .fail {{ color: red; }}
        pre {{ background: #f4f4f4; padding: 10px; overflow-x: auto; }}
    </style>
</head>
<body>
<pre>{md_content}</pre>
</body>
</html>"""
        return html


def generate_promotion_report(champion: dict,
                              gate_results: Dict[str, dict],
                              shadow_result: dict = None) -> Optional[str]:
    """
    편의 함수: 승격 리포트 즉시 생성
    
    Returns:
        생성된 리포트 경로
    """
    reporter = PromotionReportGenerator()
    return reporter.generate(champion, gate_results, shadow_result)


# === Test ===
if __name__ == "__main__":
    print("=" * 60)
    print("Promotion Report Generator v1.0 - Test")
    print("=" * 60)
    
    # Mock 데이터
    champion = {'id': 5, 'params': {'time_stop_days': 20, 'min_score_risk_on': 65}}
    
    gate_results = {
        'Gate0_MetaPolicy': {'passed': True, 'reason': 'Weights sum OK'},
        'Gate1_Safety': {'passed': True, 'reason': 'All params within bounds'},
        'Gate2_WalkForward': {'passed': True, 'reason': '4/4 windows passed'},
        'Gate3_StressTest': {'passed': True, 'reason': 'Crisis MDD OK'},
        'Gate4_FrozenEval': {'passed': True, 'reason': 'Sharpe 0.8, MDD 12%'},
    }
    
    shadow_result = {
        'no_degradation': True,
        'current_metrics': {'sharpe': 0.85, 'mdd': 0.12, 'total_return': 0.15},
        'warnings': []
    }
    
    reporter = PromotionReportGenerator()
    path = reporter.generate(champion, gate_results, shadow_result)
    
    if path:
        print(f"\n[OK] Report generated: {path}")
    else:
        print("\n[FAIL] Report generation failed")
