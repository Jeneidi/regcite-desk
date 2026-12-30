"""Score version 3 against a plain prompt, version 2 and a word model on the same complaints.

Usage: run_desk.py check|final3 [--replay]
"check" is 150 older cases that version 3's prompt was not tuned on. "final3" is the final test.
Every system answers from the narrative alone and gives its own score for how sure it is.
Replies are saved in data/runs_<split>.json. With --replay nothing is sent to a model.
"""

from __future__ import annotations

import hashlib
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.run_triage import DATA, SECTIONS, SITE, interval, load, share, three
from src import desk, triage
from src.llm import read_json, run_all

PLAIN = (DATA / "PLAIN_PROMPT.md").read_text().strip()
TUNED = DATA / "tuned_ids.json"  # the 300 complaints version 3's prompt was chosen on
BANK_PRODUCTS = {"Checking or savings account", "Money transfer, virtual currency, or money service", "Prepaid card"}


def load_split(split: str) -> tuple[list[dict], dict]:
    source = "final2" if split == "check" else split
    cases, labels = load(DATA / f"{source}_cases.json"), load(DATA / f"{source}_labels.json")
    if split == "check":
        tuned = set(load(TUNED))
        cases = random.Random(150).sample([case for case in cases if case["id"] not in tuned], 150)
    return cases, labels


def ask_models(split: str, cases: list[dict]) -> dict:
    past = desk.PastCases(load(SITE / "past_cases.json"))
    text = {case["id"]: case["narrative"] for case in cases}
    jobs = {
        "version_3": [(c["id"], desk.PROMPT, desk.user_prompt(c["narrative"], past.similar(c["narrative"], c["date_received"], c["id"]))) for c in cases],
        "plain_prompt": [(i, PLAIN, triage.user_prompt(t)) for i, t in text.items()],
        "version_2": [(i, triage.SYSTEM, triage.user_prompt(t)) for i, t in text.items()],
        "no_past_cases": [(i, desk.PROMPT, desk.user_prompt(t, [])) for i, t in text.items()],
    }
    if split == "check":
        jobs = {name: jobs[name] for name in ("version_3", "plain_prompt")}
    runs = {"model": triage.MODEL}
    for name, job in jobs.items():
        replies = run_all(job, triage.MODEL, DATA / f"cache/{name}_{split}.jsonl")
        runs[name] = {i: {key: row[key] for key in ("raw", "cost_usd", "ms")} for i, row in replies.items()}
        print(name, f"${sum(row['cost_usd'] for row in replies.values()):.2f}", flush=True)
    return runs


def plain_answer(raw: str) -> tuple[str, float, str]:
    try:
        reply = read_json(raw)
        return desk.section_in(reply.get("label")) or "error", float(reply.get("sure") or 0), desk.section_in(reply.get("second"))
    except (ValueError, TypeError):
        return "error", 0.0, ""


def version_2_sure(answer: dict) -> float:
    return 0.0 if answer["section"] == "error" or not answer["words_found"] else answer.get("guess_chance", 1.0)


def surest(rows: list[tuple], count: int) -> list[tuple]:
    """rows are (sure, tie, right). Ties break on a hash of the complaint number."""
    return sorted(rows, key=lambda row: (-row[0], row[1]))[:count]


def filed_accuracy(rows: list[tuple], portion: float) -> float:
    top = surest(rows, round(portion * len(rows)))
    return sum(row[2] for row in top) / len(top)


def filed_gain(ours: list[tuple], theirs: list[tuple], filed: list[bool], draws: int = 4000) -> list[float]:
    """Interval for version 3's filed complaints against the same share picked by the other system. Resamples complaints."""
    rng, gaps, places = random.Random(1), [], range(len(ours))
    for _ in range(draws):
        pick = rng.choices(places, k=len(ours))
        mine = [ours[i][2] for i in pick if filed[i]]
        gaps.append(sum(mine) / len(mine) - filed_accuracy([theirs[i] for i in pick], len(mine) / len(pick)))
    gaps.sort()
    return [round(gaps[int(draws * 0.025)], 4), round(gaps[int(draws * 0.975)], 4)]


def main(split: str, replay: bool) -> None:
    cases, labels = load_split(split)
    saved = DATA / f"runs_{split}.json"
    if replay:
        runs = load(saved)
    else:
        runs = ask_models(split, cases)
        saved.write_text(json.dumps(runs, indent=1, ensure_ascii=False) + "\n")

    rules, card, six = load(SITE / "rules.json"), triage.WordModel(SITE / "model_card.json"), triage.WordModel(SITE / "model_six_rules.json")
    gold = {case["id"]: labels[case["id"]]["label"] for case in cases}
    tie = {i: hashlib.sha256(i.encode()).hexdigest() for i in gold}
    answers = {case["id"]: desk.decide(case["narrative"], runs["version_3"][case["id"]]["raw"], rules) for case in cases}
    picks: dict[str, dict[str, tuple[str, float]]] = {"version_3": {i: (a["section"], a["sure"]) for i, a in answers.items()}}
    seconds = {"version_3": {i: a["second"] for i, a in answers.items()}}
    for name in ("no_past_cases", "plain_prompt"):
        if name in runs:
            replies = {i: plain_answer(row["raw"]) for i, row in runs[name].items()}
            picks[name], seconds[name] = {i: r[:2] for i, r in replies.items()}, {i: r[2] for i, r in replies.items()}
    if "version_2" in runs:
        old = {case["id"]: triage.triage(case["narrative"], runs["version_2"][case["id"]]["raw"], card, rules) for case in cases}
        picks["version_2"] = {i: (a["section"], version_2_sure(a)) for i, a in old.items()}
    picks["word_model"] = {}
    for case in cases:
        chances = six.predict(case["narrative"])
        best = max(chances, key=chances.get)
        picks["word_model"][case["id"]] = (best, chances[best])

    order = [case["id"] for case in cases]
    core = [case for case in cases if case["category"] and not case["stratum"].startswith("extra")]
    filed = [answers[i]["route"] == "file" for i in order]
    portion = sum(filed) / len(filed)
    rows = {name: [(pick[i][1], tie[i], pick[i][0] == gold[i]) for i in order] for name, pick in picks.items()}
    result = {"split": split, "model": runs["model"], "cases": len(cases), "file_at": desk.FILE_AT, "systems": {}, "gain": {}}
    for name, pick in picks.items():
        right = [row[2] for row in rows[name]]
        payment = [three(pick[c["id"]][0]) for c in core]
        result["systems"][name] = {
            "accuracy": share(right), "correct": sum(right), "interval": interval([[float(r)] for r in right]),
            "same_share_filed_accuracy": round(filed_accuracy(rows[name], portion), 4),
            "filed_by_share": {str(p): round(filed_accuracy(rows[name], p), 4) for p in (0.7, 0.8, 0.85, 0.9, 0.95)},
            "payment_rules_accuracy": share([a == three(gold[c["id"]]) for a, c in zip(payment, core)]),
            "customer_categories_accuracy": share([a == c["category"] for a, c in zip(payment, core)])}
        if name in seconds:
            result["systems"][name]["right_in_first_two"] = share([gold[i] in (pick[i][0], seconds[name][i]) for i in order])
        if name in runs:
            result["systems"][name]["cost_per_1000_usd"] = round(1000 * sum(r["cost_usd"] for r in runs[name].values()) / len(order), 2)
    right_filed = [rows["version_3"][n][2] for n, yes in enumerate(filed) if yes]
    result["filed"] = {"cases": len(right_filed), "share": round(portion, 4), "correct": sum(right_filed), "accuracy": share(right_filed),
                       "interval": interval([[float(r)] for r in right_filed])}
    for other in picks:
        if other == "version_3":
            continue
        gaps, firms = {i: float(a[2]) - float(b[2]) for i, a, b in zip(order, rows["version_3"], rows[other])}, {}
        for case in cases:
            firms.setdefault(case["company"], []).append(gaps[case["id"]])
        result["gain"][f"over_{other}"] = {
            "all": round(sum(gaps.values()) / len(gaps), 4), "all_interval": interval([[g] for g in gaps.values()]),
            "all_interval_by_company": interval(list(firms.values())),
            "filed": round(result["filed"]["accuracy"] - result["systems"][other]["same_share_filed_accuracy"], 4),
            "filed_interval": filed_gain(rows["version_3"], rows[other], filed)}

    # One question: the customer's own product choice on the complaint form stands in for the reply.
    asked = {c["id"]: c["product"] == "Credit card" for c in cases
             if answers[c["id"]]["route"] == "ask" and (c["product"] == "Credit card" or c["product"] in BANK_PRODUCTS)}
    settled = {i: desk.after_question(answers[i], asked[i], rules)["section"] if i in asked else answers[i]["section"] for i in order}
    kept = [answers[i]["route"] == "file" or i in asked for i in order]
    done = [settled[i] == gold[i] for i, yes in zip(order, kept) if yes]
    left = [i for i in order if answers[i]["route"] != "file" and i not in asked]
    result["with_question"] = {
        "asked": sum(a["route"] == "ask" for a in answers.values()), "answered": len(asked),
        "asked_right_before": sum(answers[i]["section"] == gold[i] for i in asked), "asked_right_after": sum(settled[i] == gold[i] for i in asked),
        "filed_share": round(len(done) / len(order), 4), "filed_correct": sum(done), "filed_cases": len(done), "filed_accuracy": share(done),
        "filed_interval": interval([[float(d)] for d in done]), "all_accuracy": share([settled[i] == gold[i] for i in order]),
        "to_person": len(left), "person_first_right": sum(answers[i]["section"] == gold[i] for i in left),
        "person_first_two_right": sum(gold[i] in (answers[i]["section"], answers[i]["second"]) for i in left)}
    ours = [(0.0, tie[i], settled[i] == gold[i]) for i in order]
    for other in ("plain_prompt", "version_2", "word_model", "no_past_cases"):
        if other in rows:
            theirs = round(filed_accuracy(rows[other], sum(kept) / len(kept)), 4)
            result["with_question"][f"over_{other}"] = {"same_share_accuracy": theirs, "points": round(share(done) - theirs, 4),
                                                        "interval": filed_gain(ours, rows[other], kept)}
    # The plain prompt may ask the same question by the same rule. Answered complaints then count as its surest.
    product, helped, questions = {c["id"]: c["product"] for c in cases}, [], 0
    for i, (sure, name, right) in zip(order, rows["plain_prompt"]):
        pick = picks["plain_prompt"][i][0]
        if sure < desk.FILE_AT and {pick, seconds["plain_prompt"][i]} == desk.PAYMENT and (product[i] == "Credit card" or product[i] in BANK_PRODUCTS):
            questions += 1
            sure, right = 101.0, ("1026.13" if product[i] == "Credit card" else "1005.11") == gold[i]
        helped.append((sure, name, right))
    theirs = round(filed_accuracy(helped, sum(kept) / len(kept)), 4)
    result["with_question"]["over_plain_prompt_with_question"] = {"asked": questions, "same_share_accuracy": theirs,
                                                                  "points": round(share(done) - theirs, 4), "interval": filed_gain(ours, helped, kept)}
    result["words_found"] = share([a.get("words_found", False) for a in answers.values()])
    result["by_section"] = {s: {"cases": sum(g == s for g in gold.values()), "recall": share([answers[i]["section"] == s for i in order if gold[i] == s]),
                                "precision": share([gold[i] == s for i in order if answers[i]["section"] == s])} for s in SECTIONS}
    close = {i for i in order if labels[i]["close_call"]}
    result["close_calls"] = {"cases": len(close), "accuracy": share([answers[i]["section"] == gold[i] for i in close]),
                             "clear_accuracy": share([answers[i]["section"] == gold[i] for i in order if i not in close])}
    second = DATA / f"{split}_second_reader.json"
    if second.exists():
        reader = {i: row for i, row in load(second).items()}
        place = {i: n for n, i in enumerate(order)}
        theirs = {name: [(rows[name][place[i]][0], tie[i], pick[i][0] == row["label"]) for i, row in reader.items()] for name, pick in picks.items()}
        seen = [filed[place[i]] for i in reader]
        result["second_reader"] = {"cases": len(reader), "agree": sum(gold[i] == row["label"] for i, row in reader.items()), "filed": sum(seen),
                                   "filed_accuracy": share([r[2] for r, yes in zip(theirs["version_3"], seen) if yes])}
        for name in picks:
            result["second_reader"][name] = {"correct": sum(r[2] for r in theirs[name]),
                                             "same_share_filed_accuracy": round(filed_accuracy(theirs[name], sum(seen) / len(seen)), 4)}
            if name != "version_3":
                gaps = [float(a[2]) - float(b[2]) for a, b in zip(theirs["version_3"], theirs[name])]
                result["second_reader"][name] |= {"gain": round(sum(gaps) / len(gaps), 4), "gain_interval": interval([[g] for g in gaps]),
                                                  "filed_gain_interval": filed_gain(theirs["version_3"], theirs[name], seen)}
        same = [answers[i]["rule"]["cite"] == f"12 CFR {row['paragraph']}" for i, row in reader.items()
                if row.get("paragraph") and row["label"] == answers[i]["section"]]
        result["second_reader"]["paragraph"] = {"cases": len(same), "same": sum(same)}
    out = SITE / "results.json" if split == "final3" else DATA / f"results_{split}.json"
    out.write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], "--replay" in sys.argv)
