from __future__ import annotations
import json
from pathlib import Path

RUNS_DIR = Path("data")
OUT_DIR = Path("training") / "datasets"
OUT_DIR.mkdir(parents=True, exist_ok=True)

def main():
    # VaultLite runs table에 저장된 JSON만으로도 만들 수 있지만,
    # 여기서는 data 폴더에서 json이 있다면 같이 포함 가능하도록 확장해 둠.
    samples = []

    # (선택) data/*.json 수집
    for p in RUNS_DIR.glob("**/*.json"):
        try:
            j = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(j, dict) and j.get("status") == "pass" and j.get("ideas"):
            # Learner 학습용: "구조 강제 + 좋은 결과"를 instruction/output으로 만든다
            instruction = "Generate emergent invest ideas with required schema. Return JSON only."
            output = json.dumps({"ideas": j.get("ideas", [])}, ensure_ascii=False)
            samples.append({"instruction": instruction, "input": "", "output": output, "meta": {"src": str(p)}})

    out_path = OUT_DIR / "learner_train.jsonl"
    with out_path.open("w", encoding="utf-8") as f:
        for s in samples:
            f.write(json.dumps(s, ensure_ascii=False) + "\n")

    print(f"[OK] wrote {len(samples)} samples -> {out_path}")

if __name__ == "__main__":
    main()
