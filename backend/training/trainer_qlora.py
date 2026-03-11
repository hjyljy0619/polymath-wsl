from __future__ import annotations
import os
from dataclasses import dataclass
from pathlib import Path

@dataclass
class TrainCfg:
    base_model: str = os.getenv("LEARNER_BASE_MODEL", "Qwen/Qwen2.5-Coder-14B-Instruct")
    dataset_path: str = os.getenv("LEARNER_DATASET", "training/datasets/learner_train.jsonl")
    out_dir: str = os.getenv("LEARNER_OUT", "training/adapters/learner_latest")
    max_steps: int = int(os.getenv("LEARNER_MAX_STEPS", "120"))
    lr: float = float(os.getenv("LEARNER_LR", "2e-4"))
    batch_size: int = int(os.getenv("LEARNER_BATCH", "1"))
    grad_accum: int = int(os.getenv("LEARNER_ACCUM", "8"))
    seq_len: int = int(os.getenv("LEARNER_SEQ", "2048"))

def main():
    cfg = TrainCfg()
    Path(cfg.out_dir).mkdir(parents=True, exist_ok=True)

    from datasets import load_dataset
    from transformers import AutoTokenizer, AutoModelForCausalLM, TrainingArguments, Trainer
    from peft import LoraConfig, get_peft_model
    import torch

    ds = load_dataset("json", data_files=cfg.dataset_path, split="train")

    tok = AutoTokenizer.from_pretrained(cfg.base_model, use_fast=True)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token

    def format_ex(x):
        # instruction-tuning style
        inst = x.get("instruction","").strip()
        inp = x.get("input","").strip()
        out = x.get("output","").strip()
        text = f"[INSTRUCTION]\n{inst}\n"
        if inp:
            text += f"[INPUT]\n{inp}\n"
        text += f"[OUTPUT]\n{out}\n"
        return {"text": text}

    ds = ds.map(format_ex, remove_columns=ds.column_names)

    def tokenize(batch):
        t = tok(batch["text"], truncation=True, max_length=cfg.seq_len, padding="max_length")
        t["labels"] = t["input_ids"].copy()
        return t

    ds = ds.map(tokenize, batched=True, remove_columns=["text"])

    model = AutoModelForCausalLM.from_pretrained(
        cfg.base_model,
        torch_dtype=torch.float16,
        device_map="auto"
    )

    # LoRA
    lora = LoraConfig(
        r=16, lora_alpha=32, lora_dropout=0.05,
        target_modules=["q_proj","k_proj","v_proj","o_proj","gate_proj","up_proj","down_proj"],
        task_type="CAUSAL_LM"
    )
    model = get_peft_model(model, lora)

    args = TrainingArguments(
        output_dir=cfg.out_dir,
        per_device_train_batch_size=cfg.batch_size,
        gradient_accumulation_steps=cfg.grad_accum,
        learning_rate=cfg.lr,
        max_steps=cfg.max_steps,
        fp16=True,
        logging_steps=10,
        save_steps=50,
        save_total_limit=2,
        report_to="none"
    )

    trainer = Trainer(model=model, args=args, train_dataset=ds)
    trainer.train()

    model.save_pretrained(cfg.out_dir)
    tok.save_pretrained(cfg.out_dir)
    print(f"[OK] adapter saved -> {cfg.out_dir}")
    print("Next: (1) merge adapter into base, (2) export to GGUF, (3) load in LM Studio as Learner model.")

if __name__ == "__main__":
    main()
