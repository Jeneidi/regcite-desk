"""Sample dated, stratified complaint sets from a public Parquet copy of the CFPB database.

The CFPB stopped shipping narratives in the main download in 2026, so this reads a pinned
Hugging Face copy made while they were still included. Needs duckdb. Writes:
  data/dev_cases.json    July to December 2025, used for all tuning
  data/final_cases.json  January 2026 onward, used once
  data/train.parquet     January 2023 to June 2025, not committed (large), trains the text model
"""

from __future__ import annotations

import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.prepare_data import clean_text, label_for

OUT = ROOT / "data"
REVISION = "038f8f8b18879c9384abfee5d0b685b00c03b3cf"
FILES = [f"https://huggingface.co/datasets/Mouwiya/cfpb-consumer-complaints/resolve/{REVISION}/data/complaints-{i:05d}.parquet" for i in range(67)]
CORE = {"1005.11": 1.0, "1026.13": 1.0, "near_miss": 0.5, "other_product": 0.5}
EXTRA = ("1002.9", "1006.38", "1022.43", "1024.35")


def category_label(product: str, issue: str, sub_issue: str) -> tuple[str, str]:
    """Return (three-way label, stratum) from the customer's own category picks.

    The first three labels use the original table. The CFPB renamed its card product in 2023.
    """
    renamed = "Credit card or prepaid card" if product in ("Credit card", "Prepaid card") else product
    label, kind = label_for({"Product": renamed, "Issue": issue, "Sub-issue": sub_issue})
    return label, kind or label


def extra_label(product: str, issue: str, sub_issue: str) -> str:
    """Customer category for the four rules added in version 2."""
    if sub_issue == "Application denied":
        return "1002.9"
    if product == "Debt collection" and issue == "Attempts to collect debt not owed":
        return "1006.38"
    if issue == "Incorrect information on your report" and not product.startswith(("Credit reporting", "Checking", "Debt")):
        return "1022.43"
    if product == "Mortgage" and issue == "Trouble during payment process":
        return "1024.35"
    return ""


def fingerprint(text: str) -> str:
    """Template letters differ only in dates and amounts, so compare letters only."""
    return re.sub(r"[^a-z]|x{2,}", "", text.lower())[:160]


def draw(rows: list[dict], core: int, extra: int, seen: set[str], seed: int) -> list[dict]:
    rows = sorted(rows, key=lambda row: row["id"])
    random.Random(seed).shuffle(rows)
    want = {key: round(core * share) for key, share in CORE.items()} | {f"extra:{key}": extra for key in EXTRA}
    picked = []
    for row in rows:
        key = row["stratum"] if want.get(row["stratum"], 0) else f"extra:{row['category_extra']}"
        print_ = fingerprint(row["narrative"])
        if want.get(key, 0) <= 0 or print_ in seen:
            continue
        want[key] -= 1
        seen.add(print_)
        picked.append({**row, "stratum": key})
    if any(want.values()):
        raise RuntimeError(f"not enough complaints: {want}")
    return picked


def main() -> None:
    import duckdb

    OUT.mkdir(exist_ok=True)
    db = duckdb.connect()
    db.execute("install httpfs; load httpfs; set threads=4; set http_retries=8; set timezone='UTC'")
    train = OUT / "train.parquet"
    recent = OUT / "recent.parquet"
    fields = """complaint_id id, strftime(date_received,'%Y-%m-%d') date_received, product, coalesce(issue,'') issue,
        coalesce(sub_issue,'') sub_issue, company, consumer_complaint_narrative narrative"""
    keep = "length(consumer_complaint_narrative) >= 80 and product not ilike 'credit reporting%'"
    for path, low, high in ((train, "2023-01-01", "2025-07-01"), (recent, "2025-07-01", "2027-01-01")):
        if not path.exists():
            db.execute(f"copy (select {fields} from read_parquet(?) where {keep} and date_received >= '{low}' and date_received < '{high}') to '{path}' (format parquet, compression zstd)", [FILES])
    names = ("id", "date_received", "product", "issue", "sub_issue", "company", "narrative")
    rows = [dict(zip(names, row)) for row in db.execute(f"select {','.join(names)} from '{recent}'").fetchall()]
    for row in rows:
        row["narrative"] = clean_text(row["narrative"])
        row["category"], row["stratum"] = category_label(row["product"], row["issue"], row["sub_issue"])
        row["category_extra"] = extra_label(row["product"], row["issue"], row["sub_issue"])
    seen: set[str] = set()
    dev = draw([row for row in rows if row["date_received"] < "2026-01-01"], 70, 20, seen, seed=11)
    final = draw([row for row in rows if row["date_received"] >= "2026-01-01"], 150, 50, seen, seed=2026)
    for name, cases in (("dev", dev), ("final", final)):
        (OUT / f"{name}_cases.json").write_text(json.dumps(cases, indent=1, ensure_ascii=False) + "\n")
        print(name, len(cases), min(c["date_received"] for c in cases), max(c["date_received"] for c in cases))


if __name__ == "__main__":
    main()
