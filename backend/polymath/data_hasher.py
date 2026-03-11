# -*- coding: utf-8 -*-
"""
Data Hasher v1.0
================
[P1-1] 데이터/실행 재현성을 위한 데이터 스냅샷 해싱

목적:
- "동일 데이터 = 동일 결과" 보장
- 학습에 사용된 데이터의 정확한 상태 기록
- 원본 데이터 파일 변경 감지
"""

import hashlib
import os
import glob
from pathlib import Path
from typing import List, Dict

class DataHasher:
    """데이터 무결성 및 버전 관리용 해시 계산기"""
    
    def __init__(self, data_dir: str = '.'):
        self.data_dir = Path(data_dir)
        
    def get_data_snapshot_hash(self, pattern: str = "*.csv") -> Dict[str, str]:
        """
        데이터 디렉토리의 파일 상태 해시 계산
        
        Args:
            pattern: 대상 파일 패턴 (예: "daily_price_*.csv")
            
        Returns:
            {
                'combined_hash': 'sha256...',  # 전체 스냅샷 ID
                'files': {fn: hash, ...},      # 개별 파일 해시
                'file_count': int,
                'total_size': int
            }
        """
        files = sorted(list(self.data_dir.glob(pattern)))
        file_hashes = {}
        total_size = 0
        
        hasher = hashlib.sha256()
        
        for fpath in files:
            try:
                # 메타데이터 해싱 (크기 + 수정시간)
                stat = fpath.stat()
                file_info = f"{fpath.name}:{stat.st_size}:{int(stat.st_mtime)}"
                hasher.update(file_info.encode('utf-8'))
                
                # 파일별 정보 기록
                file_hashes[fpath.name] = {
                    'size': stat.st_size,
                    'mtime': int(stat.st_mtime)
                }
                total_size += stat.st_size
                
            except Exception as e:
                print(f"[DataHasher] Failed to hash {fpath}: {e}")
        
        return {
            'snapshot_id': hasher.hexdigest()[:16],
            'timestamp': int(files[0].stat().st_mtime) if files else 0,
            'file_count': len(files),
            'total_bytes': total_size,
            'details': file_hashes
        }

    @staticmethod
    def get_input_hash(tickers: List[str], start_date: str, end_date: str) -> str:
        """
        입력 파라미터(기간/티커) 해시
        
        학습 설정의 고유 ID 생성용
        """
        content = f"{sorted(tickers)}|{start_date}|{end_date}"
        return hashlib.sha256(content.encode('utf-8')).hexdigest()[:12]
    
    # [R3] 강화된 내용 해시 메서드들
    CONTENT_HASH_PATTERNS = ['deployment_config.json', '*.csv', '*.json']
    SIZE_THRESHOLD_BYTES = 100 * 1024  # 100KB
    
    def get_content_hash(self, file_path: Path) -> str:
        """
        [R3] SHA256 내용 기반 해시 (작은 파일용)
        
        파일 전체 내용을 읽어 해시. 100KB 이하 권장.
        
        Args:
            file_path: 해시할 파일 경로
            
        Returns:
            str: SHA256 해시 (앞 16자)
        """
        if isinstance(file_path, str):
            file_path = Path(file_path)
        
        try:
            with open(file_path, 'rb') as f:
                content = f.read()
            return hashlib.sha256(content).hexdigest()[:16]
        except Exception as e:
            print(f"[DataHasher] Content hash failed for {file_path}: {e}")
            return "error_" + str(hash(str(file_path)))[:8]
    
    def get_sampled_hash(self, file_path: Path, sample_size: int = 4096) -> str:
        """
        [R3] 헤더+중간+끝 샘플링 해시 (큰 파일용)
        
        대용량 파일의 경우 전체를 읽지 않고 샘플링하여 해시.
        
        Args:
            file_path: 해시할 파일 경로
            sample_size: 각 구간별 샘플 크기 (기본 4KB)
            
        Returns:
            str: 샘플링 해시 (앞 16자)
        """
        if isinstance(file_path, str):
            file_path = Path(file_path)
        
        try:
            file_size = file_path.stat().st_size
            
            with open(file_path, 'rb') as f:
                # 헤더
                header = f.read(sample_size)
                
                # 중간
                mid_pos = max(0, file_size // 2 - sample_size // 2)
                f.seek(mid_pos)
                middle = f.read(sample_size)
                
                # 끝
                tail_pos = max(0, file_size - sample_size)
                f.seek(tail_pos)
                tail = f.read(sample_size)
                
                # 조합하여 해시
                combined = header + middle + tail + str(file_size).encode()
                return hashlib.sha256(combined).hexdigest()[:16]
                
        except Exception as e:
            print(f"[DataHasher] Sampled hash failed for {file_path}: {e}")
            return "error_" + str(hash(str(file_path)))[:8]
    
    def get_smart_hash(self, file_path: Path) -> Dict[str, str]:
        """
        [R3] 스마트 해시 - 파일 크기에 따라 자동 선택
        
        - 100KB 이하: 전체 내용 SHA256
        - 100KB 초과: 샘플링 해시
        
        Args:
            file_path: 해시할 파일 경로
            
        Returns:
            {'hash': str, 'method': 'content'|'sampled', 'size': int}
        """
        if isinstance(file_path, str):
            file_path = Path(file_path)
        
        try:
            file_size = file_path.stat().st_size
            
            if file_size <= self.SIZE_THRESHOLD_BYTES:
                hash_val = self.get_content_hash(file_path)
                method = 'content'
            else:
                hash_val = self.get_sampled_hash(file_path)
                method = 'sampled'
            
            return {
                'hash': hash_val,
                'method': method,
                'size': file_size,
                'file': file_path.name
            }
        except Exception as e:
            return {
                'hash': f"error_{hash(str(file_path)) % 100000}",
                'method': 'error',
                'size': 0,
                'file': str(file_path),
                'error': str(e)
            }
    
    def get_critical_files_hash(self) -> Dict[str, any]:
        """
        [R3] 중요 설정 파일들의 내용 해시 일괄 계산
        
        deployment_config.json, 티커 CSV 등 무결성이 중요한 파일들.
        
        Returns:
            {
                'combined_hash': str,
                'files': {filename: {hash, method, size}, ...},
                'timestamp': str
            }
        """
        from datetime import datetime
        
        critical_files = [
            'deployment_config.json',
            'tickers_us.csv',
            'tickers_kr.csv',
            'tickers_safe_haven.csv'
        ]
        
        file_hashes = {}
        hasher = hashlib.sha256()
        
        for fname in critical_files:
            fpath = self.data_dir / fname
            if fpath.exists():
                info = self.get_smart_hash(fpath)
                file_hashes[fname] = info
                hasher.update(info['hash'].encode())
        
        return {
            'combined_hash': hasher.hexdigest()[:20],
            'files': file_hashes,
            'file_count': len(file_hashes),
            'timestamp': datetime.now().isoformat()
        }


# === 테스트 ===
if __name__ == "__main__":
    print("=" * 60)
    print("Data Hasher v1.0 - Test")
    print("=" * 60)
    
    hasher = DataHasher()
    
    # 1. CSV 스냅샷
    snapshot = hasher.get_data_snapshot_hash("*.csv")
    print(f"\n[1] Data Snapshot:")
    print(f"   ID: {snapshot['snapshot_id']}")
    print(f"   Files: {snapshot['file_count']}")
    
    # 2. 입력 해시
    inp_hash = DataHasher.get_input_hash(['AAPL', 'MSFT'], '2020-01-01', '2023-12-31')
    print(f"\n[2] Input Hash: {inp_hash}")
    
    print("\n[OK] Data Hasher Ready")
