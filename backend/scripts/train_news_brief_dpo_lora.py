from __future__ import annotations

import argparse
import os
from dataclasses import dataclass
from pathlib import Path

from news_brief_lora_common import prepare_hf_runtime_env, resolve_base_model, resolve_local_files_only


@dataclass
class DPOConfig:
    base_model: str = os.getenv("NEWS_BRIEF_DPO_BASE_MODEL", "").strip()
    dataset_path: str = os.getenv(
        "NEWS_BRIEF_DPO_DATASET",
        "/home/hjyljy0619/polymath_wsl/backend/training/datasets/news_brief_dpo_pairs.jsonl",
    )
    output_dir: str = os.getenv(
        "NEWS_BRIEF_DPO_OUTPUT",
        "/home/hjyljy0619/polymath_wsl/backend/training/adapters/news_brief_dpo_lora",
    )
    max_steps: int = int(os.getenv("NEWS_BRIEF_DPO_MAX_STEPS", "200"))
    learning_rate: float = float(os.getenv("NEWS_BRIEF_DPO_LR", "8e-5"))
    batch_size: int = int(os.getenv("NEWS_BRIEF_DPO_BATCH", "1"))
    grad_accum: int = int(os.getenv("NEWS_BRIEF_DPO_ACCUM", "8"))
    max_length: int = int(os.getenv("NEWS_BRIEF_DPO_MAX_LEN", "2048"))
    max_prompt_length: int = int(os.getenv("NEWS_BRIEF_DPO_PROMPT_MAX_LEN", "512"))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    cli = parser.parse_args()

    cfg = DPOConfig()
    cfg.base_model = resolve_base_model(cfg.base_model)
    hf_home = prepare_hf_runtime_env()
    local_files_only = resolve_local_files_only(cfg.base_model)
    Path(cfg.output_dir).mkdir(parents=True, exist_ok=True)
    print(
        f"[CONFIG] base_model={cfg.base_model} local_files_only={int(local_files_only)} hf_home={hf_home}",
        flush=True,
    )
    if cli.dry_run:
        print("[OK] dry-run complete (no training executed)", flush=True)
        return

    try:
        import torch
        from datasets import load_dataset
        from peft import LoraConfig
        from transformers import AutoModelForCausalLM, AutoTokenizer
        from trl import DPOConfig as TRLDPOConfig, DPOTrainer
    except Exception as exc:
        raise RuntimeError(
            "Missing ML dependencies. Install `datasets transformers peft trl torch` before running DPO."
        ) from exc

    ds = load_dataset("json", data_files=cfg.dataset_path, split="train")
    tokenizer = AutoTokenizer.from_pretrained(cfg.base_model, use_fast=True, local_files_only=local_files_only)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    use_cuda = bool(torch.cuda.is_available())
    model = AutoModelForCausalLM.from_pretrained(
        cfg.base_model,
        device_map="auto" if use_cuda else None,
        local_files_only=local_files_only,
    )
    ref_model = AutoModelForCausalLM.from_pretrained(
        cfg.base_model,
        device_map="auto" if use_cuda else None,
        local_files_only=local_files_only,
    )
    peft_cfg = LoraConfig(
        r=16,
        lora_alpha=32,
        lora_dropout=0.05,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
        task_type="CAUSAL_LM",
    )
    args = TRLDPOConfig(
        output_dir=cfg.output_dir,
        per_device_train_batch_size=cfg.batch_size,
        gradient_accumulation_steps=cfg.grad_accum,
        learning_rate=cfg.learning_rate,
        max_steps=cfg.max_steps,
        logging_steps=10,
        save_steps=100,
        save_total_limit=2,
        report_to="none",
        fp16=use_cuda,
        max_length=cfg.max_length,
        max_prompt_length=cfg.max_prompt_length,
    )
    trainer = DPOTrainer(
        model=model,
        ref_model=ref_model,
        args=args,
        train_dataset=ds,
        processing_class=tokenizer,
        peft_config=peft_cfg,
    )
    trainer.train()
    trainer.model.save_pretrained(cfg.output_dir)
    tokenizer.save_pretrained(cfg.output_dir)
    print(f"[OK] news brief DPO adapter saved -> {cfg.output_dir}")


if __name__ == "__main__":
    main()
