# -*- coding: utf-8 -*-
"""
Atomic File Operations v42
==========================
파일 저장의 원자성(Atomicity) 보장

문제: 파일 쓰기 중 프로세스가 죽으면 파일이 깨짐
해결: 임시 파일에 쓰고 os.replace()로 원자적 교체
"""

import os
import json
import tempfile
from pathlib import Path
from datetime import datetime


def atomic_save_json(filepath: str, data: dict, indent: int = 2) -> bool:
    """
    JSON 파일을 원자적으로 저장
    
    1. 임시 파일에 먼저 씀
    2. 쓰기 완료 후 원본 파일과 교체 (atomic)
    
    Args:
        filepath: 저장할 파일 경로
        data: 저장할 데이터 (dict)
        indent: JSON 들여쓰기
        
    Returns:
        bool: 성공 여부
    """
    filepath = Path(filepath)
    temp_path = filepath.with_suffix('.tmp')
    
    try:
        # 1. 임시 파일에 쓰기
        with open(temp_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=indent, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())  # 디스크에 확실히 쓰기
        
        # 2. 원자적 교체
        os.replace(temp_path, filepath)
        
        return True
        
    except Exception as e:
        print(f"[AtomicSave] FAILED: {filepath} - {e}")
        # 임시 파일 정리
        if temp_path.exists():
            try:
                temp_path.unlink()
            except (IOError, OSError):
                pass  # 임시 파일 삭제 실패는 무시
        raise  # 에러를 다시 발생시켜 호출자가 처리하도록


def safe_load_json(filepath: str, 
                   required: bool = False,
                   default: dict = None) -> dict:
    """
    JSON 파일을 안전하게 로드
    
    Args:
        filepath: 로드할 파일 경로
        required: True면 파일 없을 시 에러 발생 (Fail-closed)
        default: 파일 없을 때 기본값 (required=False일 때만)
        
    Returns:
        dict: 로드된 데이터
        
    Raises:
        FileNotFoundError: required=True이고 파일 없을 때
        json.JSONDecodeError: 파일이 깨졌을 때
    """
    filepath = Path(filepath)
    
    if not filepath.exists():
        if required:
            raise FileNotFoundError(
                f"[SafeLoad] CRITICAL: Required file not found: {filepath}"
            )
        print(f"[SafeLoad] File not found, using default: {filepath}")
        return default if default is not None else {}
    
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            return json.load(f)
            
    except json.JSONDecodeError as e:
        # 파일이 깨진 경우 - 백업 생성 후 에러
        backup_path = filepath.with_suffix(f'.corrupted_{datetime.now().strftime("%Y%m%d_%H%M%S")}')
        try:
            filepath.rename(backup_path)
            print(f"[SafeLoad] Corrupted file backed up to: {backup_path}")
        except (IOError, OSError) as rename_err:
            print(f"[SafeLoad] ⚠️ Failed to backup corrupted file: {rename_err}")
        
        raise json.JSONDecodeError(
            f"File corrupted: {filepath}. Backup created.",
            e.doc, e.pos
        )


class StateFileError(Exception):
    """상태 파일 관련 에러"""
    pass


def atomic_save_json_locked(filepath: str, data: dict, 
                            indent: int = 2, timeout: float = 10.0) -> bool:
    """
    [R4] 파일 락 + Atomic 저장 통합
    
    동시 실행 환경(스케줄러, 주간 사이클 등)에서 안전한 저장.
    락 획득 -> Atomic 저장 -> 락 해제 순서로 진행.
    
    Args:
        filepath: 저장할 파일 경로
        data: 저장할 데이터 (dict)
        indent: JSON 들여쓰기
        timeout: 락 획득 대기 시간 (초)
        
    Returns:
        bool: 성공 여부
        
    Raises:
        TimeoutError: 락 획득 실패 시
    """
    try:
        from file_lock import file_lock
        
        with file_lock(filepath, timeout=timeout):
            return atomic_save_json(filepath, data, indent)
            
    except ImportError:
        # file_lock 없으면 일반 atomic_save 사용
        print("[AtomicSave] WARNING: file_lock not available, using unlocked save")
        return atomic_save_json(filepath, data, indent)
    except TimeoutError as e:
        print(f"[AtomicSave] LOCKED: Could not acquire lock for {filepath}")
        raise


def safe_load_json_locked(filepath: str, 
                          required: bool = False,
                          default: dict = None,
                          timeout: float = 10.0) -> dict:
    """
    [R4] 파일 락 + Safe 로드 통합
    
    동시 실행 환경에서 안전한 로드.
    다른 프로세스가 쓰기 중일 때 대기.
    
    Args:
        filepath: 로드할 파일 경로
        required: True면 파일 없을 시 에러
        default: 기본값
        timeout: 락 대기 시간
        
    Returns:
        dict: 로드된 데이터
    """
    try:
        from file_lock import file_lock
        
        with file_lock(filepath, timeout=timeout):
            return safe_load_json(filepath, required, default)
            
    except ImportError:
        return safe_load_json(filepath, required, default)
    except TimeoutError:
        print(f"[SafeLoad] WARNING: Lock timeout for {filepath}, loading anyway")
        return safe_load_json(filepath, required, default)


# === Test ===
if __name__ == "__main__":
    print("=" * 60)
    print("Atomic File Operations v42 - Test")
    print("=" * 60)
    
    test_file = Path("_test_atomic.json")
    
    # 1. Atomic Save 테스트
    print("\n[1] Atomic Save Test:")
    test_data = {'test': 'data', 'timestamp': datetime.now().isoformat()}
    result = atomic_save_json(test_file, test_data)
    print(f"   Save result: {result}")
    
    # 2. Safe Load 테스트
    print("\n[2] Safe Load Test:")
    loaded = safe_load_json(test_file)
    print(f"   Loaded: {loaded}")
    
    # 3. Required 파일 없음 테스트
    print("\n[3] Required File Missing Test:")
    try:
        safe_load_json("_nonexistent.json", required=True)
    except FileNotFoundError as e:
        print(f"   Expected error: {type(e).__name__}")
    
    # 정리
    test_file.unlink()
    
    print("\n[OK] Atomic File Operations Ready")
