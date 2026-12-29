"""Blind reference labels: Claude Sonnet reads each complaint with data/CODEBOOK.md.

The labeller sees the narrative, product and company. It never sees the customer's issue
category, the category label, or any system's answer. Usage: label_cases.py dev|final
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.llm import read_json, run_all

MODEL = "claude-sonnet-5-6"
LABELS = {"1005.11", "1026.13", "1002.9", "1006.38", "1022.43", "1024.35", "none"}


def main(split: str) -> None:
    cases = json.loads((ROOT / f"data/{split}_cases.json").read_text())
    codebook = (ROOT / "data/CODEBOOK.md").read_text()
    jobs = [(case["id"], codebook, f"PRODUCT: {case['product']}\nCOMPANY: {case['company']}\nNARRATIVE: {case['narrative'][:6000]}")
            for case in cases]
    replies = run_all(jobs, MODEL, ROOT / f"data/cache/labels_{split}.jsonl")
    labels = {}
    for case_id, reply in replies.items():
        answer = read_json(reply["raw"])
        if answer["label"] not in LABELS:
            raise ValueError(f"{case_id}: {answer['label']}")
        labels[case_id] = {key: answer[key] for key in ("label", "account_stated", "close_call", "why")}
    (ROOT / f"data/{split}_labels.json").write_text(json.dumps(labels, indent=1, ensure_ascii=False) + "\n")
    print(split, len(labels), f"${sum(reply['cost_usd'] for reply in replies.values()):.2f}")


if __name__ == "__main__":
    main(sys.argv[1])
