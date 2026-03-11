"""
Model Manager - Auto-Switching Engine for LM Studio
"인사팀장": 상황에 따라 최적의 AI 모델을 자동으로 로드/언로드합니다.

Usage:
  from api.model_manager import ensure_model_loaded, ModelRole
  ensure_model_loaded(ModelRole.BUILDER)  # Qwen-32B 로드
  ensure_model_loaded(ModelRole.VISION)   # LlaVA 로드 (32B 자동 언로드)
"""
from __future__ import annotations
import os
import subprocess
import time
from enum import Enum
from typing import Optional

# === 모델 역할(Role) 정의 ===
class ModelRole(str, Enum):
    BUILDER = "builder"      # 코딩 전문가 (Qwen-32B)
    LEARNER = "learner"      # 아이디어 발상 (Qwen-14B)
    AUDITOR = "auditor"      # 추론/검증 (DeepSeek-R1)
    VISION = "vision"        # 이미지 분석 (LlaVA)

# === 모델 ID 매핑 (lms ls 결과 기반) ===
# .env 설정을 우선시하도록 수정
MODEL_MAP = {
    ModelRole.BUILDER: os.getenv("LMSTUDIO_BUILDER_MODEL", "qwen/qwen3-30b-a3b-2507"),
    ModelRole.LEARNER: os.getenv("LMSTUDIO_LEARNER_MODEL", "qwen/qwen3-30b-a3b-2507"),
    ModelRole.AUDITOR: os.getenv("LMSTUDIO_AUDITOR_MODEL", "qwen/qwen3-30b-a3b-2507"),
    ModelRole.VISION: os.getenv("LMSTUDIO_VISION_MODEL", "llava-v1.5-7b-llamafile"),
}

# === 현재 로드된 모델 추적 ===
_current_model: Optional[ModelRole] = None
_context_length = int(os.getenv("POLYMATH_LMSTUDIO_CONTEXT_LENGTH", "4096"))

def _run_lms(args: list[str], timeout: int = 60) -> str:
    """LM Studio CLI 명령어 실행"""
    cmd = ["lms"] + args
    print(f"[ModelManager] Executing: {' '.join(cmd)}")
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            shell=True  # Windows needs this
        )
        if result.returncode != 0:
            print(f"[ModelManager] Error: {result.stderr}")
            raise Exception(f"lms command failed: {result.stderr}")
        return result.stdout
    except subprocess.TimeoutExpired:
        raise Exception(f"lms command timed out after {timeout}s")

def get_loaded_model() -> Optional[str]:
    """현재 LM Studio에 로드된 모델 ID 확인"""
    try:
        output = _run_lms(["ps"])
        # lms ps 출력 예시:
        # IDENTIFIER                      MODEL                         STATUS    SIZE       CONTEXT    TTL
        # qwen/qwen3-30b-a3b-2507         qwen/qwen3-30b-a3b-2507       IDLE      18+ GB     4096          
        
        lines = output.strip().split('\n')
        for i, line in enumerate(lines):
            if i == 0:  # 첫 번째 줄(헤더) 스킵
                continue
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) >= 3:
                # STATUS가 IDLE이면 로드된 것으로 간주
                if 'IDLE' in parts or 'LOADED' in parts or '✓' in line:
                    model_id = parts[0]  # IDENTIFIER 컬럼
                    # 중복 모델(:2, :3 등) 제외하고 첫 번째 것만 반환
                    if ':' not in model_id or model_id.endswith(':1'):
                        return model_id.split(':')[0]  # 기본 모델 ID만 반환
        return None
    except Exception as e:
        print(f"[ModelManager] get_loaded_model error: {e}")
        return None

def unload_current_model() -> bool:
    """현재 모델 언로드"""
    global _current_model
    try:
        _run_lms(["unload", "--yes"])
        _current_model = None
        print("[ModelManager] Model unloaded successfully")
        return True
    except Exception as e:
        print(f"[ModelManager] Unload failed: {e}")
        return False

def load_model(role: ModelRole) -> bool:
    """특정 역할의 모델 로드 (기존 모델은 자동 언로드, 완료까지 대기)"""
    global _current_model
    
    model_id = MODEL_MAP.get(role)
    if not model_id:
        raise ValueError(f"Unknown role: {role}")
    
    # [개선] 실제 LM Studio에 로드된 모델 확인
    loaded = get_loaded_model()
    if loaded and model_id in loaded:
        _current_model = role
        print(f"[ModelManager] ✅ Model already in LM Studio: {role.value} (skipping reload)")
        return True
    
    if _current_model == role:
        print(f"[ModelManager] Model already tracked: {role.value}")
        return True
    
    print(f"[ModelManager] 🔄 Loading model: {model_id} (Role: {role.value})...")
    print(f"[ModelManager] ⏳ 모델 로딩 중... (최대 2분 소요될 수 있습니다)")
    
    try:
        # [개선] 먼저 기존 모델 모두 언로드 (중복 방지)
        try:
            _run_lms(["unload", "--all"], timeout=30)
        except:
            pass  # 이미 언로드된 상태일 수 있음
        
        # Context length is configurable to keep large models stable on limited VRAM.
        _run_lms(
            ["load", model_id, "--yes", "--gpu", "max", "--context-length", str(max(1024, _context_length))],
            timeout=180,
        )
        
        # [NEW] 로드 완료 확인 (최대 60초 대기)
        max_wait = 60
        wait_interval = 3
        waited = 0
        
        while waited < max_wait:
            loaded = get_loaded_model()
            if loaded and model_id in loaded:
                _current_model = role
                print(f"[ModelManager] ✅ Model loaded successfully: {role.value}")
                return True
            
            time.sleep(wait_interval)
            waited += wait_interval
            print(f"[ModelManager] ⏳ Waiting for model load... ({waited}s)")
        
        # 타임아웃 - 하지만 로드는 되었을 수 있음
        _current_model = role
        print(f"[ModelManager] ⚠️ Model load timeout, but proceeding: {role.value}")
        return True
        
    except Exception as e:
        print(f"[ModelManager] ❌ Load failed: {e}")
        # 실패해도 기존 모델로 계속 진행 (graceful degradation)
        return False

def ensure_model_loaded(role: ModelRole) -> bool:
    """
    해당 역할에 맞는 모델이 로드되었는지 확인하고, 아니면 교체합니다.
    
    이 함수가 Router에서 호출되는 메인 인터페이스입니다.
    """
    global _current_model
    
    # 이미 맞는 모델이면 바로 리턴
    if _current_model == role:
        return True
    
    # 아니면 교체
    return load_model(role)

def get_current_role() -> Optional[ModelRole]:
    """현재 활성화된 모델의 역할 반환"""
    return _current_model

# === 초기화: 시작 시 현재 로드된 모델 파악 ===
def _init_state():
    global _current_model
    loaded = get_loaded_model()
    if loaded:
        for role, model_id in MODEL_MAP.items():
            if model_id in loaded:
                _current_model = role
                print(f"[ModelManager] Detected loaded model: {role.value}")
                return
    _current_model = None
    print("[ModelManager] No model currently loaded")

# 모듈 로드 시 초기화
_init_state()
