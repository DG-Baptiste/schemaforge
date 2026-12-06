"""Fetch one of the proposed public Hugging Face datasets to JSONL."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

DATASETS = {
    "conll2003": "conll2003",
    "pii": "ai4privacy/pii-masking-200k",
    "wikineural": "Babelscape/wikineural",
}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", choices=DATASETS)
    parser.add_argument("--split", default="train")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        from datasets import load_dataset
    except ImportError as exc:
        raise SystemExit("Install the optional dependency first: uv pip install datasets") from exc
    dataset = load_dataset(DATASETS[args.name], split=args.split)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as stream:
        for index, row in enumerate(dataset):
            stream.write(
                json.dumps(
                    {"id": index, "text": json.dumps(row, ensure_ascii=False)}, ensure_ascii=False
                )
                + "\n"
            )


if __name__ == "__main__":
    main()
