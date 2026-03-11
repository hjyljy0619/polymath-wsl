# -*- coding: utf-8 -*-
"""
File Locking Utility v1.0
=========================
[P0-3] 파일 동시성 제어를 위한 락 유틸리티

문제:
- 주간 진화 체크와 메인 스크리너가 동시에 돌아가면 설정 파일 충돌 가능
- atomic_save만으로는 "마지막 writer가 덮어씀" 문제 해결 불가

해결:
- 파일별 락(.lock) + PID 기록
- 컨텍스트 매니저 형태로 사용
"""

import os
import time
import json
from pathlib import Path
from typing import Optional
from contextlib import contextmanager
from datetime import datetime


class FileLock:
    """
    [P0-3] 파일 기반 락
    
    Usage:
        with FileLock('deployment_config.json'):
            # 파일 읽기/쓰기 안전 영역
            ...
    """
    
    def __init__(self, file_path: str, timeout: float = 10.0):
        """
        Args:
            file_path: 락을 걸 대상 파일 경로
            timeout: 락 획득 대기 시간 (초)
        """
        self.file_path = Path(file_path)
        self.lock_path = Path(str(file_path) + '.lock')
        self.timeout = timeout
        self.acquired = False
    
    def __enter__(self):
        self.acquire()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.release()
        return False
    
    def acquire(self) -> bool:
        """락 획득 시도"""
        start_time = time.time()
        
        while time.time() - start_time < self.timeout:
            try:
                # 기존 락 파일 확인
                if self.lock_path.exists():
                    lock_info = self._read_lock_info()
                    
                    # 스테일 락 체크 (30초 이상 된 락은 만료로 간주)
                    if lock_info and self._is_stale_lock(lock_info):
                        print(f"[FileLock] Stale lock detected, removing: {self.lock_path}")
                        self.lock_path.unlink(missing_ok=True)
                    else:
                        # 다른 프로세스가 락 보유 중
                        time.sleep(0.1)
                        continue
                
                # 락 파일 생성 (원자적)
                self._write_lock_info()
                self.acquired = True
                return True
                
            except Exception as e:
                print(f"[FileLock] Error acquiring lock: {e}")
                time.sleep(0.1)
        
        raise TimeoutError(f"[FileLock] Timeout acquiring lock for {self.file_path}")
    
    def release(self):
        """락 해제"""
        if self.acquired and self.lock_path.exists():
            try:
                self.lock_path.unlink(missing_ok=True)
                self.acquired = False
            except Exception as e:
                print(f"[FileLock] Error releasing lock: {e}")
    
    def _write_lock_info(self):
        """락 파일에 정보 기록"""
        lock_info = {
            'pid': os.getpid(),
            'timestamp': datetime.now().isoformat(),
            'file': str(self.file_path)
        }
        
        # 원자적 쓰기: 임시 파일 → 이름 변경
        temp_path = Path(str(self.lock_path) + '.tmp')
        temp_path.write_text(json.dumps(lock_info), encoding='utf-8')
        temp_path.replace(self.lock_path)
    
    def _read_lock_info(self) -> Optional[dict]:
        """락 파일 정보 읽기 - [D1] 예외 명시"""
        try:
            content = self.lock_path.read_text(encoding='utf-8')
            return json.loads(content)
        except (json.JSONDecodeError, IOError, OSError):
            return None
    
    def _is_stale_lock(self, lock_info: dict) -> bool:
        """락이 만료(오래된) 것인지 확인 - [D1] 예외 명시"""
        try:
            lock_time = datetime.fromisoformat(lock_info['timestamp'])
            age = (datetime.now() - lock_time).total_seconds()
            return age > 30  # 30초 이상이면 스테일
        except (KeyError, ValueError, TypeError):
            return True  # 파싱 실패 시 스테일로 간주


@contextmanager
def file_lock(file_path: str, timeout: float = 10.0):
    """
    편의 함수: 컨텍스트 매니저로 파일 락 사용
    
    Usage:
        with file_lock('deployment_config.json'):
            config = json.load(open('deployment_config.json'))
            # 수정
            json.dump(config, open('deployment_config.json', 'w'))
    """
    lock = FileLock(file_path, timeout)
    try:
        lock.acquire()
        yield lock
    finally:
        lock.release()


class SingleInstanceLock:
    """
    [P0-3] 단일 인스턴스 락 (프로세스 중복 실행 방지)
    
    Usage:
        lock = SingleInstanceLock('evolution_engine')
        if not lock.acquire():
            print("Already running!")
            sys.exit(1)
    """
    
    def __init__(self, name: str, lock_dir: str = '.'):
        self.lock_path = Path(lock_dir) / f'.{name}.pid'
        self.acquired = False
    
    def acquire(self) -> bool:
        """락 획득 시도, 이미 실행 중이면 False"""
        if self.lock_path.exists():
            try:
                pid = int(self.lock_path.read_text().strip())
                
                # PID가 실제로 살아있는지 확인 (Windows/Unix 공통)
                if self._is_process_running(pid):
                    return False
                    
            except (ValueError, IOError, OSError):
                pass  # 읽기/파싱 실패 시 무시하고 락 재획득 시도
        
        # 새 PID 기록
        self.lock_path.write_text(str(os.getpid()))
        self.acquired = True
        return True
    
    def release(self):
        """락 해제"""
        if self.acquired and self.lock_path.exists():
            self.lock_path.unlink(missing_ok=True)
            self.acquired = False
    
    def _is_process_running(self, pid: int) -> bool:
        """PID가 실행 중인지 확인"""
        try:
            import psutil
            return psutil.pid_exists(pid)
        except ImportError:
            # psutil 없으면 OS별 확인
            try:
                os.kill(pid, 0)  # Windows에서는 작동 안 할 수 있음
                return True
            except OSError:
                return False


# === 테스트 ===
if __name__ == "__main__":
    print("=" * 60)
    print("File Locking Utility v1.0 - Test")
    print("=" * 60)
    
    # 테스트 1: 파일 락
    print("\n[1] File lock test:")
    test_file = 'test_lock_target.json'
    
    with file_lock(test_file, timeout=5.0) as lock:
        print(f"   Lock acquired: {lock.acquired}")
        print(f"   Lock file: {lock.lock_path}")
    
    print(f"   Lock released: {not Path(test_file + '.lock').exists()}")
    
    # 테스트 2: 단일 인스턴스 락
    print("\n[2] Single instance lock test:")
    instance_lock = SingleInstanceLock('test_process')
    acquired = instance_lock.acquire()
    print(f"   First acquire: {acquired}")
    
    # 두 번째 시도
    instance_lock2 = SingleInstanceLock('test_process')
    acquired2 = instance_lock2.acquire()
    print(f"   Second acquire (should fail): {acquired2}")
    
    # 정리
    instance_lock.release()
    
    print("\n[OK] File Locking Utility Ready")
