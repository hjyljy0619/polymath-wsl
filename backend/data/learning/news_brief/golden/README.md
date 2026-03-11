# News Brief Golden Set

이 폴더는 뉴스 요약 품질 기준(골든셋)과 스타일 계약을 보관합니다.

## 파일
- `style_contract.json`: 런타임 스타일 게이트에서 사용하는 최소 계약
- `news_brief_goldens.jsonl` (생성 파일): 좋은 출력 샘플
- `news_brief_rejected.jsonl` (선택): 나쁜 출력 샘플

## 생성 스크립트
```bash
cd /home/hjyljy0619/polymath_wsl
venv_wsl/bin/python backend/scripts/build_news_brief_golden_set.py
venv_wsl/bin/python backend/scripts/build_news_brief_sft_dataset.py
venv_wsl/bin/python backend/scripts/build_news_brief_dpo_pairs.py
```
