# -*- coding: utf-8 -*-
"""
LLM Candidate Proposer v1.0
===========================
LLM이 파라미터 변경안을 제안하고, 하드 제한으로 정규화

아키텍처:
1. 현재 Champion 설정 + 실패/성능 요약을 LLM에 전달
2. LLM이 K개의 변경안 제안 (JSON 스키마 강제)
3. 하드 제한으로 정규화: step snapping, 클램핑, change budget
4. Gate 0~4 + Canary로 검증 (기존 파이프라인 유지)

안전장치:
- tunable_params에 없는 파라미터는 즉시 폐기
- change_budget 초과 시 우선순위 높은 변경만 유지
- step snapping으로 정확한 값만 허용
- 파싱 실패 시 기존 랜덤 변이로 폴백
"""

import json
import os
import hashlib
from datetime import datetime
from pathlib import Path
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Tuple, Optional, Any


class LLMCandidateProposer:
    """
    LLM 기반 후보 제안기
    
    SSOT(tunable_params)를 기준으로 하드 제한을 강제합니다.
    """
    
    # === 프롬프트 템플릿 ===
    SYSTEM_PROMPT = """You are a 'Candidate Proposer' for a quantitative trading evolution engine.
You are NOT a decision maker. Your proposals will be validated and may be rejected.

RULES:
1. Output ONLY valid JSON matching the specified schema
2. Changes MUST use parameter names from tunable_params
3. Values MUST be within [min, max] and align with step
4. Change at most {max_params} parameters per proposal
5. If you cannot suggest improvements, set abstain=true

OPTIMIZATION GOALS (priority order):
1. Reduce stress worst-month loss (Gate 3)
2. Improve OOS Sharpe ratio (Gate 2)
3. Reduce turnover/costs
4. Maintain or improve overall fitness

FAILURE-TO-CHANGE MAPPINGS:
{failure_mappings}

OUTPUT SCHEMA:
{{
  "proposals": [
    {{
      "id": "p1",
      "changes": {{"param_name": new_value}},
      "rationale": "Brief explanation (required, min 20 chars)",
      "expected_effects": ["effect1", "effect2"],
      "risks": ["risk1"]
    }}
  ],
  "notes": {{
    "top_failure_drivers": ["driver1"],
    "abstain": false
  }}
}}
"""
    
    USER_PROMPT_TEMPLATE = """{request_json}"""
    
    def __init__(self, config_path: str = 'deployment_config.json'):
        self.config_path = Path(config_path)
        self.config = self._load_config()
        self.proposer_config = self.config.get('llm_candidate_proposer', {})
        self.tunable_params = self.config.get('tunable_params', {})
        self.evolution_settings = self.config.get('evolution_settings', {})
        
        # V5: Load Guardrails enforcer
        try:
            from guardrails_enforcer import GUARDRAILS
            self.guardrails = GUARDRAILS
            # Filter out immutable params from tunable
            immutable = GUARDRAILS.get_immutable_params()
            for param in immutable:
                if param in self.tunable_params:
                    del self.tunable_params[param]
                    print(f"[LLMProposer] Removed immutable param: {param}")
        except Exception as e:
            self.guardrails = None
            print(f"[LLMProposer] Guardrails not loaded: {e}")
        
        # V5: Load Drift detector
        try:
            from drift_detector import DriftDetector
            self.drift = DriftDetector()
        except Exception as e:
            self.drift = None
        
        # V5: Load objective from config (SSOT)
        constitution = self.config.get('evolution_constitution', {})
        self.objective_function = constitution.get('objective_function', 
            'KPI_Score = Sharpe*0.4 + (1-MDD)*0.4 + (1-CVaR)*0.2')
        
        # 감사 로그
        self.audit_log = []
    
    def _load_config(self) -> dict:
        """설정 로드"""
        if self.config_path.exists():
            try:
                with open(self.config_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                print(f"[LLMProposer] Config error: {e}")
        return {}
    
    def is_enabled(self) -> bool:
        """Proposer 활성화 여부 (Drift freeze 체크 포함)"""
        if not self.proposer_config.get('enabled', False):
            return False
        
        # V5: Drift freeze check
        if self.drift is not None:
            allowed, reason = self.drift.is_evolution_allowed()
            if not allowed:
                print(f"[LLMProposer] Blocked by Drift: {reason}")
                return False
        
        return True
    
    def generate_proposals(self, context: dict) -> Tuple[List[dict], dict]:
        """
        LLM에게 제안 요청 후 정규화
        
        Args:
            context: {
                'regime': 'CAUTION',
                'vix': 21.3,
                'recent_failures': [...],
                'metrics_summary': {...},
                'change_budget': 2
            }
            
        Returns:
            (normalized_proposals, audit_info)
        """
        if not self.is_enabled():
            return [], {'status': 'disabled'}
        
        run_id = f"evo_{datetime.now().strftime('%Y-%m-%d_%H%M%S')}"
        
        try:
            # 1. Request 구성
            request = self._build_request(context, run_id)
            
            # 2. LLM 호출
            raw_response = self._call_llm(request)
            
            # 3. 응답 파싱
            parsed = self._parse_response(raw_response)
            
            # 4. 정규화 (하드 제한 적용)
            normalized, rejected = self._normalize_proposals(parsed, context)
            
            # 5. 감사 로그
            audit_info = self._create_audit(
                run_id, request, raw_response, parsed, normalized, rejected
            )
            
            return normalized, audit_info
            
        except Exception as e:
            print(f"[LLMProposer] Error: {e}")
            return [], {'status': 'error', 'error': str(e)}
    
    def _build_request(self, context: dict, run_id: str) -> dict:
        """Proposal Request 구성"""
        regime = context.get('regime', 'NORMAL')
        
        # 레짐별 오버라이드
        overrides = self.proposer_config.get('risk_tier_overrides', {}).get(regime, {})
        max_params = overrides.get('max_step_multiplier', 
                                   self.proposer_config.get('max_step_multiplier', 2))
        
        # Change budget
        if self.proposer_config.get('max_params_to_change') == 'use_change_budget_monthly':
            change_budget = context.get('change_budget', 
                                        self.evolution_settings.get('change_budget_monthly', 2))
        else:
            change_budget = self.proposer_config.get('max_params_to_change', 2)
        
        return {
            'run_id': run_id,
            'market_state': {
                'regime': regime,
                'vix': context.get('vix', 20)
            },
            'change_budget': change_budget,
            'tunable_params': self.tunable_params,
            'recent_failures': context.get('recent_failures', []),
            'metrics_summary': context.get('metrics_summary', {}),
            'constraints': {
                'must_change_at_most_n_params': change_budget,
                'max_step_multiplier': max_params,
                'disallow_new_params': True
            }
        }
    
    def _call_llm(self, request: dict) -> str:
        """LLM API 호출"""
        provider = self.proposer_config.get('provider', 'openai')
        
        # 실패-변경 매핑 포맷
        failure_mappings = self._format_failure_mappings()
        
        # 프롬프트 구성
        system_prompt = self.SYSTEM_PROMPT.format(
            max_params=request['constraints']['must_change_at_most_n_params'],
            failure_mappings=failure_mappings
        )
        user_prompt = json.dumps(request, indent=2, ensure_ascii=False)
        
        if provider == 'openai':
            return self._call_openai(system_prompt, user_prompt)
        elif provider == 'anthropic':
            return self._call_anthropic(system_prompt, user_prompt)
        else:
            return self._mock_response(request)
    
    def _format_failure_mappings(self) -> str:
        """실패-변경 매핑을 프롬프트 형식으로"""
        mappings = self.proposer_config.get('failure_to_change_mappings', {})
        lines = []
        
        for failure_type, mapping in mappings.items():
            params = mapping.get('priority_params', [])
            directions = mapping.get('directions', {})
            
            direction_str = ', '.join([f"{p} {directions.get(p, 'adjust')}" for p in params])
            lines.append(f"- {failure_type}: prioritize {direction_str}")
        
        return '\n'.join(lines) if lines else "(no mappings defined)"
    
    def _call_openai(self, system_prompt: str, user_prompt: str) -> str:
        """OpenAI API 호출"""
        try:
            from openai import OpenAI
            
            api_key = os.environ.get('OPENAI_API_KEY')
            if not api_key:
                print("[LLMProposer] OPENAI_API_KEY not set, using mock")
                return self._mock_response(json.loads(user_prompt))
            
            client = OpenAI(api_key=api_key, timeout=self.proposer_config.get('timeout_seconds', 30))
            
            response = client.chat.completions.create(
                model=self.proposer_config.get('model', 'gpt-4-turbo'),
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                max_tokens=self.proposer_config.get('max_tokens', 1200),
                temperature=self.proposer_config.get('temperature', 0.2)
            )
            
            return response.choices[0].message.content
            
        except Exception as e:
            print(f"[LLMProposer] OpenAI error: {e}")
            return self._mock_response(json.loads(user_prompt))
    
    def _call_anthropic(self, system_prompt: str, user_prompt: str) -> str:
        """Anthropic API 호출"""
        try:
            import anthropic
            
            api_key = os.environ.get('ANTHROPIC_API_KEY')
            if not api_key:
                print("[LLMProposer] ANTHROPIC_API_KEY not set, using mock")
                return self._mock_response(json.loads(user_prompt))
            
            client = anthropic.Anthropic(api_key=api_key)
            
            response = client.messages.create(
                model=self.proposer_config.get('model', 'claude-3-sonnet-20240229'),
                max_tokens=self.proposer_config.get('max_tokens', 1200),
                system=system_prompt,
                messages=[{"role": "user", "content": user_prompt}]
            )
            
            return response.content[0].text
            
        except Exception as e:
            print(f"[LLMProposer] Anthropic error: {e}")
            return self._mock_response(json.loads(user_prompt))
    
    def _mock_response(self, request: dict) -> str:
        """규칙 기반 Mock 응답 (테스트/폴백용)"""
        failures = request.get('recent_failures', [])
        mappings = self.proposer_config.get('failure_to_change_mappings', {})
        
        proposals = []
        
        # 실패 사유 기반 제안 생성
        for failure in failures[:2]:  # 최대 2개 실패 처리
            gate = failure.get('gate', 0)
            reason_lower = failure.get('reason', '').lower()
            
            # 매핑 검색
            mapping_key = None
            if gate == 3 and 'worst' in reason_lower:
                mapping_key = 'gate3_worst_month'
            elif gate == 3 and 'mdd' in reason_lower:
                mapping_key = 'gate3_crisis_mdd'
            elif gate == 2 and 'sharpe' in reason_lower:
                mapping_key = 'gate2_oos_sharpe'
            elif 'turnover' in reason_lower:
                mapping_key = 'turnover_warning'
            
            if mapping_key and mapping_key in mappings:
                mapping = mappings[mapping_key]
                changes = {}
                
                for param in mapping.get('priority_params', [])[:1]:  # 파라미터 1개만
                    if param in self.tunable_params:
                        spec = self.tunable_params[param]
                        direction = mapping.get('directions', {}).get(param, 'neutral')
                        
                        current = spec['current']
                        step = spec['step']
                        
                        if direction == 'increase':
                            new_val = current + step
                        elif direction == 'decrease':
                            new_val = current - step
                        else:
                            new_val = current
                        
                        # 클램핑
                        new_val = max(spec['min'], min(spec['max'], new_val))
                        changes[param] = new_val
                
                if changes:
                    proposals.append({
                        'id': f"mock_{len(proposals)+1}",
                        'changes': changes,
                        'rationale': f"[MOCK] Addressing {mapping_key}: {failure.get('reason', '')}",
                        'expected_effects': ['address gate failure'],
                        'risks': ['may affect other metrics']
                    })
        
        # 제안이 없으면 기본 제안
        if not proposals:
            proposals.append({
                'id': 'mock_default',
                'changes': {'time_stop_days': self.tunable_params.get('time_stop_days', {}).get('current', 20)},
                'rationale': '[MOCK] No specific failures, maintaining current configuration',
                'expected_effects': ['stability'],
                'risks': ['no improvement']
            })
        
        return json.dumps({
            'proposals': proposals,
            'notes': {
                'top_failure_drivers': [f.get('gate', 0) for f in failures[:2]],
                'abstain': False
            }
        })
    
    def _parse_response(self, response: str) -> dict:
        """
        LLM 응답 파싱 (보안 강화)
        
        Security checks:
        1. Prompt injection detection
        2. Schema validation
        3. Suspicious pattern filtering
        """
        # === SECURITY: Prompt Injection Defense ===
        suspicious_patterns = [
            'ignore previous', 'ignore above', 'ignore all',
            'new instructions', 'system prompt', 'jailbreak',
            'pretend you', 'act as if', 'forget everything',
            'override', 'bypass', 'disable safety',
            '```python', '```bash', '```shell', 'exec(', 'eval(',
            'import os', 'subprocess', '__import__'
        ]
        
        response_lower = response.lower()
        for pattern in suspicious_patterns:
            if pattern.lower() in response_lower:
                print(f"[LLMProposer] SECURITY: Suspicious pattern detected: {pattern}")
                return {'proposals': [], 'notes': {'abstain': True, 'security_block': pattern}}
        
        try:
            # JSON 블록 추출
            if '```json' in response:
                response = response.split('```json')[1].split('```')[0]
            elif '```' in response:
                response = response.split('```')[1].split('```')[0]
            
            parsed = json.loads(response.strip())
            
            # === SECURITY: Schema Validation ===
            if not isinstance(parsed, dict):
                raise ValueError("Response must be a JSON object")
            
            if 'proposals' in parsed:
                if not isinstance(parsed['proposals'], list):
                    raise ValueError("proposals must be a list")
                
                for p in parsed['proposals']:
                    if not isinstance(p, dict):
                        raise ValueError("each proposal must be a dict")
                    
                    if 'changes' in p:
                        if not isinstance(p['changes'], dict):
                            raise ValueError("changes must be a dict")
                        
                        # Validate parameter names (no code injection)
                        for key in p['changes'].keys():
                            if not isinstance(key, str) or len(key) > 50:
                                raise ValueError(f"Invalid parameter name: {key}")
                            if any(c in key for c in ['(', ')', '{', '}', '[', ']', ';', '<', '>']):
                                raise ValueError(f"Suspicious characters in param: {key}")
            
            return parsed
            
        except json.JSONDecodeError as e:
            print(f"[LLMProposer] JSON parse error: {e}")
            return {'proposals': [], 'notes': {'abstain': True, 'parse_error': str(e)}}
        except ValueError as e:
            print(f"[LLMProposer] Schema validation error: {e}")
            return {'proposals': [], 'notes': {'abstain': True, 'validation_error': str(e)}}
    
    def _normalize_proposals(self, parsed: dict, context: dict) -> Tuple[List[dict], List[dict]]:
        """
        하드 제한 적용 (핵심 안전 로직)
        
        1. tunable_params에 없는 파라미터 제거
        2. step snapping
        3. 범위 클램핑
        4. change budget 초과 시 우선순위로 자름
        """
        normalized = []
        rejected = []
        
        change_budget = context.get('change_budget', 2)
        
        for proposal in parsed.get('proposals', []):
            changes = proposal.get('changes', {})
            if not changes:
                continue
            
            normalized_changes = {}
            rejected_fields = []
            
            for param, value in changes.items():
                # 1. 파라미터 존재 확인
                if param not in self.tunable_params:
                    rejected_fields.append({
                        'param': param, 'reason': 'not_in_tunable_params'
                    })
                    continue
                
                spec = self.tunable_params[param]
                
                # 2. Step snapping
                snapped = self._snap_to_step(value, spec)
                
                # 3. 클램핑
                clamped = max(spec['min'], min(spec['max'], snapped))
                
                normalized_changes[param] = clamped
            
            # 4. Change budget 적용
            if len(normalized_changes) > change_budget:
                # 우선순위: 실패 매핑에 있는 파라미터 우선
                priority_params = self._get_priority_params(context.get('recent_failures', []))
                
                sorted_params = sorted(
                    normalized_changes.keys(),
                    key=lambda p: (p not in priority_params, p)
                )
                
                for excess_param in sorted_params[change_budget:]:
                    rejected_fields.append({
                        'param': excess_param, 
                        'reason': 'change_budget_exceeded',
                        'value': normalized_changes.pop(excess_param)
                    })
            
            if normalized_changes:
                # Rationale 검증
                rationale = proposal.get('rationale', '')
                if self.proposer_config.get('require_rationale', True) and len(rationale) < 20:
                    rationale = f"[Auto] Change to {list(normalized_changes.keys())}"
                
                normalized.append({
                    'id': proposal.get('id', f'p{len(normalized)+1}'),
                    'changes': normalized_changes,
                    'rationale': rationale,
                    'expected_effects': proposal.get('expected_effects', []),
                    'risks': proposal.get('risks', [])
                })
            
            if rejected_fields:
                rejected.append({
                    'proposal_id': proposal.get('id'),
                    'rejected_fields': rejected_fields
                })
        
        return normalized, rejected
    
    def _snap_to_step(self, value: float, spec: dict) -> float:
        """Step snapping (부동소수 오차 방지)"""
        step = spec['step']
        min_val = spec['min']
        
        # Decimal 사용해서 정밀도 유지
        try:
            d_value = Decimal(str(value))
            d_step = Decimal(str(step))
            d_min = Decimal(str(min_val))
            
            # 가장 가까운 step 배수로 반올림
            steps_from_min = (d_value - d_min) / d_step
            snapped_steps = steps_from_min.to_integral_value(rounding=ROUND_HALF_UP)
            snapped_value = d_min + snapped_steps * d_step
            
            return float(snapped_value)
            
        except Exception:
            # 폴백: 일반 반올림
            steps_from_min = round((value - min_val) / step)
            return min_val + steps_from_min * step
    
    def _get_priority_params(self, failures: list) -> set:
        """실패 사유에서 우선순위 파라미터 추출"""
        priority = set()
        mappings = self.proposer_config.get('failure_to_change_mappings', {})
        
        for failure in failures:
            gate = failure.get('gate', 0)
            reason_lower = failure.get('reason', '').lower()
            
            for key, mapping in mappings.items():
                if (str(gate) in key) or any(word in reason_lower for word in key.split('_')):
                    priority.update(mapping.get('priority_params', []))
        
        return priority
    
    def _create_audit(self, run_id: str, request: dict, raw_response: str,
                      parsed: dict, normalized: list, rejected: list) -> dict:
        """감사 로그 생성"""
        prompt_hash = hashlib.sha256(
            json.dumps(request, sort_keys=True).encode()
        ).hexdigest()[:16]
        
        audit = {
            'run_id': run_id,
            'timestamp': datetime.now().isoformat(),
            'prompt_hash': prompt_hash,
            'request_summary': {
                'regime': request.get('market_state', {}).get('regime'),
                'change_budget': request.get('change_budget'),
                'failures_count': len(request.get('recent_failures', []))
            },
            'response_length': len(raw_response),
            'proposals_count': len(parsed.get('proposals', [])),
            'normalized_count': len(normalized),
            'rejected_count': len(rejected),
            'abstain': parsed.get('notes', {}).get('abstain', False)
        }
        
        # 상세 로깅 (설정에 따라)
        if self.proposer_config.get('log_prompt_and_response', False):
            audit['raw_response_preview'] = raw_response[:500]
            audit['normalized_proposals'] = normalized
            audit['rejected_details'] = rejected
        
        self.audit_log.append(audit)
        
        # 파일 저장
        try:
            log_path = Path('llm_proposer_audit.json')
            with open(log_path, 'w', encoding='utf-8') as f:
                json.dump(self.audit_log[-100:], f, indent=2, ensure_ascii=False)
        except Exception:
            pass
        
        return audit
    
    def proposals_to_candidates(self, proposals: list) -> list:
        """
        제안을 EvolutionEngine 후보 형식으로 변환
        """
        candidates = []
        
        for i, proposal in enumerate(proposals):
            # 현재 값 기반으로 전체 파라미터 복사
            params = {k: v['current'] for k, v in self.tunable_params.items()}
            
            # 제안된 변경 적용
            for param, value in proposal.get('changes', {}).items():
                params[param] = value
            
            candidates.append({
                'id': i + 1,
                'params': params,
                'mutated': list(proposal.get('changes', {}).keys()),
                'source': 'llm_proposer',
                'rationale': proposal.get('rationale', ''),
                'proposal_id': proposal.get('id')
            })
        
        return candidates


# === Test ===
if __name__ == "__main__":
    print("=" * 60)
    print("LLM Candidate Proposer v1.0 - Test")
    print("=" * 60)
    
    proposer = LLMCandidateProposer()
    
    print(f"\n[1] Proposer enabled: {proposer.is_enabled()}")
    print(f"    Tunable params: {len(proposer.tunable_params)}")
    
    # Mock 컨텍스트
    context = {
        'regime': 'CAUTION',
        'vix': 21.3,
        'change_budget': 2,
        'recent_failures': [
            {'gate': 3, 'reason': 'Worst month -18% exceeds -15%'},
            {'gate': 2, 'reason': 'OOS Sharpe 0.22 < min 0.5'}
        ],
        'metrics_summary': {
            'oos_sharpe': 0.22,
            'oos_mdd': 0.19,
            'turnover': 0.62
        }
    }
    
    print("\n[2] Generating proposals...")
    proposals, audit = proposer.generate_proposals(context)
    
    print(f"\n[3] Results:")
    print(f"    Proposals: {len(proposals)}")
    print(f"    Audit status: {audit.get('status', 'completed')}")
    
    for p in proposals:
        print(f"    - {p['id']}: {p['changes']}")
        print(f"      Rationale: {p['rationale'][:60]}...")
    
    print("\n[4] Converting to candidates...")
    candidates = proposer.proposals_to_candidates(proposals)
    print(f"    Candidates: {len(candidates)}")
    
    print("\n[OK] LLM Candidate Proposer Ready")
