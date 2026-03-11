# -*- coding: utf-8 -*-
"""
Secure Config v1.0
==================
[보안 강화] API 키 및 비밀 정보 안전 조회

문제:
- API 키를 평문 파일(kis_api.txt)에서 읽으면 유출 위험
- Git에 실수로 커밋될 수 있음

해결 (우선순위):
1. 환경변수에서 조회 (권장)
2. 파일에서 fallback (기존 호환)
3. Windows 자격 증명 관리자 (고급)
"""

import os
from pathlib import Path
from typing import Optional


def get_api_key(key_name: str, 
                file_fallback: str = None,
                required: bool = True) -> Optional[str]:
    """
    API 키 안전 조회
    
    조회 순서:
    1. 환경변수: {KEY_NAME} (예: KIS_API_KEY)
    2. 파일: file_fallback 경로 (예: kis_api.txt)
    
    Args:
        key_name: 환경변수 이름 (예: 'KIS_API_KEY')
        file_fallback: 파일 경로 (환경변수 없을 때)
        required: True면 키 없을 시 예외 발생
        
    Returns:
        API 키 문자열 (없으면 None)
        
    Raises:
        ValueError: required=True인데 키를 찾지 못할 때
    """
    # 1. 환경변수에서 조회 (권장)
    key = os.environ.get(key_name)
    if key:
        # 앞뒤 공백 제거
        key = key.strip()
        if key:
            print(f"[SecureConfig] {key_name} loaded from environment variable")
            return key
    
    # 2. 파일에서 fallback
    if file_fallback:
        file_path = Path(file_fallback)
        if file_path.exists():
            try:
                key = file_path.read_text(encoding='utf-8').strip()
                if key:
                    print(f"[SecureConfig] ⚠️ {key_name} loaded from file (consider using env var)")
                    return key
            except Exception as e:
                print(f"[SecureConfig] Failed to read {file_fallback}: {e}")
    
    # 3. 없음
    if required:
        raise ValueError(
            f"[SecureConfig] {key_name} not found. "
            f"Set environment variable {key_name} or provide file at {file_fallback}"
        )
    
    return None


def get_kis_api_key() -> str:
    """
    한국투자증권 API 키 조회 (편의 함수)
    
    환경변수: KIS_API_KEY, KIS_API_SECRET
    파일 fallback: kis_api.txt (첫 줄: key, 둘째 줄: secret)
    """
    return get_api_key('KIS_API_KEY', 'kis_api.txt', required=True)


def get_kis_api_secret() -> str:
    """한국투자증권 API Secret 조회"""
    return get_api_key('KIS_API_SECRET', 'kis_api_secret.txt', required=True)


def set_api_key_from_file(file_path: str, env_name: str) -> bool:
    """
    파일에서 읽어서 환경변수로 설정 (세션 내에서만)
    
    기존 파일 사용자를 위한 마이그레이션 헬퍼
    """
    try:
        path = Path(file_path)
        if path.exists():
            key = path.read_text(encoding='utf-8').strip()
            os.environ[env_name] = key
            print(f"[SecureConfig] Set {env_name} from {file_path}")
            return True
    except Exception as e:
        print(f"[SecureConfig] Failed: {e}")
    return False


# === 테스트 ===
if __name__ == "__main__":
    print("=" * 60)
    print("Secure Config v1.0 - Test")
    print("=" * 60)
    
    # 1. 환경변수 테스트
    print("\n[1] Environment variable test:")
    os.environ['TEST_API_KEY'] = 'test_key_12345'
    key = get_api_key('TEST_API_KEY', required=False)
    print(f"   Result: {key}")
    
    # 2. fallback 테스트
    print("\n[2] File fallback test:")
    test_file = Path('test_api_key.txt')
    test_file.write_text('fallback_key_67890')
    
    key = get_api_key('NONEXISTENT_KEY', 'test_api_key.txt', required=False)
    print(f"   Result: {key}")
    
    # 정리
    test_file.unlink(missing_ok=True)
    del os.environ['TEST_API_KEY']
    
    print("\n[OK] Secure Config Ready")
