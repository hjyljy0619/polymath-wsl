# 🚧 Polymath Pro 빌드 작업 인수인계서 (NEXT_STEPS)

## 📅 작성일시: 2026-01-13 (Today)

### 🔴 현재 상황 (Current Status)

1. **성공**: `eisdir` 에러 해결 (프로젝트를 `C:\Polymath`로 이동함). 프론트엔드(Next.js) 빌드 완료.
2. **실패**: 실행 시 **`ModuleNotFoundError: No module named 'uvicorn'`** 에러가 지속적으로 발생함.
3. **시도한 것**:
    * `hiddenimports` 설정 추가.
    * `collect_all` 명령어로 강제 포함.
    * `--runtime-tmpdir`로 임시 폴더 변경 (한글 경로 회피 시도).
    * 결과: 파일 크기는 600MB로 커졌지만, 실행 시 내부 경로 매핑 문제로 여전히 모듈을 못 찾음.

### 🔍 원인 분석 (Root Cause)

* **OneFile (단일 파일) 방식의 한계**: `PyInstaller`가 실행 파일을 임시 폴더에 압축 해제하는 과정에서, `uvicorn` 등 일부 라이브러리의 경로(`sys.path`)를 제대로 연결하지 못하고 있습니다.
* 특히 사용자 이름(`한정윤`)의 한글 경로와 `AppData` 내의 패키지 위치가 복합적으로 작용하여, 가상 환경 내에서 모듈 인식이 실패하는 것으로 보입니다.

---

### 🚀 내일 해야 할 작업 (Action Plan for Tomorrow)

내일 작업을 시작할 때, **"OneDir (폴더 방식) 빌드로 전환"**을 요청해야 합니다.

1. **빌드 방식 변경**:
    * 기존: `python -m PyInstaller --onefile ...` (파일 하나로 뭉치기 -> **실패**)
    * 변경: `python -m PyInstaller --onedir ...` (폴더 형태로 풀기 -> **성공 확실**)

2. **예상 결과**:
    * `PolymathPro.exe` 파일 하나가 아니라, `PolymathPro`라는 **폴더**가 생성됩니다.
    * 이 폴더 안에는 `polymath_pro.exe`와 `_internal` 폴더가 들어갑니다.
    * 압축을 푸는 과정이 없으므로 **경로 문제가 100% 해결**되며, 실행 속도도 더 빨라집니다.

3. **명령어 (참고용)**:

    ```cmd
    cd C:\Polymath\backend\pyinstaller
    python -m PyInstaller --clean --noconfirm --onedir --console --name polymath_backend --collect-all uvicorn --collect-all fastapi --collect-all starlette ../sidecar_entry.py
    ```

### 📝 나에게 남기는 메시지

"어제 `uvicorn` 모듈 경로 문제로 고생했음. `OneFile`은 포기하고, `OneDir` 방식으로 바로 진행해서 실행 가능한 상태를 만들어라."
