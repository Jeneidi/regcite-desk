"""Sample dated, stratified complaint sets from a public Parquet copy of the CFPB database.

The CFPB stopped shipping narratives in the main download in 2026, so this reads a pinned
Hugging Face copy made while they were still included. Needs duckdb. Writes:
  data/dev_cases.json    July to December 2025, used for all tuning
  data/final_cases.json  January 2026 onward, the first final test, now spent (see PLAN.md)
  data/final2_cases.json January 2026 onward, the second final test, now spent too
  data/final3_cases.json March 2026 onward, the third final test, no case or near copy used before
  data/train.parquet     January 2023 to June 2025, not committed (large), trains the text model
"""

from __future__ import annotations

import json
import random
import re
import sys
from collections import Counter
from itertools import chain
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


def five_word_runs(text: str) -> set[str]:
    words = [word for word in re.findall(r"[a-z]+", text.lower()) if not re.fullmatch(r"x{2,}", word)]
    return {" ".join(words[i:i + 5]) for i in range(len(words) - 4)}


class CopyIndex:
    """Finds texts that share at least half of the shorter one's five-word runs."""

    def __init__(self) -> None:
        self.sizes: dict[str, int] = {}
        self.where: dict[str, list[str]] = {}

    def add(self, name: str, text: str) -> None:
        runs = five_word_runs(text)
        self.sizes[name] = len(runs)
        for run in runs:
            self.where.setdefault(run, []).append(name)

    def copies(self, text: str) -> list[str]:
        runs = five_word_runs(text)
        shared = Counter(name for run in runs for name in self.where.get(run, ()))
        return [name for name, count in shared.items() if count >= 0.5 * min(len(runs), self.sizes[name])]


def draw_fresh(rows: list[dict], used: list[dict], train_texts, seed: int, core: int = 250) -> list[dict]:
    """Core cases (three times `core`) and 160 extra ones, none of them used before or a near copy of an earlier or training complaint."""
    used_ids = {case["id"] for case in used}
    rows = sorted((row for row in rows if row["id"] not in used_ids), key=lambda row: row["id"])
    random.Random(seed).shuffle(rows)
    want = {key: round(core * share) for key, share in CORE.items()} | {f"extra:{key}": 40 for key in EXTRA}
    pool, taken, index = [], Counter(), CopyIndex()
    for row in rows:
        key = row["stratum"] if row["stratum"] in CORE and taken[row["stratum"]] < 3 * want[row["stratum"]] else f"extra:{row['category_extra']}"
        if key in want and taken[key] < 3 * want[key]:  # spares replace the copies dropped below
            taken[key] += 1
            pool.append({**row, "stratum": key})
            index.add(row["id"], row["narrative"])
    copied = {name for text in chain((case["narrative"] for case in used), train_texts) for name in index.copies(text)}
    picked, own = [], CopyIndex()
    for row in pool:
        if want[row["stratum"]] and row["id"] not in copied and not own.copies(row["narrative"]):
            want[row["stratum"]] -= 1
            own.add(row["id"], row["narrative"])
            picked.append(row)
    if any(want.values()):
        raise RuntimeError(f"not enough complaints: {want}")
    print("dropped as near copies of earlier or training complaints:", len(copied), "of", len(pool))
    return picked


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
        coalesce(sub_issue,'') sub_issue, company, consumer_complaint_narrative::varchar narrative"""
    keep = "length(consumer_complaint_narrative::varchar) >= 80 and product not ilike 'credit reporting%'"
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
    used = dev + final + json.loads((ROOT / "site/data/eval_cases.json").read_text())
    train_texts = (text for (text,) in db.execute(f"select narrative from '{train}'").fetchall())
    final2 = draw_fresh([row for row in rows if row["date_received"] >= "2026-01-01"], used, train_texts, seed=2027)
    train_texts = (text for (text,) in db.execute(f"select narrative from '{train}'").fetchall())
    final3 = draw_fresh([row for row in rows if row["date_received"] >= "2026-03-01"], used + final2, train_texts, seed=2028, core=200)
    for name, cases in (("dev", dev), ("final", final), ("final2", final2), ("final3", final3)):
        (OUT / f"{name}_cases.json").write_text(json.dumps(cases, indent=1, ensure_ascii=False) + "\n")
        print(name, len(cases), min(c["date_received"] for c in cases), max(c["date_received"] for c in cases))


if __name__ == "__main__":
    main()
