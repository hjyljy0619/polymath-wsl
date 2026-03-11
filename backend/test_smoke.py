from __future__ import annotations

"""
Polymath smoke test (수동 실행용)

목적:
- 대화/기억/창발/공식자료(datasets)/검증(Sentinel) 파이프라인이 끊기지 않는지 빠르게 확인

실행:
  cd backend
  python test_smoke.py
"""

from pathlib import Path


def main() -> None:
    from polymath.maestro import Maestro

    base_dir = Path(__file__).resolve().parent
    maestro = Maestro(project_root=base_dir)

    tests = [
        ("인사(짧게)", "안녕"),
        ("피드백(짧게)", "답변 너무 부자연스러워"),
        ("기억(이름 질문)", "내 이름 뭐야?"),
        ("창발(오늘 사건/아이디어)", "오늘 사건들로 창발적 아이디어 3개만 줘"),
        ("공식자료(datasets) 활용", "prices_US_top20.csv에는 어떤 데이터가 들어있어?"),
    ]

    print("=== Polymath Smoke Test ===")
    print(maestro.get_status())
    print()

    for title, q in tests:
        print(f"\n--- {title} ---")
        print("Q:", q)
        a = maestro.process(q)
        print("A:", a[:1200])


if __name__ == "__main__":
    main()

