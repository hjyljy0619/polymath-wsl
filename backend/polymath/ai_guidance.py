# -*- coding: utf-8 -*-
"""
AI Guidance v1.0 (Safe Architecture)
====================================
LLM이 "가이던스/힌트"만 제공, 실제 값은 Evolution Engine이 결정

목적:
- 탐색 효율 향상 (focus_params, mutation_bias)
- 재현성 유지 (값은 엔진이 규칙 기반으로 결정)
- 운영 리스크 최소화 (LLM이 직접 값을 지정하지 않음)

사용:
    guidance = AIGuidance()
    hints = guidance.get_mutation_hints(context)
    # hints = {'focus_params': ['turnover_penalty'], 'mutation_bias': {...}}
    
    # Evolution Engine이 hints를 참고해 후보 생성
    candidates = engine.generate_candidates_with_guidance(hints)
"""

import json
import os
import hashlib
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any


class AIGuidance:
    """
    AI 기반 변이 가이던스 제공
    
    LLM에게 컨텍스트를 전달하고,
    어떤 파라미터를 어느 방향으로 바꾸면 좋을지 "힌트"만 받습니다.
    실제 값 결정은 Evolution Engine이 합니다.
    """
    
    # 가이던스 요청 프롬프트 (값이 아닌 방향/우선순위만)
    GUIDANCE_PROMPT = """You are an AI advisor for a quantitative trading system's evolution engine.

Based on the context below, suggest which parameters to focus on and in what direction.
DO NOT suggest specific values. Only suggest directions and priorities.

## Current Context
- Market Regime: {regime}
- Recent Performance: Return={return_pct:.1%}, MDD={mdd:.1%}, Sharpe={sharpe:.2f}
- Recent Gate Failures: {failed_gates}
- Drift Detected: {drift_detected}

## Available Parameters
{param_list}

## Your Task
Provide GUIDANCE (not specific values) in JSON format:

{{
  "focus_params": ["param1", "param2"],  // Which params to prioritize mutating
  "mutation_bias": {{
    "param1": {{"direction": "increase", "urgency": "high"}},
    "param2": {{"direction": "decrease", "urgency": "medium"}}
  }},
  "avoid_params": ["param3"],  // Params to NOT change this cycle
  "regime_note": "Brief explanation of market condition",
  "confidence": 0.7  // 0-1, how confident you are in this guidance
}}

IMPORTANT:
- "direction" must be "increase" or "decrease" or "neutral"
- "urgency" must be "high", "medium", or "low"
- Only suggest params from the available list
"""
    
    # 안전 파라미터 (LLM이 건드리면 안 되는 것들)
    PROTECTED_PARAMS = [
        'max_leverage', 'max_concentration', 'hard_stop_loss',
        'circuit_breaker_threshold', 'max_position_pct'
    ]
    
    def __init__(self, config_path: str = 'deployment_config.json'):
        self.config_path = Path(config_path)
        self.config = self._load_config()
        self.llm_config = self.config.get('ai_deep_dive', {})
        self.guidance_history = []
        self.last_guidance_time = None
    
    def _load_config(self) -> dict:
        """설정 로드"""
        if self.config_path.exists():
            try:
                with open(self.config_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                print(f"[AIGuidance] Config load error: {e}")
        return {}
    
    def get_mutation_hints(self, context: dict) -> dict:
        """
        LLM에게 변이 가이던스 요청
        
        Args:
            context: {
                'regime': 'RISK_OFF',
                'backtest_result': {...},
                'failed_gates': [...],
                'drift_detected': True/False,
                'param_registry': {...}
            }
            
        Returns:
            {
                'focus_params': [...],
                'mutation_bias': {...},
                'avoid_params': [...],
                'confidence': 0.7,
                'source': 'llm' or 'fallback'
            }
        """
        # Rate limit 체크
        if not self._should_call_llm():
            print("[AIGuidance] Using fallback (rate limit)")
            return self._get_fallback_guidance(context)
        
        try:
            # 프롬프트 생성
            prompt = self._build_prompt(context)
            
            # LLM 호출
            response = self._call_llm(prompt)
            
            # 응답 파싱
            guidance = self._parse_response(response)
            
            # 안전 검증
            guidance = self._validate_guidance(guidance, context)
            
            # 재현성 로깅
            self._log_guidance(context, guidance)
            
            guidance['source'] = 'llm'
            return guidance
            
        except Exception as e:
            print(f"[AIGuidance] LLM error: {e}, using fallback")
            return self._get_fallback_guidance(context)
    
    def _should_call_llm(self) -> bool:
        """호출 빈도 제한 (Gate 실패 시에만 또는 주 1회)"""
        if self.last_guidance_time is None:
            return True
        
        from datetime import timedelta
        elapsed = datetime.now() - self.last_guidance_time
        return elapsed > timedelta(days=7)  # 주 1회
    
    def _build_prompt(self, context: dict) -> str:
        """프롬프트 생성"""
        backtest = context.get('backtest_result', {})
        param_registry = context.get('param_registry', {})
        
        # 파라미터 목록 포맷
        param_list = []
        for name, spec in param_registry.items():
            if name not in self.PROTECTED_PARAMS:
                param_list.append(f"  - {name}: current={spec.get('current')}, range=[{spec.get('min')}~{spec.get('max')}]")
        
        return self.GUIDANCE_PROMPT.format(
            regime=context.get('regime', 'UNKNOWN'),
            return_pct=backtest.get('total_return', 0),
            mdd=backtest.get('mdd', 0),
            sharpe=backtest.get('sharpe', 0),
            failed_gates=', '.join(context.get('failed_gates', [])) or 'None',
            drift_detected=context.get('drift_detected', False),
            param_list='\n'.join(param_list) if param_list else '(no tunable params)'
        )
    
    def _call_llm(self, prompt: str) -> str:
        """LLM API 호출"""
        provider = self.llm_config.get('llm_provider', 'openai')
        
        if provider == 'openai':
            return self._call_openai(prompt)
        elif provider == 'anthropic':
            return self._call_anthropic(prompt)
        else:
            return self._mock_response()
    
    def _call_openai(self, prompt: str) -> str:
        """OpenAI API 호출"""
        try:
            from openai import OpenAI
            
            api_key = os.environ.get('OPENAI_API_KEY')
            if not api_key:
                return self._mock_response()
            
            client = OpenAI(api_key=api_key)
            
            response = client.chat.completions.create(
                model=self.llm_config.get('model', 'gpt-4-turbo'),
                messages=[
                    {"role": "system", "content": "You are a quantitative trading advisor. Respond only in JSON."},
                    {"role": "user", "content": prompt}
                ],
                max_tokens=800,
                temperature=0.2  # 낮은 온도 = 일관된 가이던스
            )
            
            self.last_guidance_time = datetime.now()
            return response.choices[0].message.content
            
        except Exception as e:
            print(f"[AIGuidance] OpenAI error: {e}")
            return self._mock_response()
    
    def _call_anthropic(self, prompt: str) -> str:
        """Anthropic API 호출"""
        try:
            import anthropic
            
            api_key = os.environ.get('ANTHROPIC_API_KEY')
            if not api_key:
                return self._mock_response()
            
            client = anthropic.Anthropic(api_key=api_key)
            
            response = client.messages.create(
                model='claude-3-sonnet-20240229',
                max_tokens=800,
                messages=[{"role": "user", "content": prompt}]
            )
            
            self.last_guidance_time = datetime.now()
            return response.content[0].text
            
        except Exception as e:
            print(f"[AIGuidance] Anthropic error: {e}")
            return self._mock_response()
    
    def _mock_response(self) -> str:
        """레짐 기반 규칙 폴백"""
        return json.dumps({
            "focus_params": ["time_stop_days", "min_score_risk_on"],
            "mutation_bias": {
                "time_stop_days": {"direction": "decrease", "urgency": "medium"},
                "min_score_risk_on": {"direction": "increase", "urgency": "medium"}
            },
            "avoid_params": [],
            "regime_note": "[MOCK] Default conservative guidance",
            "confidence": 0.5
        })
    
    def _parse_response(self, response: str) -> dict:
        """LLM 응답 파싱"""
        try:
            if '```json' in response:
                response = response.split('```json')[1].split('```')[0]
            elif '```' in response:
                response = response.split('```')[1].split('```')[0]
            
            return json.loads(response.strip())
        except json.JSONDecodeError as e:
            print(f"[AIGuidance] JSON parse error: {e}")
            return {}
    
    def _validate_guidance(self, guidance: dict, context: dict) -> dict:
        """가이던스 안전 검증"""
        param_registry = context.get('param_registry', {})
        valid_params = set(param_registry.keys()) - set(self.PROTECTED_PARAMS)
        
        # focus_params 검증
        focus_params = guidance.get('focus_params', [])
        guidance['focus_params'] = [p for p in focus_params if p in valid_params]
        
        # mutation_bias 검증
        mutation_bias = guidance.get('mutation_bias', {})
        guidance['mutation_bias'] = {
            k: v for k, v in mutation_bias.items() if k in valid_params
        }
        
        # avoid_params에 보호 파라미터 추가
        avoid = set(guidance.get('avoid_params', []))
        avoid.update(self.PROTECTED_PARAMS)
        guidance['avoid_params'] = list(avoid)
        
        # confidence 검증
        confidence = guidance.get('confidence', 0.5)
        guidance['confidence'] = max(0.0, min(1.0, float(confidence)))
        
        return guidance
    
    def _get_fallback_guidance(self, context: dict) -> dict:
        """
        규칙 기반 폴백 가이던스 (LLM 없이)
        """
        regime = context.get('regime', 'NORMAL')
        failed_gates = context.get('failed_gates', [])
        
        guidance = {
            'focus_params': [],
            'mutation_bias': {},
            'avoid_params': list(self.PROTECTED_PARAMS),
            'regime_note': f'Fallback guidance for {regime}',
            'confidence': 0.4,
            'source': 'fallback'
        }
        
        # 레짐별 기본 가이던스
        if regime == 'RISK_OFF':
            guidance['mutation_bias'] = {
                'min_score_risk_on': {'direction': 'increase', 'urgency': 'high'},
                'time_stop_days': {'direction': 'decrease', 'urgency': 'medium'}
            }
            guidance['focus_params'] = ['min_score_risk_on']
        elif regime == 'RISK_ON':
            guidance['mutation_bias'] = {
                'min_score_risk_on': {'direction': 'decrease', 'urgency': 'medium'}
            }
            guidance['focus_params'] = ['min_score_risk_on']
        
        # Gate 실패 기반 조정
        if 'Gate3_StressTest' in failed_gates:
            guidance['focus_params'].append('time_stop_days')
            guidance['mutation_bias']['time_stop_days'] = {
                'direction': 'decrease', 'urgency': 'high'
            }
        
        return guidance
    
    def _log_guidance(self, context: dict, guidance: dict):
        """가이던스 이력 로깅 (재현성)"""
        # 컨텍스트 해시 (같은 컨텍스트에서 일관된 가이던스인지 확인용)
        context_hash = hashlib.md5(
            json.dumps(context, sort_keys=True, default=str).encode()
        ).hexdigest()[:12]
        
        guidance_hash = hashlib.md5(
            json.dumps(guidance, sort_keys=True).encode()
        ).hexdigest()[:12]
        
        entry = {
            'timestamp': datetime.now().isoformat(),
            'context_hash': context_hash,
            'guidance_hash': guidance_hash,
            'regime': context.get('regime'),
            'confidence': guidance.get('confidence'),
            'focus_params': guidance.get('focus_params', [])
        }
        
        self.guidance_history.append(entry)
        
        # 파일 저장
        try:
            history_path = Path('ai_guidance_history.json')
            with open(history_path, 'w', encoding='utf-8') as f:
                json.dump(self.guidance_history[-100:], f, indent=2, ensure_ascii=False)
        except Exception:
            pass
        
        print(f"[AIGuidance] Logged: ctx={context_hash}, guid={guidance_hash}")


# === Test ===
if __name__ == "__main__":
    print("=" * 60)
    print("AI Guidance v1.0 (Safe Architecture) - Test")
    print("=" * 60)
    
    guidance_provider = AIGuidance()
    
    # Mock 컨텍스트
    context = {
        'regime': 'RISK_OFF',
        'backtest_result': {'total_return': 0.03, 'mdd': 0.20, 'sharpe': 0.5},
        'failed_gates': ['Gate3_StressTest'],
        'drift_detected': True,
        'param_registry': {
            'time_stop_days': {'min': 5, 'max': 60, 'step': 5, 'current': 20},
            'min_score_risk_on': {'min': 50, 'max': 90, 'step': 5, 'current': 65},
            'max_leverage': {'min': 1, 'max': 3, 'step': 0.5, 'current': 1.5}  # protected
        }
    }
    
    print("\n[1] Getting mutation hints...")
    hints = guidance_provider.get_mutation_hints(context)
    
    print("\n[2] Guidance received:")
    print(f"   Source: {hints.get('source')}")
    print(f"   Confidence: {hints.get('confidence')}")
    print(f"   Focus params: {hints.get('focus_params')}")
    print(f"   Mutation bias: {hints.get('mutation_bias')}")
    print(f"   Avoid params: {hints.get('avoid_params')}")
    
    print("\n[OK] AI Guidance Ready")
