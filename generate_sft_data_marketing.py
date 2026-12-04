import argparse
import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
import io
import json
import os
import re
import time
from typing import Any, Dict, List, Optional, Tuple

from datasets import Dataset, Features, Image as ImageFeature, Value, concatenate_datasets, load_dataset
from openai import OpenAI
from PIL import Image
from tqdm import tqdm

# ==============================================================================
# Alibaba Cloud Bailian (DashScope) OpenAI-Compatible API Configuration
# Multi-threaded concurrent synthesis + Strict Marketing Domain Filter + JSON Mode
# Zero local GPU VRAM required!
# ==============================================================================
DASHSCOPE_BASE_URL = os.environ.get(
    "DASHSCOPE_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1"
)
DASHSCOPE_API_KEY = os.environ.get("DASHSCOPE_API_KEY", "")

TEACHER_MODEL = os.environ.get("TEACHER_MODEL", "qwen3-vl-plus")

REFINE_BASE_URL = os.environ.get("REFINE_BASE_URL", DASHSCOPE_BASE_URL)
REFINE_API_KEY = os.environ.get("REFINE_API_KEY", DASHSCOPE_API_KEY)
REFINE_MODEL = os.environ.get("REFINE_MODEL", "deepseek-v4.1-flash")

MAX_RETRIES = 3

# Whole-word regex patterns for genuine commercial, retail, brand, and marketing charts
MARKETING_POSITIVE_PATTERN = re.compile(
    r"\b("
    r"marketing|advertising|advertiser|ad spend|ad revenue|ads|campaign|"
    r"e-commerce|ecommerce|retail|retailer|sales|revenue|profit|margin|"
    r"brand|brands|consumer|consumers|customer|customers|buyer|buyers|shopper|shopping|"
    r"market share|market size|market value|store|stores|supermarket|"
    r"social media|web traffic|conversion|ctr|cpc|cpa|roas|roi|cac|ltv|"
    r"subscriber|subscribers|subscription|streaming|app store|smartphone sales|"
    r"amazon|walmart|apple|samsung|netflix|spotify|youtube|instagram|facebook|"
    r"tiktok|twitter|google|alibaba|nike|adidas|starbucks|coca-cola|mcdonald"
    r")\b",
    re.IGNORECASE,
)

# Explicit blacklist to reject public policy, politics, health, religion, and demographics
NON_MARKETING_BLACKLIST_PATTERN = re.compile(
    r"\b("
    r"voter|voting|election|democrat|republican|senate|congress|parliament|president|"
    r"policy|government|political|politics|civic|catholic|muslim|christian|religion|pope|"
    r"mortality|death|deaths|injury|injuries|road traffic|accident|disease|cancer|covid|"
    r"vaccine|hospital|health|suicide|crime|homicide|prison|military|war|refugee|"
    r"abortion|gun|climate|emissions|carbon|co2|pollution|poverty|unemployment|"
    r"literacy|school|university|fertility|life expectancy|birth rate|immigration"
    r")\b",
    re.IGNORECASE,
)

# Preset multi-source dataset recipes: (hf_repo, short_name, sample_count, offset)
PRESETS: Dict[str, List[Tuple[str, str, int, int]]] = {
    "test_data": [
        ("HuggingFaceM4/ChartQA", "chartqa", 150, 0),
        ("Ahren09/InfoVQA", "infovqa", 150, 0),
    ],
    "formal_data": [
        ("HuggingFaceM4/ChartQA", "chartqa", 600, 150),
        ("Ahren09/InfoVQA", "infovqa", 500, 150),
        ("HuggingFaceM4/DocumentVQA", "docvqa", 400, 0),
    ],
}

MARKETING_INSTRUCTION = (
    "You are a Senior Growth Marketing Strategist and Performance Marketing Analyst. "
    "Analyze this business chart or report image and output ONLY valid JSON (no markdown fences) "
    "with keys: topic, channel, extracted_metrics (include explicit numeric equations for "
    "ROAS/ROI/CTR/CVR/YoY), attribution_analysis, action_recommendation (quantified), "
    "and priority ('P0_URGENT' | 'P1_HIGH' | 'P2_MEDIUM')."
)

SFT_FEATURES = Features(
    {
        "image": ImageFeature(),
        "text": Value("string"),
        "label": Value("string"),
        "source": Value("string"),
    }
)


def build_client(base_url: str, api_key: str, role_name: str) -> OpenAI:
    if not api_key:
        raise RuntimeError(
            f"Missing API key for {role_name}. Please export DASHSCOPE_API_KEY "
            f"(or REFINE_API_KEY) before running this script."
        )
    return OpenAI(base_url=base_url, api_key=api_key, timeout=90.0)


def pil_to_base64_data_url(image: Image.Image, max_side: int = 1024) -> str:
    """Converts a PIL Image to an RGB JPEG base64 data URL for DashScope Vision API."""
    img = image.convert("RGB")
    w, h = img.size
    if max(w, h) > max_side:
        scale = max_side / float(max(w, h))
        img = img.resize((int(w * scale), int(h * scale)), Image.Resampling.LANCZOS)

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
    return f"data:image/jpeg;base64,{b64}"


def parse_json_robust(raw_text: str) -> Dict[str, Any]:
    """Extracts and parses JSON even if wrapped in markdown fences or containing control chars."""
    text = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL | re.IGNORECASE)
    if fence_match:
        text = fence_match.group(1).strip()

    try:
        return json.loads(text)
    except Exception:
        cleaned = re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", text)
        try:
            return json.loads(cleaned, strict=False)
        except Exception:
            obj_match = re.search(r"\{.*\}", cleaned, re.DOTALL)
            if obj_match:
                return json.loads(obj_match.group(0), strict=False)
            raise ValueError(f"Failed to parse JSON: {text[:160]}")


def _is_marketing_domain(example: Dict[str, Any]) -> bool:
    """Strict whole-word positive match AND negative blacklist rejection."""
    text_blob = " ".join(
        str(example.get(k) or "") for k in ("query", "question", "text", "title", "image_url")
    )
    if not text_blob.strip():
        return False
    if NON_MARKETING_BLACKLIST_PATTERN.search(text_blob):
        return False
    return bool(MARKETING_POSITIVE_PATTERN.search(text_blob))


def _create_with_json_mode(client: OpenAI, **kwargs) -> Any:
    """Calls chat.completions.create with strict JSON mode, falling back if unsupported."""
    try:
        return client.chat.completions.create(
            response_format={"type": "json_object"},
            **kwargs,
        )
    except Exception as e:
        if "response_format" in str(e).lower():
            return client.chat.completions.create(**kwargs)
        raise


def generate_teacher_draft(
    client: OpenAI, image: Image.Image, instruction: str
) -> Optional[Dict[str, Any]]:
    """Calls Bailian Vision API with base64 image and JSON Mode to generate initial draft."""
    data_url = pil_to_base64_data_url(image)

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = _create_with_json_mode(
                client,
                model=TEACHER_MODEL,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "image_url", "image_url": {"url": data_url}},
                            {"type": "text", "text": instruction},
                        ],
                    }
                ],
                temperature=0.2,
                max_tokens=1536,
            )
            content = resp.choices[0].message.content or ""
            return parse_json_robust(content)
        except Exception as e:
            if attempt == MAX_RETRIES:
                print(f"[Teacher API failed] {e}")
            time.sleep(1.2 * attempt)
    return None


def refine_with_deepseek(
    client: OpenAI, draft_json: Dict[str, Any]
) -> Dict[str, Any]:
    """Audits and rewrites the marketing JSON draft using DeepSeek with strict JSON Mode."""
    audit_prompt = f"""
    You are a Chief Marketing Officer (CMO) and Growth Analytics Director auditing a synthetic
    training sample for a multimodal marketing analytics model.

    Review and refine the draft JSON below so it meets strict production standards:
    1. 'extracted_metrics' MUST include exact numbers and at least one mathematically valid
       arithmetic equation (e.g., ROAS = Revenue / Spend, CTR = Clicks / Impressions, YoY growth).
    2. 'attribution_analysis' MUST diagnose root causes (funnel drop-off, CPA inflation,
       channel mix shift, or creative fatigue) rather than restating numbers.
    3. 'action_recommendation' MUST provide concrete quantified actions (e.g., exact budget
       reallocation %, target CPA threshold, or A/B test metric).
    4. Preserve the exact JSON keys: topic, channel, extracted_metrics, attribution_analysis,
       action_recommendation, priority.
    5. Return ONLY valid JSON with no markdown code fences.

    Draft JSON:
    {json.dumps(draft_json, ensure_ascii=False)}
    """

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = _create_with_json_mode(
                client,
                model=REFINE_MODEL,
                messages=[{"role": "user", "content": audit_prompt}],
                temperature=0.1,
                max_tokens=4096,
            )
            content = resp.choices[0].message.content or ""
            return parse_json_robust(content)
        except Exception as e:
            if attempt == MAX_RETRIES:
                print(f"[Audit API fallback to draft] {e}")
            time.sleep(1.2 * attempt)

    return draft_json


def process_one_item(
    teacher_client: OpenAI,
    refine_client: OpenAI,
    image: Image.Image,
    short_name: str,
) -> Optional[Dict[str, Any]]:
    draft = generate_teacher_draft(teacher_client, image, MARKETING_INSTRUCTION)
    if not draft:
        return None
    refined = refine_with_deepseek(refine_client, draft)
    return {
        "image": image.convert("RGB"),
        "text": MARKETING_INSTRUCTION,
        "label": json.dumps(refined, ensure_ascii=False),
        "source": short_name,
    }


def synthesize_single_source(
    teacher_client: OpenAI,
    refine_client: OpenAI,
    hf_repo: str,
    short_name: str,
    num_samples: int,
    offset: int,
    output_parquet: str,
    workers: int = 8,
    use_domain_filter: bool = True,
) -> Optional[str]:
    """Synthesizes a single dataset shard concurrently and writes it to Parquet."""
    if os.path.exists(output_parquet):
        print(f"[Skip] Shard already exists: {output_parquet}")
        return output_parquet

    os.makedirs(os.path.dirname(output_parquet) or ".", exist_ok=True)
    print(f"\n>>> Loading {hf_repo} (offset={offset}, count={num_samples}, workers={workers}) ...")
    ds = load_dataset(hf_repo, split="train")
    raw_len = len(ds)

    if use_domain_filter:
        filtered = ds.filter(_is_marketing_domain)
        print(
            f"[Strict Domain Filter] {hf_repo}: kept {len(filtered)} / {raw_len} "
            f"pure business & marketing charts ({100.0 * len(filtered) / max(1, raw_len):.1f}%)"
        )
        ds = filtered

    if len(ds) == 0:
        print(f"[Warn] 0 rows left after filtering {hf_repo}.")
        return None

    start_idx = min(offset, max(0, len(ds) - num_samples))
    end_idx = min(start_idx + num_samples, len(ds))
    subset = ds.select(range(start_idx, end_idx))

    images: List[Image.Image] = []
    for item in subset:
        img = item.get("image") or item.get("page")
        if img is not None:
            images.append(img)

    records: List[Dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = [
            executor.submit(process_one_item, teacher_client, refine_client, img, short_name)
            for img in images
        ]
        for fut in tqdm(as_completed(futures), total=len(futures), desc=f"Synthesizing {short_name}"):
            rec = fut.result()
            if rec is not None:
                records.append(rec)

    if not records:
        print(f"[Warn] No valid samples synthesized for {hf_repo}.")
        return None

    out_ds = Dataset.from_list(records, features=SFT_FEATURES)
    out_ds.to_parquet(output_parquet)
    print(f"[Saved] {len(records)} samples -> {output_parquet}")
    return output_parquet


def run_preset(
    preset_name: str,
    workers: int = 8,
    auto_merge: bool = True,
    use_domain_filter: bool = True,
) -> None:
    """Runs either 'test_data' (300 samples) or 'formal_data' (1500 samples) synthesis."""
    teacher_client = build_client(DASHSCOPE_BASE_URL, DASHSCOPE_API_KEY, "Bailian Teacher VLM")
    refine_client = build_client(REFINE_BASE_URL, REFINE_API_KEY, f"Auditor ({REFINE_MODEL})")

    print(f"=== Running Preset: {preset_name} (workers={workers}, domain_filter={use_domain_filter}) ===")
    print(f"Teacher VLM : {TEACHER_MODEL} @ {DASHSCOPE_BASE_URL}")
    print(f"Auditor LLM : {REFINE_MODEL} @ {REFINE_BASE_URL}")

    out_dir = os.path.join("data", preset_name)
    os.makedirs(out_dir, exist_ok=True)

    shard_paths: List[str] = []
    for hf_repo, short_name, count, offset in PRESETS[preset_name]:
        shard_file = os.path.join(out_dir, f"sft_{short_name}_{count}.parquet")
        saved = synthesize_single_source(
            teacher_client=teacher_client,
            refine_client=refine_client,
            hf_repo=hf_repo,
            short_name=short_name,
            num_samples=count,
            offset=offset,
            output_parquet=shard_file,
            workers=workers,
            use_domain_filter=use_domain_filter,
        )
        if saved:
            shard_paths.append(saved)

    if auto_merge and shard_paths:
        merged_out = os.path.join(out_dir, f"{preset_name}_merged.parquet")
        datasets_list = [load_dataset("parquet", data_files=p, split="train") for p in shard_paths]
        merged = concatenate_datasets(datasets_list).shuffle(seed=42)
        merged.to_parquet(merged_out)
        print(f"\n[Done] Merged {len(merged)} samples -> {merged_out}")


def main():
    parser = argparse.ArgumentParser(
        description="Concurrently synthesize strictly domain-filtered marketing SFT datasets via Bailian + DeepSeek APIs."
    )
    parser.add_argument(
        "--preset",
        type=str,
        choices=["test_data", "formal_data"],
        default="test_data",
        help="Preset recipe: 'test_data' (300 samples) or 'formal_data' (1500 samples).",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=8,
        help="Number of concurrent API worker threads (default: 8).",
    )
    parser.add_argument(
        "--no_merge",
        action="store_true",
        help="Only generate per-source shards without auto-merging.",
    )
    parser.add_argument(
        "--no_domain_filter",
        action="store_true",
        help="Disable business/marketing keyword filtering.",
    )
    args = parser.parse_args()
    run_preset(
        args.preset,
        workers=args.workers,
        auto_merge=not args.no_merge,
        use_domain_filter=not args.no_domain_filter,
    )


if __name__ == "__main__":
    main()