import json

import pytest

from scripts import fetch_complaints, run_triage
from src import triage
from src.llm import read_json

RULES = json.loads((run_triage.SITE / "rules.json").read_text())
CARD = triage.WordModel(run_triage.SITE / "model_card.json")


def reply(**changes):
    facts = {"wants": "money back", "problem": "money_dispute", "problem_words": "I never made this charge",
             "account": "not_stated", "account_words": "", "method": "card", "kind": "unauthorized"}
    return json.dumps(facts | changes)


@pytest.mark.parametrize("changes,section", [
    ({"account": "credit_card"}, "1026.13"),
    ({"account": "deposit"}, "1005.11"),
    ({"account": "app_balance", "method": "electronic"}, "1005.11"),
    ({"account": "deposit", "method": "bank_wire"}, "none"),
    ({"account": "deposit", "method": "paper_check"}, "none"),
    ({"account": "credit_card", "method": "paper_check"}, "1026.13"),
    ({"account": "mortgage"}, "1024.35"),
    ({"account": "other_loan"}, "none"),
    ({"problem": "debt_disputed"}, "1006.38"),
    ({"problem": "credit_report_wrong"}, "1022.43"),
    ({"problem": "credit_refused_or_cut"}, "1002.9"),
    ({"problem": "other"}, "none"),
])
def test_facts_to_section(changes, section):
    answer = triage.decide(triage.parse_facts(reply(**changes)), 0.9)
    assert answer == {"section": section, "account_guessed": False}


def test_unstated_account_uses_the_word_model_and_unsure_ones_go_to_a_person():
    facts = triage.parse_facts(reply())
    assert triage.decide(facts, 0.9)["section"] == "1026.13"
    assert triage.decide(facts, 0.1)["section"] == "1005.11"

    class Unsure:
        def predict(self, text):
            return {"credit_card": 0.6}
    assert triage.triage("I never made this charge", reply(), Unsure(), RULES)["needs_person"]


def test_every_rule_quote_is_in_the_official_section():
    for rule in RULES:
        assert "default" in rule["pinpoints"]
        for point in rule["pinpoints"].values():
            assert point["text"] in rule["paragraphs"]
            assert point["cite"].startswith(f"12 CFR {rule['section']}(")


def test_words_missing_from_the_complaint_are_flagged():
    answer = triage.triage("Something else entirely.", reply(account="credit_card"), CARD, RULES)
    assert answer["section"] == "1026.13" and answer["needs_person"] and not answer["words_found"]
    assert not triage.found("", "anything")


@pytest.mark.parametrize("raw", ["no json", "[]", '{"problem": "nonsense"}', reply(account="spaceship")])
def test_unreadable_reply_is_an_error(raw):
    assert triage.triage("text", raw, CARD, RULES)["section"] == "error"
    assert run_triage.three("error") == "error"


def test_reply_quirks():
    assert triage.parse_facts(reply(problem="not_credited", kind=""))["problem"] == "money_dispute"
    assert read_json('```json\n{"a": 1}\n```') == {"a": 1}


def test_splits_do_not_overlap_and_final_is_later():
    dev, final = (json.loads((run_triage.DATA / f"{name}_cases.json").read_text()) for name in ("dev", "final"))
    assert max(c["date_received"] for c in dev) < min(c["date_received"] for c in final)
    prints = [fetch_complaints.fingerprint(c["narrative"]) for c in dev + final]
    assert len(prints) == len(set(prints)) == 940


def test_second_final_test_is_fresh():
    dev, first, second = (json.loads((run_triage.DATA / f"{name}_cases.json").read_text()) for name in ("dev", "final", "final2"))
    index = fetch_complaints.CopyIndex()
    for case in second:
        index.add(case["id"], case["narrative"])
    assert max(c["date_received"] for c in dev) < min(c["date_received"] for c in second)
    assert not {name for case in dev + first for name in index.copies(case["narrative"])}
    assert all(set(index.copies(case["narrative"])) <= {case["id"]} for case in second)
    assert len(second) == 910


def test_copy_index_finds_edited_letters():
    index = fetch_complaints.CopyIndex()
    index.add("a", "I am writing to dispute a charge on my account that I never made with XXXX in March.")
    assert index.copies("Hello. I am writing to dispute a charge on my account that I never made, thank you.") == ["a"]
    assert index.copies("The mortgage servicer lost my escrow payment and will not answer the phone.") == []


def test_prompt_hides_the_answer_key():
    final = json.loads((run_triage.DATA / "final_cases.json").read_text())
    case = final[0]
    assert triage.user_prompt(case["narrative"]) == f"COMPLAINT:\n{case['narrative'][:6000]}"
    assert "1005" not in triage.SYSTEM and "1026" not in triage.SYSTEM


def test_interval_is_paired_and_ordered():
    low, high = run_triage.interval([[1.0], [0.0], [1.0], [1.0]] * 25, draws=500)
    assert low < 0.75 < high
