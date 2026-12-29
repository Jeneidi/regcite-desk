"""Save the site's example complaints: two per checked label, drawn at random from the second final test, right or wrong."""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.run_triage import DATA, SECTIONS, SITE, load
from src.triage import WordModel, triage


def main() -> None:
    cases, labels, runs = load(DATA / "final2_cases.json"), load(DATA / "final2_labels.json"), load(DATA / "runs_final2.json")
    rules, card = load(SITE / "rules.json"), WordModel(SITE / "model_card.json")
    rng, picked = random.Random(3), []
    for section in SECTIONS:
        picked += rng.sample([case for case in cases if labels[case["id"]]["label"] == section and len(case["narrative"]) < 1200], 2)
    rng.shuffle(picked)
    out = [{"id": case["id"], "date_received": case["date_received"], "narrative": case["narrative"], "checked": labels[case["id"]]["label"],
            **triage(case["narrative"], runs["version_2"][case["id"]]["raw"], card, rules)} for case in picked]
    (SITE / "examples.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print([(row["checked"], row["section"]) for row in out])


if __name__ == "__main__":
    main()
