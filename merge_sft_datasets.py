import argparse
import glob
import json
import os
from collections import Counter
from typing import List

from datasets import Dataset, concatenate_datasets, load_dataset

REQUIRED_KEYS = {
    "topic",
    "channel",
    "extracted_metrics",
    "attribution_analysis",
    "action_recommendation",
    "priority",
}


def is_valid_marketing_record(example: dict) -> bool:
    """Validates that each row has a non-null image and valid 6-key marketing JSON label."""
    if example.get("image") is None:
        return False
    raw_label = example.get("label", "")
    if not isinstance(raw_label, str) or not raw_label.strip():
        return False
    try:
        parsed = json.loads(raw_label)
        return isinstance(parsed, dict) and REQUIRED_KEYS.issubset(parsed.keys())
    except Exception:
        return False


def merge_directory_shards(
    shard_dirs: List[str],
    output_parquet: str,
    seed: int = 42,
) -> None:
    """Loads, validates, deduplicates, shuffles, and merges Parquet shards into one SFT file."""
    shard_files: List[str] = []
    for d in shard_dirs:
        if not os.path.isdir(d):
            print(f"[Warn] Directory not found, skipping: {d}")
            continue
        # Match per-source shards (exclude previously merged outputs)
        found = sorted(
            f
            for f in glob.glob(os.path.join(d, "*.parquet"))
            if not os.path.basename(f).endswith("_merged.parquet")
        )
        shard_files.extend(found)

    if not shard_files:
        raise FileNotFoundError(
            f"No source .parquet shards found in {shard_dirs}. "
            f"Run generate_sft_data_marketing.py first."
        )

    print("Found shards to merge:")
    loaded_datasets: List[Dataset] = []
    for path in shard_files:
        ds = load_dataset("parquet", data_files=path, split="train")
        print(f"  - {path}: {len(ds)} rows")
        loaded_datasets.append(ds)

    combined = concatenate_datasets(loaded_datasets)
    total_before = len(combined)

    # 1. Filter out malformed JSON or missing images
    cleaned = combined.filter(is_valid_marketing_record)
    dropped_invalid = total_before - len(cleaned)

    # 2. Deduplicate by exact label string to avoid duplicate synthetic samples
    seen_labels = set()
    keep_indices = []
    for idx, label in enumerate(cleaned["label"]):
        if label not in seen_labels:
            seen_labels.add(label)
            keep_indices.append(idx)

    deduped = cleaned.select(keep_indices).shuffle(seed=seed)
    dropped_dups = len(cleaned) - len(deduped)

    os.makedirs(os.path.dirname(output_parquet) or ".", exist_ok=True)
    deduped.to_parquet(output_parquet)

    print("\n================ Merge Summary ================")
    print(f"Total raw rows       : {total_before}")
    print(f"Dropped invalid JSON : {dropped_invalid}")
    print(f"Dropped duplicates   : {dropped_dups}")
    print(f"Final clean SFT rows : {len(deduped)}")
    if "source" in deduped.column_names:
        counts = Counter(deduped["source"])
        print("Source distribution  :", dict(counts))
    print(f"Saved output Parquet : {output_parquet}")
    print("===============================================\n")


def main():
    parser = argparse.ArgumentParser(
        description="Merge and clean test_data (300) and/or formal_data (1500) SFT datasets."
    )
    parser.add_argument(
        "--mode",
        type=str,
        choices=["test_data", "formal_data", "all"],
        default="test_data",
        help=(
            "'test_data': merge data/test_data -> data/sft_test_data.parquet; "
            "'formal_data': merge data/formal_data -> data/sft_formal_data.parquet; "
            "'all': merge both into data/sft_marketing_insights.parquet (up to 1800 rows)."
        ),
    )
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    if args.mode == "test_data":
        merge_directory_shards(["data/test_data"], "data/sft_test_data.parquet", seed=args.seed)
    elif args.mode == "formal_data":
        merge_directory_shards(["data/formal_data"], "data/sft_formal_data.parquet", seed=args.seed)
    else:
        merge_directory_shards(
            ["data/test_data", "data/formal_data"],
            "data/sft_marketing_insights.parquet",
            seed=args.seed,
        )


if __name__ == "__main__":
    main()