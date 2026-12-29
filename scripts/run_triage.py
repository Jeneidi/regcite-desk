"""Score version 1, version 2 and two non-AI baselines on the same complaints.

Usage: run_triage.py dev|final|final2 [--replay]
"final" is the first final test, which was spent (see PLAN.md). "final2" is the one the site reports.
Replies are saved in data/runs_<split>.json. With --replay nothing is sent to a model.
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.run_eval import prompt_for, score_response
from src.llm import read_json, run_all
from src.regcite import RegulationIndex
from src.triage import MODEL, SYSTEM, WordModel, triage, user_prompt

DATA, SITE = ROOT / "data", ROOT / "site" / "data"
CORE = ("1005.11", "1026.13")
SECTIONS = ("1005.11", "1026.13", "1002.9", "1006.38", "1022.43", "1024.35", "none")


def load(path: Path):
    return json.loads(path.read_text())


def three(section: str) -> str:
    return section if section in CORE or section == "error" else "none"


def interval(groups: list[list[float]], draws: int = 10000, seed: int = 1) -> list[float]:
    """95% percentile bootstrap of a mean. Each inner list is one independent unit."""
    rng = random.Random(seed)
    pairs = [(sum(group), len(group)) for group in groups]
    means = []
    for _ in range(draws):
        sample = rng.choices(pairs, k=len(pairs))
        means.append(sum(total for total, _ in sample) / sum(size for _, size in sample))
    means.sort()
    return [round(means[int(draws * 0.025)], 4), round(means[int(draws * 0.975)], 4)]


def share(flags: list[bool]) -> float:
    return round(sum(flags) / len(flags), 4) if flags else 0.0


def bm25_cutoff(rules: list[dict]) -> float:
    """Best cutoff on the development cases, against checked labels."""
    index, labels = RegulationIndex(rules), load(DATA / "dev_labels.json")
    hits = [(index.retrieve(case["narrative"], 1)[0], three(labels[case["id"]]["label"]))
            for case in load(DATA / "dev_cases.json") if not case["stratum"].startswith("extra")]
    return max({hit["score"] for hit, _ in hits} | {0.0},
               key=lambda cutoff: sum((hit["section"] if hit["score"] > cutoff else "none") == gold for hit, gold in hits))


def forgiven(raw: str) -> str:
    """Version 1's pick with its 500-character limit on the explanation, and every other check, waived."""
    try:
        section = read_json(raw).get("section")
    except ValueError:
        return "error"
    return section if section in (*CORE, "none") else "error"


def known_account(case: dict, answer: dict) -> str:
    """Same facts, but the desk also knows which product the account is, as a bank would."""
    if not answer.get("account_guessed"):
        return answer["section"]
    return "1026.13" if case["product"] == "Credit card" else "1005.11"


def main(split: str, replay: bool) -> None:
    cases, labels = load(DATA / f"{split}_cases.json"), load(DATA / f"{split}_labels.json")
    old_rules, rules = load(SITE / "regulations.json"), load(SITE / "rules.json")
    core = [case for case in cases if not case["stratum"].startswith("extra")]
    saved = DATA / f"runs_{split}.json"
    if replay:
        runs = load(saved)
    else:
        new = run_all([(case["id"], SYSTEM, user_prompt(case["narrative"])) for case in cases], MODEL, DATA / f"cache/v2_{split}.jsonl")
        old = run_all([(case["id"], "You are a helpful assistant.", prompt_for(case, old_rules)) for case in core], MODEL, DATA / f"cache/v1_{split}.jsonl")
        keep = ("raw", "cost_usd", "ms")
        runs = {"model": MODEL, "version_1": {i: {k: row[k] for k in keep} for i, row in old.items()},
                "version_2": {i: {k: row[k] for k in keep} for i, row in new.items()}}
        saved.write_text(json.dumps(runs, indent=1, ensure_ascii=False) + "\n")

    card_model, word_model = WordModel(SITE / "model_card.json"), WordModel(SITE / "model_three_way.json")
    six_model = WordModel(SITE / "model_six_rules.json")
    index, cutoff = RegulationIndex(old_rules), bm25_cutoff(old_rules)
    answers = {case["id"]: triage(case["narrative"], runs["version_2"][case["id"]]["raw"], card_model, rules) for case in cases}
    picks: dict[str, dict[str, str]] = {"version_2": {i: three(a["section"]) for i, a in answers.items()},
                                        "version_1": {}, "version_1_forgiven": {}, "word_model": {}, "bm25": {}, "version_2_known_account": {}}
    for case in core:
        i = case["id"]
        old = score_response(runs["version_1"][i]["raw"], old_rules)
        picks["version_1"][i] = old["answer"]["section"] if old["valid"] else "error"
        picks["version_1_forgiven"][i] = forgiven(runs["version_1"][i]["raw"])
        chances = word_model.predict(case["narrative"])
        picks["word_model"][i] = max(chances, key=chances.get)
        picks["bm25"][i] = index.top_section(case["narrative"], cutoff)
        picks["version_2_known_account"][i] = three(known_account(case, answers[i]))

    result = {"split": split, "model": MODEL, "core_cases": len(core), "all_cases": len(cases), "systems": {}}
    truth = {"checked": {case["id"]: three(labels[case["id"]]["label"]) for case in core},
             "customer_category": {case["id"]: case["category"] for case in core}}
    for name, pick in picks.items():
        row = {}
        for key, gold in truth.items():
            right = [pick[i] == answer for i, answer in gold.items()]
            row[key] = {"correct": sum(right), "accuracy": share(right), "interval": interval([[float(r)] for r in right])}
        row["recall"] = {label: share([pick[i] == label for i, answer in truth["checked"].items() if answer == label]) for label in (*CORE, "none")}
        row["errors"] = sum(value == "error" for i, value in pick.items() if i in truth["checked"])
        result["systems"][name] = row
    result["gain"] = {}
    for other in ("version_1", "version_1_forgiven", "word_model"):
        for key, gold in truth.items():
            gaps = {i: float(picks["version_2"][i] == answer) - float(picks[other][i] == answer) for i, answer in gold.items()}
            firms: dict[str, list[float]] = {}
            for case in core:
                firms.setdefault(case["company"], []).append(gaps[case["id"]])
            result["gain"][f"over_{other}_{key}"] = {
                "points": round(sum(gaps.values()) / len(gaps), 4), "interval": interval([[gap] for gap in gaps.values()]),
                "interval_by_company": interval(list(firms.values())), "companies": len(firms)}

    sure = [case["id"] for case in core if not answers[case["id"]]["needs_person"]]
    asked = [case["id"] for case in core if answers[case["id"]]["needs_person"]]
    right = lambda ids: [picks["version_2"][i] == truth["checked"][i] for i in ids]
    result["sends_to_person"] = {"answered": len(sure), "coverage": share([i in set(sure) for i in truth["checked"]]),
                                 "accuracy_answered": share(right(sure)), "interval": interval([[float(r)] for r in right(sure)]),
                                 "sent": len(asked), "accuracy_best_guess_when_sent": share(right(asked))}
    seven = {case["id"]: labels[case["id"]]["label"] for case in cases}
    hits = [answers[i]["section"] == answer for i, answer in seven.items()]
    result["seven_way"] = {"correct": sum(hits), "accuracy": share(hits), "interval": interval([[float(h)] for h in hits]),
                           "by_section": {s: {"cases": sum(a == s for a in seven.values()),
                                              "recall": share([answers[i]["section"] == s for i, a in seven.items() if a == s]),
                                              "precision": share([seven[i] == s for i in seven if answers[i]["section"] == s])} for s in SECTIONS}}
    six = {}
    for case in cases:
        chances = six_model.predict(case["narrative"])
        six[case["id"]] = max(chances, key=chances.get)
    gaps = [float(hit) - float(six[i] == answer) for hit, (i, answer) in zip(hits, seven.items())]
    result["seven_way"]["word_model_accuracy"] = share([six[i] == answer for i, answer in seven.items()])
    result["seven_way"]["gain_over_word_model"] = {"points": round(sum(gaps) / len(gaps), 4), "interval": interval([[gap] for gap in gaps])}
    result["words_found"] = share([answers[i].get("words_found", False) for i in answers])
    result["category_matches_checked"] = share([truth["checked"][i] == truth["customer_category"][i] for i in truth["checked"]])
    result["list_cost_per_case_usd"] = {name: round(sum(r["cost_usd"] for r in runs[name].values()) / len(runs[name]), 5) for name in ("version_1", "version_2")}
    second = DATA / f"{split}_second_reader.json"
    if second.exists():
        reader = {i: row if isinstance(row, dict) else {"label": row} for i, row in load(second).items()}
        result["second_reader"] = {"cases": len(reader), "agree_seven_way": sum(labels[i]["label"] == row["label"] for i, row in reader.items())}
        for name, pick in picks.items():
            result["second_reader"][f"{name}_correct"] = sum(pick[i] == three(row["label"]) for i, row in reader.items())
        for other in ("version_1", "version_1_forgiven", "word_model"):
            gaps = [float(picks["version_2"][i] == three(row["label"])) - float(picks[other][i] == three(row["label"])) for i, row in reader.items()]
            result["second_reader"][f"gain_over_{other}"] = {"points": round(sum(gaps) / len(gaps), 4), "interval": interval([[gap] for gap in gaps])}
        same = [answers[i]["rule"]["cite"] == f"12 CFR {row['paragraph']}" for i, row in reader.items()
                if row.get("paragraph") and row["label"] == answers[i]["section"]]
        result["second_reader"]["paragraph"] = {"cases": len(same), "same": sum(same)}
        if split == "final":  # version 2's designer was this reader, so those 100 cases were not unseen
            result["split_by_designer_reading"] = {
                group: {name: share([pick[i] == truth["checked"][i] for i in ids]) for name, pick in picks.items()} | {"cases": len(ids)}
                for group, ids in (("read", list(reader)), ("unread", [i for i in truth["checked"] if i not in reader]))}
    out = SITE / "results.json" if split == "final2" else DATA / f"results_{split}.json"
    out.write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], "--replay" in sys.argv)
