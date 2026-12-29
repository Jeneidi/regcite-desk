"""Train the two word models on customer categories, January 2023 to June 2025.

three_way  predicts 1005.11, 1026.13 or none. It is a strong non-AI comparison.
card       predicts credit card or deposit account. Version 2 uses it only when a complaint
           disputes money but never says which account it was.
Both are logistic regressions over one- and two-word phrases, saved as plain JSON weights.
Needs scikit-learn and duckdb. Run fetch_complaints.py first.
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.fetch_complaints import category_label, fingerprint
from scripts.prepare_data import clean_text
from src.triage import phrases

PER_CLASS = 19000


def fit(texts: list[str], labels: list[str], path: Path, size: int) -> None:
    from sklearn.feature_extraction.text import CountVectorizer
    from sklearn.linear_model import LogisticRegression

    vector = CountVectorizer(analyzer=phrases, binary=True, min_df=30, max_features=60000)
    x = vector.fit_transform(texts)
    model = LogisticRegression(C=0.02, max_iter=400)
    model.fit(x, labels)
    # Keep the strongest weights only, then refit so the smaller model stays calibrated.
    keep = abs(model.coef_).max(axis=0).argsort()[::-1][:size]
    model.fit(x[:, keep], labels)
    names = vector.get_feature_names_out()[keep]
    rows = model.coef_ if len(model.classes_) > 2 else [model.coef_[0]]
    out = {"classes": [str(c) for c in model.classes_], "bias": [round(float(b), 4) for b in model.intercept_],
           "weights": {str(name): [round(float(row[i]), 3) for row in rows] for i, name in enumerate(names)}}
    path.write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(path.name, len(labels), "complaints", len(names), "phrases", path.stat().st_size // 1024, "KB")


def main() -> None:
    import duckdb

    held_out = {fingerprint(case["narrative"]) for split in ("dev", "final")
                for case in json.loads((ROOT / f"data/{split}_cases.json").read_text())}
    groups: dict[str, list[str]] = {}
    seen = set(held_out)
    for narrative, product, issue, sub_issue in duckdb.connect().execute(
            f"select narrative, product, issue, sub_issue from '{ROOT}/data/train.parquet' order by id").fetchall():
        label, stratum = category_label(product, issue, sub_issue)
        text = clean_text(narrative)
        print_ = fingerprint(text)
        if label and print_ not in seen:
            seen.add(print_)
            groups.setdefault(stratum, []).append(text)
    rng = random.Random(7)
    for texts in groups.values():
        rng.shuffle(texts)
    print({key: len(value) for key, value in groups.items()})
    e, z = groups["1005.11"][:PER_CLASS], groups["1026.13"][:PER_CLASS]
    none = groups["near_miss"][:PER_CLASS // 2] + groups["other_product"][:PER_CLASS // 2]
    fit(e + z + none, ["1005.11"] * len(e) + ["1026.13"] * len(z) + ["none"] * len(none), ROOT / "site/data/model_three_way.json", 12000)
    fit(e + z, ["deposit"] * len(e) + ["credit_card"] * len(z), ROOT / "site/data/model_card.json", 6000)


if __name__ == "__main__":
    main()
