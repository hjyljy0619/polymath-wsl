# -*- coding: utf-8 -*-
"""
Evolution A/B Test v1.0
=======================
랜덤 변이 vs AI 가이던스 비교 테스트

목적:
- 동일 예산에서 Gate 통과율 비교
- 통과 후보의 안정성 비교
- 가이던스 효과 정량화

사용:
    ab_test = EvolutionABTest(engine, backtest_func)
    results = ab_test.run_comparison(n_trials=50)
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Dict, Callable, Optional


class EvolutionABTest:
    """
    A/B 테스트: 랜덤 변이 vs AI 가이던스
    """
    
    def __init__(self, evolution_engine, backtest_func: Callable):
        """
        Args:
            evolution_engine: EvolutionEngine 인스턴스
            backtest_func: 백테스트 함수 (params -> results)
        """
        self.engine = evolution_engine
        self.backtest_func = backtest_func
        self.results_history = []
    
    def run_comparison(self, n_trials: int = 50, 
                        candidates_per_trial: int = 5) -> dict:
        """
        A/B 비교 실행
        
        Args:
            n_trials: 시행 횟수
            candidates_per_trial: 시행당 후보 수
            
        Returns:
            {
                'random': {'pass_count': X, 'pass_rate': Y, 'avg_fitness': Z},
                'guided': {'pass_count': X, 'pass_rate': Y, 'avg_fitness': Z},
                'improvement': {...}
            }
        """
        print("=" * 60)
        print("Evolution A/B Test: Random vs AI Guidance")
        print("=" * 60)
        print(f"Trials: {n_trials}, Candidates per trial: {candidates_per_trial}")
        
        results = {
            'random': {'passed': [], 'failed': [], 'fitness_scores': []},
            'guided': {'passed': [], 'failed': [], 'fitness_scores': []}
        }
        
        for trial in range(n_trials):
            print(f"\n[Trial {trial+1}/{n_trials}]")
            
            # A: 랜덤 변이
            random_candidates = self.engine.generate_candidates(candidates_per_trial)
            random_results = self._evaluate_candidates(random_candidates, 'random')
            results['random']['passed'].extend(random_results['passed'])
            results['random']['failed'].extend(random_results['failed'])
            results['random']['fitness_scores'].extend(random_results['fitness_scores'])
            
            # B: AI 가이던스
            guided_candidates = self.engine.generate_candidates_with_guidance(
                candidates_per_trial, self.backtest_func
            )
            guided_results = self._evaluate_candidates(guided_candidates, 'guided')
            results['guided']['passed'].extend(guided_results['passed'])
            results['guided']['failed'].extend(guided_results['failed'])
            results['guided']['fitness_scores'].extend(guided_results['fitness_scores'])
        
        # 결과 집계
        summary = self._summarize_results(results, n_trials * candidates_per_trial)
        
        # 저장
        self._save_results(summary)
        
        return summary
    
    def _evaluate_candidates(self, candidates: list, mode: str) -> dict:
        """후보 평가 (백테스트 + Gate 시뮬레이션)"""
        passed = []
        failed = []
        fitness_scores = []
        
        for candidate in candidates:
            try:
                # 백테스트 실행
                result = self.backtest_func(candidate['params'])
                
                # 적합도 계산
                fitness = self.engine.calculate_fitness(result)
                fitness_scores.append(fitness)
                
                # 간단한 Gate 시뮬레이션 (실제 Gate보다 간소화)
                mdd = abs(result.get('mdd', 0))
                sharpe = result.get('sharpe', 0)
                
                if mdd < 0.20 and sharpe > 0.3:
                    passed.append({
                        'candidate': candidate,
                        'fitness': fitness,
                        'mdd': mdd,
                        'sharpe': sharpe
                    })
                else:
                    failed.append({
                        'candidate': candidate,
                        'fitness': fitness,
                        'reason': f"MDD={mdd:.1%}, Sharpe={sharpe:.2f}"
                    })
                    
            except Exception as e:
                failed.append({
                    'candidate': candidate,
                    'reason': str(e)
                })
        
        print(f"   [{mode.upper()}] Passed: {len(passed)}/{len(candidates)}")
        return {'passed': passed, 'failed': failed, 'fitness_scores': fitness_scores}
    
    def _summarize_results(self, results: dict, total_candidates: int) -> dict:
        """결과 요약"""
        summary = {
            'timestamp': datetime.now().isoformat(),
            'total_candidates_each': total_candidates
        }
        
        for mode in ['random', 'guided']:
            data = results[mode]
            pass_count = len(data['passed'])
            pass_rate = pass_count / total_candidates if total_candidates > 0 else 0
            avg_fitness = sum(data['fitness_scores']) / len(data['fitness_scores']) if data['fitness_scores'] else 0
            
            # 통과 후보의 평균 성능
            passed_fitness = [p['fitness'] for p in data['passed']]
            avg_passed_fitness = sum(passed_fitness) / len(passed_fitness) if passed_fitness else 0
            
            summary[mode] = {
                'pass_count': pass_count,
                'pass_rate': pass_rate,
                'avg_fitness': avg_fitness,
                'avg_passed_fitness': avg_passed_fitness
            }
        
        # 개선도 계산
        random_rate = summary['random']['pass_rate']
        guided_rate = summary['guided']['pass_rate']
        
        summary['improvement'] = {
            'pass_rate_delta': guided_rate - random_rate,
            'pass_rate_ratio': guided_rate / random_rate if random_rate > 0 else float('inf'),
            'fitness_delta': summary['guided']['avg_fitness'] - summary['random']['avg_fitness'],
            'is_better': guided_rate > random_rate
        }
        
        # 결과 출력
        print("\n" + "=" * 60)
        print("A/B Test Results")
        print("=" * 60)
        print(f"\n[RANDOM]")
        print(f"   Pass Rate: {summary['random']['pass_rate']:.1%} ({summary['random']['pass_count']}/{total_candidates})")
        print(f"   Avg Fitness: {summary['random']['avg_fitness']:.2f}")
        
        print(f"\n[GUIDED]")
        print(f"   Pass Rate: {summary['guided']['pass_rate']:.1%} ({summary['guided']['pass_count']}/{total_candidates})")
        print(f"   Avg Fitness: {summary['guided']['avg_fitness']:.2f}")
        
        print(f"\n[IMPROVEMENT]")
        print(f"   Pass Rate Delta: {summary['improvement']['pass_rate_delta']:+.1%}")
        print(f"   Is Guided Better: {'✅ YES' if summary['improvement']['is_better'] else '❌ NO'}")
        
        return summary
    
    def _save_results(self, summary: dict):
        """결과 저장"""
        self.results_history.append(summary)
        
        try:
            path = Path('evolution_ab_test_results.json')
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(self.results_history, f, indent=2, ensure_ascii=False)
            print(f"\n[Saved] {path}")
        except Exception as e:
            print(f"[Save Error] {e}")


def quick_ab_test():
    """빠른 A/B 테스트 (테스트용)"""
    print("Quick A/B Test - Mock Mode")
    
    # Mock 백테스트 함수
    import random
    def mock_backtest(params):
        # 가이던스 파라미터에 약간의 성능 보너스
        bonus = 0.02 if params.get('source') == 'guided' else 0
        return {
            'total_return': random.uniform(0.05, 0.20) + bonus,
            'mdd': random.uniform(0.08, 0.25) - bonus * 2,
            'sharpe': random.uniform(0.3, 1.5) + bonus * 5
        }
    
    # Mock Evolution Engine
    from evolution_engine import EvolutionEngine
    engine = EvolutionEngine()
    
    ab_test = EvolutionABTest(engine, mock_backtest)
    results = ab_test.run_comparison(n_trials=10, candidates_per_trial=3)
    
    return results


# === Test ===
if __name__ == "__main__":
    print("=" * 60)
    print("Evolution A/B Test v1.0 - Quick Test")
    print("=" * 60)
    
    quick_ab_test()
    
    print("\n[OK] A/B Test Framework Ready")
