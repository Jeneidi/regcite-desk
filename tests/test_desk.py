import json

import pytest

from scripts import fetch_complaints, run_desk
from scripts.run_triage import DATA, SITE, load
from src import desk

RULES = load(SITE / "rules.json")
TEXT = "My bank let someone take money from my card and I never made this charge."


def reply(**changes):
    return json.dumps({"wants": "money back", "words": "I never made this charge", "moved_by": "card", "account": "not_stated", "why": "Unauthorized.",
                       "label": "1005.11", "paragraph": "1005.11(a)(1)(i)", "second": "1026.13", "sure": 85} | changes)


@pytest.mark.parametrize("changes,route", [
    ({}, "file"),
    ({"sure": 60}, "file"),
    ({"sure": 59}, "ask"),
    ({"sure": 59, "second": "none"}, "person"),
    ({"words": "words that are not there", "second": "none"}, "person"),
    ({"label": "none", "second": "1026.13", "sure": 40}, "person"),
])
def test_routes(changes, route):
    assert desk.decide(TEXT, reply(**changes), RULES)["route"] == route


@pytest.mark.parametrize("raw", ["no json", "[]", reply(label="1005.99"), reply(sure="very"), reply(sure=140), '{"label": "none"}'])
def test_unreadable_reply_goes_to_a_person(raw):
    answer = desk.decide(TEXT, raw, RULES)
    assert (answer["section"], answer["route"]) == ("error", "person")


def test_quoted_paragraph_is_always_official_text():
    official = {rule["section"]: rule["paragraphs"] for rule in RULES}
    for rule in RULES:
        for cite, text in rule["choices"].items():
            assert text in official[rule["section"]] and cite in desk.PROMPT
        assert rule["duty"]["text"] in official[rule["section"]]
    made_up = desk.decide(TEXT, reply(paragraph="1005.11(z)(9)"), RULES)["rule"]
    assert made_up["cite"] == "12 CFR 1005.11(a)(1)"
    assert desk.decide(TEXT, reply(label="none"), RULES)["rule"] is None


def test_question_switches_the_rule_and_the_paragraph():
    asked = desk.decide(TEXT, reply(sure=50), RULES)
    credit, bank = (desk.after_question(asked, card, RULES) for card in (True, False))
    assert (credit["section"], credit["rule"]["cite"], credit["route"]) == ("1026.13", "12 CFR 1026.13(a)(1)", "file")
    assert (bank["section"], bank["rule"]["cite"]) == ("1005.11", "12 CFR 1005.11(a)(1)(i)")


def test_only_earlier_and_other_complaints_are_shown():
    past = load(SITE / "past_cases.json")
    case = past[-1]
    shown = desk.PastCases(past).similar(case["text"], before="2025-10-01", skip=case["id"])
    assert len(shown) == 6 and all(row["date"] < "2025-10-01" for row in shown)


def test_third_final_test_is_fresh():
    third = load(DATA / "final3_cases.json")
    index = fetch_complaints.CopyIndex()
    for case in third:
        index.add(case["id"], case["narrative"])
    assert len(third) == 760 and min(case["date_received"] for case in third) >= "2026-03-01"
    assert not {case["id"] for case in third} & {case["id"] for case in load(SITE / "past_cases.json")}
    for split in ("dev", "final", "final2"):
        assert not {name for case in load(DATA / f"{split}_cases.json") for name in index.copies(case["narrative"])}
    assert all(index.copies(case["narrative"]) == [case["id"]] for case in third)


def test_same_share_ranking():
    rows = [(0.9, "a", True), (0.2, "b", False), (0.9, "c", True), (0.5, "d", False)]
    assert run_desk.filed_accuracy(rows, 0.5) == 1.0 and run_desk.filed_accuracy(rows, 1.0) == 0.5
    assert run_desk.filed_gain(rows, rows, [True] * 4, draws=50) == [0.0, 0.0]
