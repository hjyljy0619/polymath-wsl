from __future__ import annotations

import argparse
import os
from dataclasses import dataclass
from pathlib import Path

from news_brief_lora_common import prepare_hf_runtime_env, resolve_base_model, resolve_local_files_only


@dataclass
class SFTConfig:
    base_model: str = os.getenv("NEWS_BRIEF_SFT_BASE_MODEL", "").strip()
    dataset_path: str = os.getenv(
        "NEWS_BRIEF_SFT_DATASET",
        "/home/hjyljy0619/polymath_wsl/backend/training/datasets/news_brief_sft_train.jsonl",
    )
    output_dir: str = os.getenv(
        "NEWS_BRIEF_SFT_OUTPUT",
        "/home/hjyljy0619/polymath_wsl/backend/training/adapters/news_brief_sft_lora",
    )
    max_steps: int = int(os.getenv("NEWS_BRIEF_SFT_MAX_STEPS", "300"))
    learning_rate: float = float(os.getenv("NEWS_BRIEF_SFT_LR", "1.5e-4"))
    batch_size: int = int(os.getenv("NEWS_BRIEF_SFT_BATCH", "1"))
    grad_accum: int = int(os.getenv("NEWS_BRIEF_SFT_ACCUM", "8"))
    seq_len: int = int(os.getenv("NEWS_BRIEF_SFT_SEQ_LEN", "2048"))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    cli = parser.parse_args()

    cfg = SFTConfig()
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
        from peft import LoraConfig, get_peft_model
        from transformers import AutoModelForCausalLM, AutoTokenizer, Trainer, TrainingArguments
    except Exception as exc:
        raise RuntimeError(
            "Missing ML dependencies. Install `datasets transformers peft torch` before running SFT."
        ) from exc

    ds = load_dataset("json", data_files=cfg.dataset_path, split="train")
    tokenizer = AutoTokenizer.from_pretrained(cfg.base_model, use_fast=True, local_files_only=local_files_only)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    def _format_row(row):
        inst = str(row.get("instruction") or "").strip()
        inp = str(row.get("input") or "").strip()
        out = str(row.get("output") or "").strip()
        text = f"[INSTRUCTION]\n{inst}\n"
        if inp:
            text += f"[INPUT]\n{inp}\n"
        text += f"[OUTPUT]\n{out}\n"
        return {"text": text}

    ds = ds.map(_format_row, remove_columns=ds.column_names)

    def _tokenize(batch):
        tok = tokenizer(batch["text"], truncation=True, max_length=cfg.seq_len, padding="max_length")
        tok["labels"] = tok["input_ids"].copy()
        return tok

    ds = ds.map(_tokenize, batched=True, remove_columns=["text"])
    use_cuda = bool(torch.cuda.is_available())
    model = AutoModelForCausalLM.from_pretrained(
        cfg.base_model,
        device_map="auto" if use_cuda else None,
        local_files_only=local_files_only,
    )
    lora_cfg = LoraConfig(
        r=16,
        lora_alpha=32,
        lora_dropout=0.05,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
        task_type="CAUSAL_LM",
    )
    model = get_peft_model(model, lora_cfg)

    train_args = TrainingArguments(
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
    )
    trainer = Trainer(model=model, args=train_args, train_dataset=ds)
    trainer.train()
    model.save_pretrained(cfg.output_dir)
    tokenizer.save_pretrained(cfg.output_dir)
    print(f"[OK] news brief SFT adapter saved -> {cfg.output_dir}")


if __name__ == "__main__":
    main()
