"""
Polymath - 파일 읽기 도구
로컬 파일을 읽어서 LLM 컨텍스트에 포함
"""

import os
import re
from pathlib import Path
from typing import Optional, Tuple


class FileReader:
    """로컬 파일 읽기 및 분석 도구"""
    
    # 지원 확장자
    ALLOWED_EXTENSIONS = {
        '.py', '.js', '.ts', '.jsx', '.tsx',  # 코드
        '.json', '.yaml', '.yml', '.toml',     # 설정
        '.md', '.txt', '.rst',                 # 문서
        '.html', '.css', '.scss',              # 웹
        '.csv', '.xml',                        # 데이터
        '.sh', '.bat', '.ps1',                 # 스크립트
        '.sql',                                 # 데이터베이스
        '.java', '.c', '.cpp', '.h', '.hpp',   # 컴파일 언어
        '.go', '.rs', '.rb', '.php',           # 기타 언어
        '.zip',                                 # 압축 파일 (NEW)
    }
    
    # 최대 파일 크기 (1MB) - 대규모 코드 분석을 위해 증량
    MAX_FILE_SIZE = 2_000_000 # 2MB로 증량 (Chunking 지원)
    CHUNK_THRESHOLD = 20_000  # 20KB 초과 시 요약 읽기 모드 전환
    
    # 파일 요청 패턴 (더 자연스러운 감지)
    FILE_PATTERNS = [
        # 1. 명시적 명령
        r'/file:(.+?)(?:\s|$)',
        r'파일\s*[:：]\s*(.+?)(?:\s|$)',
        
        # 2. 자연어 경로 언급 (Windows/Unix 경로)
        # 예: "e:\v34 폴더 봐줘", "C:/Users/test/config.json 분석해"
        r'([a-zA-Z]:\\[\\\S| ]+)',  # Windows 절대 경로
        r'([a-zA-Z]:/[/\S| ]+)',    # Windows forward slash
        r'(/[a-zA-Z0-9_\-\./]+)',   # Unix/Mac 절대 경로
    ]
    
    # 🔒 민감한 파일 패턴 (허락 필요)
    SENSITIVE_PATTERNS = [
        r'\.env', r'config\.json', r'credentials', r'secret', r'password', 
        r'id_rsa', r'\.pem', r'\.key', r'token', r'auth'
    ]
    
    def __init__(self, allowed_roots: list = None):
        """
        Args:
            allowed_roots: 접근 허용 경로 목록 (보안용)
        """
        self.allowed_roots = allowed_roots or []
    
    def detect_file_request(self, user_input: str) -> Tuple[Optional[str], bool]:
        """
        사용자 입력에서 파일 경로 추출 및 보안 검사
        
        Args:
            user_input: 사용자 입력 텍스트
            
        Returns:
            (감지된 경로, 민감한 파일 여부)
        """
        detected_path = None
        
        for pattern in self.FILE_PATTERNS:
            match = re.search(pattern, user_input, re.IGNORECASE)
            if match:
                # 추출 및 정제
                raw_path = match.group(1).strip().strip('"\'').rstrip('.,은는이가을를') # 조사 제거 시도
                
                # 유효성 검사 (실제로 존재하는 경우만)
                try:
                    if os.path.exists(raw_path):
                        detected_path = raw_path
                        break
                except:
                    continue
        
        if detected_path:
            # 민감도 체크
            is_sensitive = any(re.search(p, detected_path, re.IGNORECASE) for p in self.SENSITIVE_PATTERNS)
            return detected_path, is_sensitive
            
        return None, False
    
    def read_file(self, file_path: str) -> Tuple[bool, str]:
        """
        파일 읽기
        
        Args:
            file_path: 파일 경로
            
        Returns:
            (성공여부, 내용 또는 에러메시지)
        """
        try:
            path = Path(file_path)
            
            # 파일 존재 확인
            if not path.exists():
                return False, f"❌ 파일을 찾을 수 없습니다: {file_path}"
            
            if not path.is_file():
                return False, f"❌ 디렉토리입니다. 파일 경로를 입력해주세요: {file_path}"
            
            # 확장자 검증
            ext = path.suffix.lower()
            if ext not in self.ALLOWED_EXTENSIONS:
                return False, f"❌ 지원하지 않는 파일 형식입니다: {ext}\n지원 형식: {', '.join(sorted(self.ALLOWED_EXTENSIONS))}"
            
            # ZIP 파일 처리 분기
            if ext == '.zip':
                return self.read_zip_file(file_path)

            
            # 파일 크기 검증
            file_size = path.stat().st_size
            if file_size > self.MAX_FILE_SIZE:
                return False, f"❌ 파일이 너무 큽니다: {file_size / 1000:.1f}KB (최대 100KB)"
            
            # 파일 읽기 Strategy: Chunking vs Full
            try:
                # 1. 파일 크기가 Chunk Threshold(20KB)를 넘으면 "요약 읽기" 모드
                if file_size > self.CHUNK_THRESHOLD:
                     # 처음 150줄만 읽기
                     head_lines = []
                     with open(path, 'r', encoding='utf-8', errors='replace') as f:
                         for _ in range(150):
                             line = f.readline()
                             if not line: break
                             head_lines.append(line)
                     
                     content = "".join(head_lines)
                     warning_msg = f"\n\n⚠️ [자동 요약 모드] 파일이 커서({file_size/1000:.1f}KB) 앞부분 150줄만 읽었습니다.\n전체를 보려면 '이 파일 분할해서 읽어줘'라고 요청하세요."
                else:
                    # 2. 작으면 전체 읽기
                    content = path.read_text(encoding='utf-8')
                    warning_msg = ""

            except UnicodeDecodeError:
                try:
                    content = path.read_text(encoding='cp949')  # 한글 Windows fallback
                    warning_msg = ""
                except:
                    return False, f"❌ 파일 인코딩을 읽을 수 없습니다: {file_path}"
            
            # 메타데이터 포함
            lines_count = content.count('\n') + 1
            result = f"""## 📄 파일 정보
- **경로**: `{path.absolute()}`
- **크기**: {file_size:,} bytes
- **라인 수**: {lines_count:,} (표시됨)
{warning_msg}

## 📝 파일 내용
```{self._get_language(ext)}
{content}
```"""
            return True, result
            
        except Exception as e:
            return False, f"❌ 파일 읽기 오류: {str(e)}"

    def _detect_encoding(self, file_path: Path) -> str:
        """파일 인코딩 감지 (utf-8, cp949, euc-kr 순 시도)"""
        encodings = ['utf-8', 'cp949', 'euc-kr', 'latin1']
        for enc in encodings:
            try:
                with open(file_path, 'r', encoding=enc) as f:
                    f.read(1024) # 처음 1KB만 읽어보기
                return enc
            except UnicodeDecodeError:
                continue
            except Exception:
                continue
        return 'utf-8' # Default

    def read_file_chunk(self, file_path: str, offset: int = 0, limit: int = 1000) -> Tuple[bool, str, int]:
        """
        [NEW] 대용량 파일 순차적 읽기 (Chunking)
        
        Args:
            file_path: 파일 경로
            offset: 시작 줄 (0-based)
            limit: 읽을 줄 수
            
        Returns:
            (성공여부, 내용청크, 전체 줄 수)
        """
        try:
            path = Path(file_path)
            if not path.exists():
                return False, "파일을 찾을 수 없습니다.", 0
            
            if not path.is_file():
                return False, "디렉토리입니다. 파일 경로를 입력해주세요.", 0
                
            enc = self._detect_encoding(path) or 'utf-8'
            
            with open(path, 'r', encoding=enc, errors='replace') as f:
                # 전체 줄 수 계산 (효율성을 위해 한 번 스캔하거나, seek 사용 고려. 여기선 단순하게)
                # 실제 사용 시에는 파일 전체를 읽지 않고, 필요한 부분만 읽도록 최적화 필요
                lines = f.readlines()
                total_lines = len(lines)
                
                if offset >= total_lines:
                    return False, "더 이상 읽을 내용이 없습니다. (파일 끝 도달)", total_lines
                
                chunk = lines[offset : offset + limit]
                content = "".join(chunk)
                
                return True, content, total_lines
        except Exception as e:
            return False, f"청크 읽기 오류: {str(e)}", 0

    def read_zip_file(self, zip_path: str) -> Tuple[bool, str]:
        """ZIP 파일 압축 해제 및 분석"""
        import zipfile
        import io
        
        try:
            path = Path(zip_path)
            if not path.exists():
                return False, f"❌ 파일을 찾을 수 없습니다: {zip_path}"

            collected_content = [f"# 📦 ZIP 파일 분석: {path.name}\n"]
            total_size = 0
            file_count = 0
            
            with zipfile.ZipFile(path, 'r') as zf:
                # 파일 목록 가져오기
                file_list = zf.infolist()
                
                # 우선순위 정렬 (코드 파일 우선)
                def get_priority(info):
                    name = info.filename.lower()
                    if any(k in name for k in ['__pycache__', '.git', 'node_modules']): return 999
                    if name.endswith('.py'): return 1
                    if name.endswith(('.js', '.ts', '.html', '.css', '.json', '.md')): return 2
                    return 50
                
                sorted_files = sorted(file_list, key=get_priority)
                
                for file_info in sorted_files:
                    # 디렉토리 제외
                    if file_info.is_dir():
                        continue
                        
                    # 숨김 파일 및 무시할 폴더 제외
                    if any(part.startswith('.') for part in Path(file_info.filename).parts):
                        continue
                    
                    # 확장자 필터링
                    ext = Path(file_info.filename).suffix.lower()
                    if ext not in self.ALLOWED_EXTENSIONS or ext == '.zip':
                        continue
                    
                    # 파일 크기 체크 (100KB)
                    if file_info.file_size > self.MAX_FILE_SIZE:
                        collected_content.append(f"\n[SKIP] {file_info.filename} (너무 큼: {file_info.file_size/1000:.1f}KB)")
                        continue
                    
                    try:
                        # 파일 읽기
                        with zf.open(file_info) as f:
                            # 텍스트로 디코딩 시도
                            content = f.read().decode('utf-8')
                            
                        lang = self._get_language(ext)
                        
                        file_block = f"""
## 📄 {file_info.filename}
```{lang}
{content}
```
"""
                        # 전체 용량 제한 (2MB)
                        if total_size + len(content) > 2_000_000:
                            collected_content.append(f"\n\n⚠️ [중단] 용량 제한으로 {file_info.filename} 및 이후 파일 생략")
                            break
                            
                        collected_content.append(file_block)
                        total_size += len(content)
                        file_count += 1
                        
                    except UnicodeDecodeError:
                        try:
                            # cp949 시도
                            with zf.open(file_info) as f:
                                content = f.read().decode('cp949')
                                collected_content.append(f"## 📄 {file_info.filename}\n```\n{content}\n```\n")
                                total_size += len(content)
                                file_count += 1
                        except:
                            collected_content.append(f"\n[SKIP] {file_info.filename} (텍스트 아님)")
                    except Exception as e:
                        collected_content.append(f"\n[ERROR] {file_info.filename}: {e}")
            
            if file_count == 0:
                return False, "❌ ZIP 파일 내에 읽을 수 있는 텍스트/코드 파일이 없습니다."
                
            return True, "\n".join(collected_content)
            
        except Exception as e:
            return False, f"❌ ZIP 파일 열기 오류: {e}"

    def read_directory(self, dir_path: str) -> Tuple[bool, str]:
        """
        폴더 내 모든 코드/텍스트 파일 읽기 (복잡한 프로젝트 분석용)
        
        Args:
            dir_path: 폴더 경로
            
        Returns:
            (성공여부, 통합된 내용)
        """
        try:
            path = Path(dir_path)
            if not path.exists() or not path.is_dir():
                return False, f"❌ 유효한 폴더가 아닙니다: {dir_path}"
                
            collected_content = [f"# 📁 폴더 분석: {path.name}\n"]
            total_size = 0
            file_count = 0
            
            # 1. 모든 파일 수집
            all_files = []
            for file in path.rglob("*"):
                # 숨김 폴더/파일 제외
                if any(part.startswith('.') for part in file.parts):
                    continue
                if file.is_file() and file.suffix.lower() in self.ALLOWED_EXTENSIONS:
                    all_files.append(file)
            
            # 2. 우선순위 정렬 함수 (핵심 파일 우선)
            def get_priority(file_path):
                name = file_path.name.lower()
                # Priority 0: 핵심 로직 (Super Screener, Main, Core 등)
                if any(k in name for k in ['super_', 'screener', 'main', 'polymath', 'core', 'logic', 'maestro']):
                    return 0
                # Priority 1: 일반 Python 코드
                if file_path.suffix == '.py':
                    if any(k in name for k in ['test', 'verify']): return 10 # 테스트 코드는 후순위
                    return 1
                # Priority 2: 주요 웹 소스
                if file_path.suffix in ['.js', '.ts', '.jsx', '.tsx', '.html']:
                    return 2
                # Priority 3: 설정 파일
                if file_path.suffix in ['.json', '.yaml', '.yml']:
                    return 3
                # Priority 99: 문서 (README 등 - 사용자 요청에 따라 최하위)
                if 'readme' in name or file_path.suffix in ['.md', '.txt']:
                    return 99
                return 50 # 기타
                
            # 정렬 실행
            sorted_files = sorted(all_files, key=get_priority)
            
            # 3. 우선순위대로 읽기
            for file in sorted_files:
                # 개별 파일 크기 체크 (100KB)
                if file.stat().st_size > self.MAX_FILE_SIZE:
                    collected_content.append(f"\n[SKIP] {file.name} (너무 큼: {file.stat().st_size/1000:.1f}KB)")
                    continue
                    
                try:
                    content = file.read_text(encoding='utf-8', errors='ignore')
                    rel_path = file.relative_to(path)
                    lang = self._get_language(file.suffix.lower())
                    
                    # 파일 블록 생성
                    file_block = f"""
## 📄 {rel_path}
```{lang}
{content}
```
"""
                    # 용량 체크 (여유 공간 확인)
                    if total_size + len(content) > 2_000_000:
                        collected_content.append(f"\n\n⚠️ [중단] 용량 제한으로 {file.name} 및 이후 파일 생략 (중요도 순으로 이미 읽음)")
                        break
                        
                    collected_content.append(file_block)
                    total_size += len(content)
                    file_count += 1
                    
                except Exception as e:
                    collected_content.append(f"\n[ERROR] {file.name}: {str(e)}")
            
            if file_count == 0:
                return False, "❌ 분석할 텍스트/코드 파일이 이 폴더에 없습니다."
                
            final_report = "\n".join(collected_content)
            return True, final_report
            
        except Exception as e:
            return False, f"❌ 폴더 읽기 오류: {str(e)}"
    
    def _get_language(self, ext: str) -> str:
        """확장자로 언어 추정"""
        lang_map = {
            '.py': 'python',
            '.js': 'javascript',
            '.ts': 'typescript',
            '.jsx': 'jsx',
            '.tsx': 'tsx',
            '.json': 'json',
            '.yaml': 'yaml',
            '.yml': 'yaml',
            '.md': 'markdown',
            '.html': 'html',
            '.css': 'css',
            '.sql': 'sql',
            '.sh': 'bash',
            '.java': 'java',
            '.c': 'c',
            '.cpp': 'cpp',
            '.go': 'go',
            '.rs': 'rust',
            '.rb': 'ruby',
        }
        return lang_map.get(ext, '')
    
    def build_analysis_prompt(self, file_content: str, user_request: str) -> str:
        """
        파일 분석용 프롬프트 생성
        
        Args:
            file_content: 파일 내용 (read_file 결과)
            user_request: 사용자 요청
            
        Returns:
            LLM에 전달할 프롬프트
        """
        return f"""{file_content}

---

## 💬 사용자 요청
{user_request}

---

**위 파일에 대해 분석하고 답변해주세요. 코드인 경우:**
1. 주요 기능 설명
2. 잠재적 문제점이나 개선점
3. 코드 품질 평가
"""


if __name__ == "__main__":
    # 테스트
    reader = FileReader()
    
    # 파일 경로 감지 테스트
    test_inputs = [
        "/file:e:\\test.py 분석해줘",
        "파일: test.json 설명해줘",
        "분석해줘: main.py",
    ]
    
    for inp in test_inputs:
        detected = reader.detect_file_request(inp)
        print(f"Input: {inp}")
        print(f"Detected: {detected}\n")
