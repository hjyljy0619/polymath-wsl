from __future__ import annotations

import os
from pathlib import Path
from typing import Optional


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _as_path_if_exists(value: str) -> Optional[Path]:
    raw = str(value or "").strip()
    if not raw:
        return None
    expanded = Path(raw).expanduser()
    if expanded.exists():
        return expanded.resolve()
    if not expanded.is_absolute():
        rel = (_repo_root() / expanded).resolve()
        if rel.exists():
            return rel
    return None


def _is_checkpoint_dir(path: Path) -> bool:
    if not path.exists() or not path.is_dir():
        return False
    config_ok = (path / "config.json").exists()
    tokenizer_ok = any(
        (path / name).exists()
        for name in (
            "tokenizer.json",
            "tokenizer.model",
            "tokenizer_config.json",
            "vocab.json",
        )
    )
    weight_ok = any(path.glob("*.safetensors")) or any(path.glob("pytorch_model*.bin"))
    return bool(config_ok and tokenizer_ok and weight_ok)


def resolve_base_model(*candidates: str) -> str:
    values = [str(v or "").strip() for v in candidates if str(v or "").strip()]
    local_candidates = [
        os.getenv("NEWS_BRIEF_LORA_BASE_MODEL", "").strip(),
        os.getenv("NEWS_BRIEF_LORA_LOCAL_BASE_MODEL_PATH", "").strip(),
        "models/Learner-14B-Base",
        "/mnt/c/Polymath/models/Learner-14B-Base",
        "/mnt/c/polymath/models/Learner-14B-Base",
    ]
    values.extend([v for v in local_candidates if v])

    seen = set()
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        as_path = _as_path_if_exists(value)
        if as_path and _is_checkpoint_dir(as_path):
            return str(as_path)
        if (value.startswith("/") or value.startswith(".") or value.startswith("~")) and not as_path:
            raise FileNotFoundError(f"Base model path not found: {value}")
        if "/" in value and not as_path:
            # likely a remote model id such as "Qwen/Qwen2.5-14B-Instruct"
            return value
    return "Qwen/Qwen2.5-14B-Instruct"


def prepare_hf_runtime_env() -> str:
    base = os.getenv("NEWS_BRIEF_LORA_HF_HOME", "backend/data/cache/hf").strip() or "backend/data/cache/hf"
    path = Path(base).expanduser()
    if not path.is_absolute():
        path = (_repo_root() / path).resolve()
    (path / "hub").mkdir(parents=True, exist_ok=True)
    (path / "datasets").mkdir(parents=True, exist_ok=True)
    (path / "transformers").mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("HF_HOME", str(path))
    os.environ.setdefault("HUGGINGFACE_HUB_CACHE", str(path / "hub"))
    os.environ.setdefault("HF_DATASETS_CACHE", str(path / "datasets"))
    os.environ.setdefault("TRANSFORMERS_CACHE", str(path / "transformers"))
    return str(path)


def resolve_local_files_only(base_model: str) -> bool:
    env_value = os.getenv("NEWS_BRIEF_LORA_LOCAL_FILES_ONLY", "1").strip().lower()
    if env_value in {"0", "false", "off", "no"}:
        return False
    return _as_path_if_exists(base_model) is not None
