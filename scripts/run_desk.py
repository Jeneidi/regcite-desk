"""Score the desk against a plain prompt, version 2 and a word model on the third final test.

Usage: run_desk.py [--replay]
Every system answers from the narrative alone and gives its own score for how sure it is.
Two forms of the desk ran once each: with and without the six most similar decided complaints in
the prompt. The form with them was the planned one. They did not help, so the desk ships without.
Version 1 knows only the two payment rules, so it answers the 600 core complaints. It was added after the run.
Replies are saved in data/runs_final3.json. With --replay nothing is sent to a model.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from rank_bm25 import BM25Okapi

from scripts.run_triage import DATA, SECTIONS, SITE, forgiven, interval, load, prompt_for, score_response, share, three
from src import desk, triage
from src.llm import read_json, run_all

PLAIN = (DATA / "PLAIN_PROMPT.md").read_text().strip()
BANK_PRODUCTS = {"Checking or savings account", "Money transfer, virtual currency, or money service", "Prepaid card"}


class PastCases:
    """The decided complaints tried in the prompt: keyword search over the first 1,500 letters of all older labelled cases."""

    def __init__(self) -> None:
        self.cases = []
        for split in ("dev", "final", "final2"):
            labels = load(DATA / f"{split}_labels.json")
            self.cases += [{**case, **labels[case["id"]]} for case in load(DATA / f"{split}_cases.json")]
        self.index = BM25Okapi([tokens(case["narrative"]) for case in self.cases])

    def prompt(self, case: dict) -> str:
        scores = self.index.get_scores(list(dict.fromkeys(tokens(case["narrative"]))))
        order = sorted(range(len(self.cases)), key=lambda i: -scores[i])
        shown = [self.cases[i] for i in order if self.cases[i]["date_received"] < case["date_received"]][:6]
        parts = []
        for row in shown:
            text = row["narrative"]
            parts.append(f"PAST COMPLAINT: {text if len(text) <= 500 else text[:350] + ' ... ' + text[-150:]}\nANSWER: {row['label']}. {row['why']}")
        return "\n\n".join([*parts, triage.user_prompt(case["narrative"])])


def tokens(text: str) -> list[str]:
    return re.findall(r"[a-z]{2,}", re.sub(r"x{2,}", "", text[:1500].lower()))


def core(cases: list[dict]) -> list[dict]:
    return [case for case in cases if not case["stratum"].startswith("extra")]


def ask_models(cases: list[dict]) -> dict:
    past = PastCases()
    jobs = {
        "desk": [(c["id"], desk.PROMPT, triage.user_prompt(c["narrative"])) for c in cases],
        "desk_with_decided_cases": [(c["id"], desk.PROMPT, past.prompt(c)) for c in cases],
        "plain_prompt": [(c["id"], PLAIN, triage.user_prompt(c["narrative"])) for c in cases],
        "version_2": [(c["id"], triage.SYSTEM, triage.user_prompt(c["narrative"])) for c in cases],
        "version_1": [(c["id"], "You are a helpful assistant.", prompt_for(c, load(SITE / "regulations.json"))) for c in core(cases)],
    }
    runs = {"model": triage.MODEL}
    for name, job in jobs.items():
        replies = run_all(job, triage.MODEL, DATA / f"cache/{name}_final3.jsonl")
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


def score(ours: str, cases: list[dict], labels: dict, runs: dict, rules: list[dict]) -> dict:
    card, six = triage.WordModel(SITE / "model_card.json"), triage.WordModel(SITE / "model_six_rules.json")
    gold = {case["id"]: labels[case["id"]]["label"] for case in cases}
    tie = {i: hashlib.sha256(i.encode()).hexdigest() for i in gold}
    answers = {case["id"]: desk.decide(case["narrative"], runs[ours][case["id"]]["raw"], rules) for case in cases}
    picks: dict[str, dict[str, tuple[str, float]]] = {}
    seconds = {}
    for name in ("desk", "desk_with_decided_cases", "plain_prompt"):
        replies = {i: plain_answer(row["raw"]) for i, row in runs[name].items()}
        picks[name], seconds[name] = {i: r[:2] for i, r in replies.items()}, {i: r[2] for i, r in replies.items()}
    old = {case["id"]: triage.triage(case["narrative"], runs["version_2"][case["id"]]["raw"], card, rules) for case in cases}
    picks["version_2"] = {i: (a["section"], version_2_sure(a)) for i, a in old.items()}
    picks["word_model"] = {}
    for case in cases:
        chances = six.predict(case["narrative"])
        best = max(chances, key=chances.get)
        picks["word_model"][case["id"]] = (best, chances[best])

    order = [case["id"] for case in cases]
    payment_cases = core(cases)
    filed = [answers[i]["route"] == "file" for i in order]
    portion = sum(filed) / len(filed)
    rows = {name: [(pick[i][1], tie[i], pick[i][0] == gold[i]) for i in order] for name, pick in picks.items()}
    result = {"ours": ours, "model": runs["model"], "cases": len(cases), "file_at": desk.FILE_AT, "systems": {}, "gain": {}}
    for name, pick in picks.items():
        right = [row[2] for row in rows[name]]
        payment = [three(pick[c["id"]][0]) for c in payment_cases]
        result["systems"][name] = {
            "accuracy": share(right), "correct": sum(right), "interval": interval([[float(r)] for r in right]),
            "same_share_filed_accuracy": round(filed_accuracy(rows[name], portion), 4),
            "filed_by_share": {str(p): round(filed_accuracy(rows[name], p), 4) for p in (0.7, 0.8, 0.85, 0.9, 0.95)},
            "payment_rules_accuracy": share([a == three(gold[c["id"]]) for a, c in zip(payment, payment_cases)]),
            "customer_categories_accuracy": share([a == c["category"] for a, c in zip(payment, payment_cases)])}
        if name in seconds:
            result["systems"][name]["right_in_first_two"] = share([gold[i] in (pick[i][0], seconds[name][i]) for i in order])
        if name in runs:
            result["systems"][name]["cost_per_1000_usd"] = round(1000 * sum(r["cost_usd"] for r in runs[name].values()) / len(order), 2)
    right_filed = [rows[ours][n][2] for n, yes in enumerate(filed) if yes]
    result["filed"] = {"cases": len(right_filed), "share": round(portion, 4), "correct": sum(right_filed), "accuracy": share(right_filed),
                       "interval": interval([[float(r)] for r in right_filed])}
    for other in picks:
        if other == ours:
            continue
        gaps, firms = {i: float(a[2]) - float(b[2]) for i, a, b in zip(order, rows[ours], rows[other])}, {}
        for case in cases:
            firms.setdefault(case["company"], []).append(gaps[case["id"]])
        result["gain"][f"over_{other}"] = {
            "all": round(sum(gaps.values()) / len(gaps), 4), "all_interval": interval([[g] for g in gaps.values()]),
            "all_interval_by_company": interval(list(firms.values())),
            "filed": round(result["filed"]["accuracy"] - result["systems"][other]["same_share_filed_accuracy"], 4),
            "filed_interval": filed_gain(rows[ours], rows[other], filed)}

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
    after = [(0.0, tie[i], settled[i] == gold[i]) for i in order]
    for other in rows:
        if other != ours:
            theirs = round(filed_accuracy(rows[other], sum(kept) / len(kept)), 4)
            result["with_question"][f"over_{other}"] = {"same_share_accuracy": theirs, "points": round(share(done) - theirs, 4),
                                                        "interval": filed_gain(after, rows[other], kept)}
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
                                                                  "points": round(share(done) - theirs, 4), "interval": filed_gain(after, helped, kept)}
    top = [row for row in rows["version_2"] if row[0] == max(sure for sure, _, _ in rows["version_2"])]
    result["version_2_top_score"] = {"cases": len(top), "correct": sum(row[2] for row in top)}
    result["words_found"] = share([a.get("words_found", False) for a in answers.values()])
    result["by_section"] = {s: {"cases": sum(g == s for g in gold.values()), "recall": share([answers[i]["section"] == s for i in order if gold[i] == s]),
                                "precision": share([gold[i] == s for i in order if answers[i]["section"] == s])} for s in SECTIONS}
    close = {i for i in order if labels[i]["close_call"]}
    result["close_calls"] = {"cases": len(close), "accuracy": share([answers[i]["section"] == gold[i] for i in close]),
                             "clear_accuracy": share([answers[i]["section"] == gold[i] for i in order if i not in close])}
    result["by_stated_chance"] = [
        {"from": low, "to": high, "cases": len(group), "accuracy": share([answers[i]["section"] == gold[i] for i in group])}
        for low, high in ((0, 59), (60, 69), (70, 79), (80, 89), (90, 100))
        if (group := [i for i in order if low <= answers[i]["sure"] <= high])]
    reader = load(DATA / "final3_second_reader.json")
    place = {i: n for n, i in enumerate(order)}
    theirs = {name: [(rows[name][place[i]][0], tie[i], pick[i][0] == row["label"]) for i, row in reader.items()] for name, pick in picks.items()}
    seen = [filed[place[i]] for i in reader]
    result["second_reader"] = {"cases": len(reader), "agree": sum(gold[i] == row["label"] for i, row in reader.items()), "filed": sum(seen),
                               "filed_accuracy": share([r[2] for r, yes in zip(theirs[ours], seen) if yes])}
    for name in picks:
        result["second_reader"][name] = {"correct": sum(r[2] for r in theirs[name]),
                                         "same_share_filed_accuracy": round(filed_accuracy(theirs[name], sum(seen) / len(seen)), 4)}
        if name != ours:
            gaps = [float(a[2]) - float(b[2]) for a, b in zip(theirs[ours], theirs[name])]
            result["second_reader"][name] |= {"gain": round(sum(gaps) / len(gaps), 4), "gain_interval": interval([[g] for g in gaps]),
                                              "filed_gain_interval": filed_gain(theirs[ours], theirs[name], seen)}
    same = [answers[i]["rule"]["cite"] == f"12 CFR {row['paragraph']}" for i, row in reader.items()
            if row.get("paragraph") and row["label"] == answers[i]["section"]]
    result["second_reader"]["paragraph"] = {"cases": len(same), "same": sum(same)}
    return result


def against_version_1(cases: list[dict], labels: dict, runs: dict) -> dict:
    """Three answers on the core complaints. Version 1's 500-character reply limit is forgiven in its stronger form."""
    old_rules, cases = load(SITE / "regulations.json"), core(cases)
    picks: dict[str, list[str]] = {"desk": [three(plain_answer(runs["desk"][c["id"]]["raw"])[0]) for c in cases], "version_1": [], "version_1_forgiven": []}
    for case in cases:
        raw = runs["version_1"][case["id"]]["raw"]
        old = score_response(raw, old_rules)
        picks["version_1"].append(old["answer"]["section"] if old["valid"] else "error")
        picks["version_1_forgiven"].append(forgiven(raw))
    right = {name: [float(a == three(labels[c["id"]]["label"])) for a, c in zip(pick, cases)] for name, pick in picks.items()}
    result: dict = {"cases": len(cases), "cost_per_1000_usd": round(1000 * sum(r["cost_usd"] for r in runs["version_1"].values()) / len(cases), 2)}
    for name, row in right.items():
        gaps, firms = [a - b for a, b in zip(right["desk"], row)], {}
        for case, gap in zip(cases, gaps):
            firms.setdefault(case["company"], []).append(gap)
        result[name] = {"correct": int(sum(row)), "accuracy": round(sum(row) / len(row), 4), "interval": interval([[r] for r in row])}
        if name != "desk":
            result[name] |= {"gain": round(sum(gaps) / len(gaps), 4), "gain_interval": interval([[g] for g in gaps]),
                             "gain_interval_by_company": interval(list(firms.values()))}
    return result


def main(replay: bool) -> None:
    cases, labels = load(DATA / "final3_cases.json"), load(DATA / "final3_labels.json")
    saved = DATA / "runs_final3.json"
    if replay:
        runs = load(saved)
    else:
        runs = ask_models(cases)
        saved.write_text(json.dumps(runs, indent=1, ensure_ascii=False) + "\n")
    rules = load(SITE / "rules.json")
    result = {"desk": score("desk", cases, labels, runs, rules), "planned_form": score("desk_with_decided_cases", cases, labels, runs, rules),
              "version_1_added_later": against_version_1(cases, labels, runs)}
    (SITE / "results.json").write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main("--replay" in sys.argv)
