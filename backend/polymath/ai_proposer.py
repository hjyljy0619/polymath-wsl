# -*- coding: utf-8 -*-
"""
AI Proposer v1.0
================
AI가 진화 엔진의 "후보 생성자"로 직접 기여

목적:
- LLM에게 컨텍스트(백테스트 결과, Gate 실패, 레짐) 전달
- 파라미터/정책 변경안을 JSON으로 수신
- EvolutionEngine의 후보로 변환

사용:
    proposer = AIProposer()
    proposals = proposer.propose_changes(context)
    candidates = [proposer.to_candidate(p) for p in proposals]
"""

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any


class AIProposer:
    """
    AI 기반 파라미터/정책 변경 제안기
    
    LLM에게 시스템 상태를 전달하고,
    다음 세대 후보(파라미터 변경안)를 받아옵니다.
    """
    
    # 제안 요청 프롬프트 템플릿
    PROPOSAL_PROMPT = """You are an AI advisor for a quantitative trading system's evolution engine.

Based on the context below, propose 1-2 parameter changes that could improve system performance.

## Current Context
- Market Regime: {regime}
- Recent Backtest Result: Return={return_pct:.1%}, MDD={mdd:.1%}, Sharpe={sharpe:.2f}
- Failed Gates: {failed_gates}
- Current Parameters: {current_params}

## Parameter Registry (valid ranges)
{param_registry}

## Your Task
Propose specific parameter changes in JSON format. Each proposal should:
1. Stay within the allowed min/max range
2. Address the identified issues (failed gates, poor metrics)
3. Include a brief rationale

## Response Format (JSON only, no markdown)
{{
  "proposals": [
    {{
      "param_name": "time_stop_days",
      "current_value": 20,
      "proposed_value": 15,
      "rationale": "Reduce holding period to avoid whipsaws in current volatile market"
    }}
  ]
}}
"""
    
    def __init__(self, config_path: str = 'deployment_config.json'):
        self.config_path = Path(config_path)
        self.config = self._load_config()
        self.llm_config = self.config.get('ai_deep_dive', {})
        self.last_proposal_time = None
        self.proposal_history = []
    
    def _load_config(self) -> dict:
        """설정 로드"""
        if self.config_path.exists():
            try:
                with open(self.config_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                print(f"[AIProposer] Config load error: {e}")
        return {}
    
    def propose_changes(self, context: dict) -> List[dict]:
        """
        LLM에게 파라미터 변경 제안 요청
        
        Args:
            context: {
                'regime': 'RISK_OFF',
                'backtest_result': {'total_return': 0.05, 'mdd': 0.12, 'sharpe': 0.8},
                'failed_gates': ['Gate3_StressTest'],
                'current_params': {'time_stop_days': 20, ...},
                'param_registry': {...}
            }
            
        Returns:
            List of proposals: [{'param_name': ..., 'proposed_value': ..., 'rationale': ...}]
        """
        # 비용 관리: 일일 호출 제한
        if not self._should_call_llm():
            print("[AIProposer] Skipping LLM call (rate limit)")
            return []
        
        try:
            # 프롬프트 생성
            prompt = self._build_prompt(context)
            
            # LLM 호출
            response = self._call_llm(prompt)
            
            # 응답 파싱
            proposals = self._parse_response(response)
            
            # 이력 저장
            self._log_proposal(context, proposals)
            
            print(f"[AIProposer] Generated {len(proposals)} proposals")
            return proposals
            
        except Exception as e:
            print(f"[AIProposer] Error: {e}")
            return []
    
    def _should_call_llm(self) -> bool:
        """호출 빈도 제한 체크"""
        if self.last_proposal_time is None:
            return True
        
        # 최소 1시간 간격
        from datetime import timedelta
        elapsed = datetime.now() - self.last_proposal_time
        return elapsed > timedelta(hours=1)
    
    def _build_prompt(self, context: dict) -> str:
        """프롬프트 생성"""
        backtest = context.get('backtest_result', {})
        
        return self.PROPOSAL_PROMPT.format(
            regime=context.get('regime', 'UNKNOWN'),
            return_pct=backtest.get('total_return', 0),
            mdd=backtest.get('mdd', 0),
            sharpe=backtest.get('sharpe', 0),
            failed_gates=', '.join(context.get('failed_gates', [])) or 'None',
            current_params=json.dumps(context.get('current_params', {}), indent=2),
            param_registry=json.dumps(context.get('param_registry', {}), indent=2)
        )
    
    def _call_llm(self, prompt: str) -> str:
        """LLM API 호출"""
        provider = self.llm_config.get('llm_provider', 'openai')
        
        if provider == 'openai':
            return self._call_openai(prompt)
        elif provider == 'anthropic':
            return self._call_anthropic(prompt)
        else:
            # Mock 응답 (테스트용)
            return self._mock_response()
    
    def _call_openai(self, prompt: str) -> str:
        """OpenAI API 호출"""
        try:
            from openai import OpenAI
            
            api_key = os.environ.get('OPENAI_API_KEY')
            if not api_key:
                print("[AIProposer] OPENAI_API_KEY not set, using mock")
                return self._mock_response()
            
            client = OpenAI(api_key=api_key)
            
            response = client.chat.completions.create(
                model=self.llm_config.get('model', 'gpt-4-turbo'),
                messages=[
                    {"role": "system", "content": "You are a quantitative trading advisor. Respond only in JSON."},
                    {"role": "user", "content": prompt}
                ],
                max_tokens=self.llm_config.get('max_tokens', 1000),
                temperature=self.llm_config.get('temperature', 0.3)
            )
            
            self.last_proposal_time = datetime.now()
            return response.choices[0].message.content
            
        except Exception as e:
            print(f"[AIProposer] OpenAI error: {e}")
            return self._mock_response()
    
    def _call_anthropic(self, prompt: str) -> str:
        """Anthropic API 호출"""
        try:
            import anthropic
            
            api_key = os.environ.get('ANTHROPIC_API_KEY')
            if not api_key:
                print("[AIProposer] ANTHROPIC_API_KEY not set, using mock")
                return self._mock_response()
            
            client = anthropic.Anthropic(api_key=api_key)
            
            response = client.messages.create(
                model=self.llm_config.get('model', 'claude-3-sonnet-20240229'),
                max_tokens=self.llm_config.get('max_tokens', 1000),
                messages=[{"role": "user", "content": prompt}]
            )
            
            self.last_proposal_time = datetime.now()
            return response.content[0].text
            
        except Exception as e:
            print(f"[AIProposer] Anthropic error: {e}")
            return self._mock_response()
    
    def _mock_response(self) -> str:
        """테스트용 Mock 응답"""
        return json.dumps({
            "proposals": [
                {
                    "param_name": "time_stop_days",
                    "current_value": 20,
                    "proposed_value": 15,
                    "rationale": "[MOCK] Reduce holding period for volatile markets"
                },
                {
                    "param_name": "min_score_risk_on",
                    "current_value": 65,
                    "proposed_value": 70,
                    "rationale": "[MOCK] Increase quality threshold during uncertainty"
                }
            ]
        })
    
    def _parse_response(self, response: str) -> List[dict]:
        """LLM 응답 파싱"""
        try:
            # JSON 블록 추출 (마크다운 코드블록 처리)
            if '```json' in response:
                response = response.split('```json')[1].split('```')[0]
            elif '```' in response:
                response = response.split('```')[1].split('```')[0]
            
            data = json.loads(response.strip())
            return data.get('proposals', [])
            
        except json.JSONDecodeError as e:
            print(f"[AIProposer] JSON parse error: {e}")
            return []
    
    def _log_proposal(self, context: dict, proposals: List[dict]):
        """제안 이력 저장"""
        entry = {
            'timestamp': datetime.now().isoformat(),
            'regime': context.get('regime'),
            'proposals_count': len(proposals),
            'proposals': proposals
        }
        self.proposal_history.append(entry)
        
        # 최근 100개만 유지
        if len(self.proposal_history) > 100:
            self.proposal_history = self.proposal_history[-100:]
        
        # 파일 저장
        try:
            history_path = Path('ai_proposal_history.json')
            with open(history_path, 'w', encoding='utf-8') as f:
                json.dump(self.proposal_history, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"[AIProposer] History save error: {e}")
    
    def to_candidate(self, proposal: dict, candidate_id: int = 0) -> dict:
        """
        제안을 EvolutionEngine 후보 형식으로 변환
        
        Args:
            proposal: {'param_name': ..., 'proposed_value': ..., 'rationale': ...}
            candidate_id: 후보 ID
            
        Returns:
            EvolutionEngine 호환 후보 dict
        """
        return {
            'id': candidate_id,
            'params': {proposal['param_name']: proposal['proposed_value']},
            'mutated': [proposal['param_name']],
            'source': 'ai_proposer',
            'rationale': proposal.get('rationale', '')
        }
    
    def get_proposal_stats(self) -> dict:
        """제안 통계"""
        if not self.proposal_history:
            return {'total_proposals': 0, 'last_proposal': None}
        
        return {
            'total_proposals': sum(e['proposals_count'] for e in self.proposal_history),
            'total_sessions': len(self.proposal_history),
            'last_proposal': self.proposal_history[-1]['timestamp']
        }


# === Test ===
if __name__ == "__main__":
    print("=" * 60)
    print("AI Proposer v1.0 - Test")
    print("=" * 60)
    
    proposer = AIProposer()
    
    # Mock 컨텍스트
    context = {
        'regime': 'RISK_OFF',
        'backtest_result': {
            'total_return': 0.05,
            'mdd': 0.18,
            'sharpe': 0.6
        },
        'failed_gates': ['Gate3_StressTest'],
        'current_params': {
            'time_stop_days': 20,
            'min_score_risk_on': 65
        },
        'param_registry': {
            'time_stop_days': {'min': 5, 'max': 60, 'step': 5, 'current': 20},
            'min_score_risk_on': {'min': 50, 'max': 90, 'step': 5, 'current': 65}
        }
    }
    
    print("\n[1] Requesting proposals...")
    proposals = proposer.propose_changes(context)
    
    print("\n[2] Proposals received:")
    for p in proposals:
        print(f"   - {p['param_name']}: {p.get('current_value')} → {p['proposed_value']}")
        print(f"     Rationale: {p['rationale']}")
    
    print("\n[3] Converting to candidates...")
    for i, p in enumerate(proposals):
        candidate = proposer.to_candidate(p, candidate_id=100+i)
        print(f"   Candidate #{candidate['id']}: {candidate}")
    
    print("\n[OK] AI Proposer Ready")
