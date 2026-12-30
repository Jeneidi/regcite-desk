"""Save the site's example complaints from the third final test, drawn at random, right or wrong.

One per checked label, plus up to four each that the desk sent to the customer and to a person.
The first one it filed correctly under a rule moves to the top, so the page opens on a normal case.
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.run_triage import DATA, SECTIONS, SITE, load
from src import desk


def main() -> None:
    cases, labels, runs = load(DATA / "final3_cases.json"), load(DATA / "final3_labels.json"), load(DATA / "runs_final3.json")["desk"]
    rules = load(SITE / "rules.json")
    rows = [{"id": case["id"], "date_received": case["date_received"], "narrative": case["narrative"], "checked": labels[case["id"]]["label"],
             **desk.decide(case["narrative"], runs[case["id"]]["raw"], rules)} for case in cases if len(case["narrative"]) < 1200]
    rng, picked = random.Random(3), []
    for section in SECTIONS:
        picked += rng.sample([row for row in rows if row["checked"] == section and row["route"] == "file"], 1)
    for route in ("ask", "person"):
        group = [row for row in rows if row["route"] == route and row["section"] != "error"]
        picked += rng.sample(group, min(4, len(group)))
    rng.shuffle(picked)
    first = next(row for row in picked if row["route"] == "file" and row["section"] == row["checked"] != "none")
    picked.remove(first)
    picked.insert(0, first)
    (SITE / "examples.json").write_text(json.dumps(picked, indent=1, ensure_ascii=False) + "\n")
    print([(row["route"], row["checked"], row["section"]) for row in picked])


if __name__ == "__main__":
    main()
