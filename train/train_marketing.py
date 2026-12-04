import os
import sys
from functools import partial
import torch
import wandb
from datasets import load_dataset
from peft import LoraConfig, get_peft_model
from transformers import Qwen2_5_VLForConditionalGeneration, AutoProcessor
from trl import SFTConfig, SFTTrainer

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils.utils import collate_func, clear_memory

MODEL_PATH = os.environ.get("QWEN_VL_MODEL_PATH", "models/qwen2.5vl")
DATA_PATH = os.environ.get("MARKETING_SFT_DATA", "data/sft_marketing_insights.parquet")
OUTPUT_PATH = os.environ.get("MARKETING_LORA_OUT", "results/marketpulse-qwen25vl-lora")


def format_marketing_sample(sample):
    """Formats a marketing chart-insight pair into Qwen2.5-VL ChatML multi-turn schema."""
    system_message = (
        "You are a Senior Growth Marketing Strategist and Performance Marketing Analyst. "
        "Analyze the marketing chart image, extract exact metrics with arithmetic equations, "
        "diagnose funnel/channel attribution, and return a quantified optimization plan in strict JSON."
    )

    user_content = []
    if sample.get("image") is not None:
        # Preserve native aspect ratio! Let AutoProcessor handle dynamic resolution (min/max_pixels)
        img = sample["image"].convert("RGB")
        user_content.append({"type": "image", "image": img})

    prompt_text = sample.get("text") or "Analyze this marketing report chart and return structured JSON."
    user_content.append({"type": "text", "text": prompt_text})

    target_json = sample.get("label") or ""
    if isinstance(target_json, list):
        target_json = target_json[0]

    return [
        {"role": "system", "content": [{"type": "text", "text": system_message}]},
        {"role": "user", "content": user_content},
        {"role": "assistant", "content": [{"type": "text", "text": target_json}]},
    ]


def main():
    dataset = load_dataset("parquet", data_files=DATA_PATH, split="train")
    train_val, _ = dataset.train_test_split(test_size=0.1, seed=42).values()
    train_raw, eval_raw = train_val.train_test_split(test_size=0.1, seed=42).values()

    train_dataset = [m for s in train_raw if (m := format_marketing_sample(s)) and m[2]["content"][0]["text"].strip()]
    eval_dataset = [m for s in eval_raw if (m := format_marketing_sample(s)) and m[2]["content"][0]["text"].strip()]

    clear_memory()

    model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
        MODEL_PATH,
        torch_dtype=torch.bfloat16,
    )
    processor = AutoProcessor.from_pretrained(
        MODEL_PATH,
        use_fast=False,
        min_pixels=256 * 28 * 28,
        max_pixels=1280 * 28 * 28,
    )
    collate_fn = partial(collate_func, processor=processor)

    # Expanded LoRA target modules (q/k/v/o) for stronger chart-to-JSON alignment
    peft_config = LoraConfig(
        r=8,
        lora_alpha=16,
        lora_dropout=0.05,
        bias="none",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
        task_type="CAUSAL_LM",
    )
    model = get_peft_model(model, peft_config)
    model.print_trainable_parameters()

    training_args = SFTConfig(
        output_dir=OUTPUT_PATH,
        num_train_epochs=3,
        per_device_train_batch_size=1,
        per_device_eval_batch_size=1,
        gradient_accumulation_steps=4,
        gradient_checkpointing=True,
        gradient_checkpointing_kwargs={"use_reentrant": False},
        optim="adamw_torch_fused",
        learning_rate=1.5e-4,
        lr_scheduler_type="cosine",
        warmup_ratio=0.05,
        logging_steps=10,
        eval_strategy="steps",
        eval_steps=50,
        save_strategy="steps",
        save_steps=50,
        bf16=True,
        dataset_text_field="",
        dataset_kwargs={"skip_prepare_dataset": True},
        max_length=1536,
        remove_unused_columns=False,
    )

    wandb.init(project="marketpulse-vl-sft", name="qwen25vl-7b-marketing-lora")

    trainer = SFTTrainer(
        model=model,
        args=training_args,
        train_dataset=train_dataset,
        eval_dataset=eval_dataset,
        data_collator=collate_fn,
        processing_class=processor.tokenizer,
    )

    trainer.train()
    trainer.save_model(OUTPUT_PATH)
    print(f"Marketing LoRA checkpoint saved to: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
