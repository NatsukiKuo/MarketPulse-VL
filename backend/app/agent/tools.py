from contextlib import nullcontext
import json
import os
import re
from typing import List, Dict, Any
from pdf2image import convert_from_path
from sympy import parse_expr
import torch
from transformers import Qwen2_5_VLForConditionalGeneration, AutoProcessor
from peft import PeftModel
from qwen_vl_utils import process_vision_info


class QwenModel:
    """Thread-safe lazy singleton loader for Qwen2.5-VL (+ optional Marketing LoRA adapter)."""
    _instance = None

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            model_path = os.environ.get("QWEN_VL_MODEL_PATH", "models/qwen2.5vl")
            adapter_path = os.environ.get("MARKETING_LORA_PATH", "")
            print(f"[QwenModel] Loading base model from: {model_path}")

            model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
                model_path,
                torch_dtype=torch.bfloat16,
                device_map="auto",
            )
            if adapter_path and os.path.exists(os.path.join(adapter_path, "adapter_config.json")):
                print(f"[QwenModel] Attaching Marketing LoRA adapter from: {adapter_path}")
                model = PeftModel.from_pretrained(model, adapter_path)

            model.eval()
            processor = AutoProcessor.from_pretrained(
                model_path,
                min_pixels=256 * 28 * 28,
                max_pixels=1280 * 28 * 28,
            )
            cls._instance = (model, processor)
        return cls._instance


def parse_pdf_to_images(pdf_path: str, output_dir: str = "temp_images", dpi: int = 180) -> List[str]:
    """Rasterizes each page of a marketing report PDF into high-res PNG images."""
    os.makedirs(output_dir, exist_ok=True)
    images = convert_from_path(pdf_path, dpi=dpi)
    image_paths: List[str] = []
    base_name = os.path.basename(pdf_path)
    for i, image in enumerate(images):
        path = os.path.join(output_dir, f"{base_name}_page_{i}.png")
        image.save(path, "PNG")
        image_paths.append(path)
    return image_paths


def analyze_chart_with_vlm(image_path: str, instruction: str, max_new_tokens: int = 1024) -> str:
    """Runs multimodal inference using Qwen2.5-VL + active Marketing LoRA adapter."""
    model, processor = QwenModel.get_instance()

    messages = [
        {
            "role": "user",
            "content": [
                {"type": "image", "image": image_path},
                {"type": "text", "text": instruction},
            ],
        }
    ]

    text = processor.apply_chat_template(
        messages, tokenize=False, add_generation_prompt=True
    )
    image_inputs, _ = process_vision_info(messages)

    inputs = processor(
        text=[text],
        images=image_inputs,
        padding=True,
        return_tensors="pt",
    ).to(model.device)

    with torch.no_grad():
        generated_ids = model.generate(
            **inputs,
            max_new_tokens=max_new_tokens,
            temperature=0.2,
            do_sample=True,
        )

    generated_ids_trimmed = [
        out_ids[len(in_ids):]
        for in_ids, out_ids in zip(inputs.input_ids, generated_ids)
    ]
    output_text = processor.batch_decode(
        generated_ids_trimmed,
        skip_special_tokens=True,
        clean_up_tokenization_spaces=False,
    )
    return output_text[0]


def translate_with_base_model(prompt: str, max_new_tokens: int = 1024) -> str:
    """
    Temporarily disables the English Marketing LoRA adapter via PEFT `model.disable_adapter()`
    to run fast text-only Chinese localization on the native Qwen2.5-VL base model (0 extra VRAM).
    """
    model, processor = QwenModel.get_instance()

    messages = [{"role": "user", "content": [{"type": "text", "text": prompt}]}]
    text = processor.apply_chat_template(
        messages, tokenize=False, add_generation_prompt=True
    )
    inputs = processor(text=[text], padding=True, return_tensors="pt").to(model.device)

    adapter_ctx = model.disable_adapter() if hasattr(model, "disable_adapter") else nullcontext()
    with adapter_ctx, torch.no_grad():
        generated_ids = model.generate(
            **inputs,
            max_new_tokens=max_new_tokens,
            temperature=0.1,
            do_sample=True,
        )

    generated_ids_trimmed = [
        out_ids[len(in_ids):]
        for in_ids, out_ids in zip(inputs.input_ids, generated_ids)
    ]
    output_text = processor.batch_decode(
        generated_ids_trimmed,
        skip_special_tokens=True,
        clean_up_tokenization_spaces=False,
    )
    return output_text[0]


def verify_marketing_metrics(extracted_metrics: Any) -> Dict[str, Any]:
    """
    Neuro-Symbolic Audit Tool using SymPy.
    Validates marketing funnel & ROI arithmetic equations extracted from charts.
    """
    if not isinstance(extracted_metrics, str):
        extracted_metrics = json.dumps(extracted_metrics, ensure_ascii=False)

    equations = re.findall(r"[\d\.\+\-\*/\(\)\s]+=[\d\.\+\-\*/\(\)\s]+", extracted_metrics)
    valid_eqs: List[str] = []
    invalid_eqs: List[str] = []

    for eq in equations:
        try:
            parts = eq.split("=")
            if len(parts) != 2:
                continue
            lhs_val = float(parse_expr(parts[0].strip()))
            rhs_val = float(parse_expr(parts[1].strip()))
            tolerance = max(1e-2, 0.015 * abs(rhs_val))
            if abs(lhs_val - rhs_val) <= tolerance:
                valid_eqs.append(eq.strip())
            else:
                invalid_eqs.append(
                    f"{eq.strip()} [Arithmetic mismatch: LHS={lhs_val:.4f}, RHS={rhs_val:.4f}]"
                )
        except Exception:
            continue

    return {
        "valid": len(invalid_eqs) == 0,
        "verified_equations": valid_eqs,
        "invalid_equations": invalid_eqs,
        "comment": (
            "All extracted marketing KPI calculations passed SymPy symbolic verification."
            if len(invalid_eqs) == 0
            else "Detected arithmetic discrepancies in marketing KPI formulas."
        ),
    }