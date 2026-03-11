# Polymath Backend Runbook (Execution + Env)

## 1) 실행 엔트리포인트
- 권장 전체 실행: `PolymathPro.bat` (repo root)
  - Backend: `backend/sidecar_entry.py`
  - Frontend: `frontend` dev server
- 백엔드 단독 실행: `run_backend.bat`
  - 내부에서 `backend/sidecar_entry.py` 실행

## 2) 환경변수 로딩 흐름
1. `backend/sidecar_entry.py`
   - `backend/.env`를 먼저 로드 (`load_dotenv(..., override=False)`).
2. `backend/main.py` import 시점
   - 동일한 `backend/.env`를 다시 로드 (`override=False`라 기존 값 유지).
3. 이후 모듈별 `os.getenv(...)`
   - 예: `backend/api/polymathpro_router.py`, `backend/polymath/maestro.py`, `backend/polymath/search_tool.py`.

요약: 실질 기준 파일은 `backend/.env` 하나이며, override가 꺼져 있어 선행 프로세스 환경값을 덮어쓰지 않음.

## 3) 실행 명령어 (권장 2개)
1. 전체 스택: `PolymathPro.bat`
2. 백엔드만: `run_backend.bat`

## 4) venv 정책 (혼재 방지)
- 표준 가상환경: `backend/.venv`
- 런처 우선순위:
  - 1순위 `backend/.venv`
  - 2순위 `backend/.venv_build`
  - 없으면 시스템 `python`
- `root/venv`는 런처 경로에서 제외 (혼재 방지 목적).

## 5) 경로/import 원칙
- 백엔드는 `backend`를 작업 디렉터리로 실행.
- 엔트리 기준 import는 `main.py` + `polymath/*` 경로를 우선 사용.
- 실행 디렉터리가 바뀌면 상대 import가 깨질 수 있으므로, 런처 경로 고정을 유지.

## 6) 백업/임시 파일 정책
- `*.bak*`, `*_bak*`, `backup_*`, `tmp_*`는 실행 경로에서 참조하지 않음.
- 검색 노이즈를 줄이기 위해 repo `.ignore`에서 기본 제외.
- 실제 정리는 운영 확인 후 일괄(즉시 삭제보다 보수적 정리 권장).

## 7) 민감정보 마스킹 규칙
- `.env` 공유/로그 출력 시 값은 반드시 마스킹:
  - `API_KEY=****`
  - `TOKEN=****`
  - `SECRET=****`
- 키/토큰 원문은 문서/로그/스크린샷에 노출 금지.
