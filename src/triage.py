"""Version 2: Claude reads the facts, code picks the rule.

Claude never names a regulation. It says what kind of account is involved, what went wrong and
how the money moved, and copies the words that show it. The table in decide() turns those facts
into a section, and pinpoint() picks the exact paragraph from the official text.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

from src.llm import read_json

ROOT = Path(__file__).resolve().parents[1]
MODEL = "claude-haiku-5-5"
NONE = "none"
SURE = 0.8  # below this chance, a guessed account type goes to a person (chosen on development cases)

ACCOUNTS = ("deposit", "prepaid", "app_balance", "credit_card", "mortgage", "other_loan", "not_stated", "other")
PROBLEMS = ("money_dispute", "credit_refused_or_cut", "debt_disputed", "credit_report_wrong", "mortgage_servicing", "other")
KINDS = ("unauthorized", "wrong_amount", "not_as_agreed", "not_credited", "statement_missing", "dispute_handling", "none")
METHODS = ("card", "electronic", "cash_machine", "paper_check", "bank_wire", "crypto", "remittance", "not_stated")

SYSTEM = (ROOT / "site/data/facts_prompt.txt").read_text().strip()  # the browser demo reads the same file


def phrases(text: str) -> set[str]:
    """One- and two-word phrases. The browser demo uses the same rule."""
    words = [word for word in re.findall(r"[a-z]+", text.lower()) if not re.fullmatch(r"x{2,}", word) and len(word) > 1]
    return set(words) | {f"{a} {b}" for a, b in zip(words, words[1:])}


class WordModel:
    def __init__(self, path: Path):
        saved = json.loads(path.read_text())
        self.classes, self.bias, self.weights = saved["classes"], saved["bias"], saved["weights"]

    def predict(self, text: str) -> dict[str, float]:
        totals = list(self.bias)
        for phrase in phrases(text):
            for i, weight in enumerate(self.weights.get(phrase, ())):
                totals[i] += weight
        if len(totals) == 1:
            second = 1 / (1 + math.exp(-totals[0]))
            return {self.classes[0]: 1 - second, self.classes[1]: second}
        top = max(totals)
        scores = [math.exp(total - top) for total in totals]
        return {name: score / sum(scores) for name, score in zip(self.classes, scores)}


def parse_facts(raw: str) -> dict:
    facts = read_json(raw)
    # Claude sometimes files a kind of money dispute under "problem". The meaning is the same.
    if facts.get("problem") in KINDS[:-1]:
        facts["kind"], facts["problem"] = facts["problem"], "money_dispute"
    facts["kind"] = facts.get("kind") or "none"  # only picks the paragraph, so a blank is harmless
    for field, allowed in (("problem", PROBLEMS), ("account", ACCOUNTS), ("method", METHODS), ("kind", KINDS)):
        if facts.get(field) not in allowed:
            raise ValueError(f"{field} is {facts.get(field)!r}")
    return {key: str(facts.get(key, "")) for key in ("wants", "problem", "problem_words", "account", "account_words", "method", "kind")}


def found(words: str, narrative: str) -> bool:
    def flat(text):
        return re.sub(r"\W+", " ", text.lower()).strip()
    return bool(flat(words)) and flat(words) in flat(narrative)


def decide(facts: dict, credit_card_chance: float) -> dict:
    """Turn facts into a section. account_guessed marks answers that rest on the word model."""
    problem, account = facts["problem"], facts["account"]
    direct = {"credit_refused_or_cut": "1002.9", "debt_disputed": "1006.38", "credit_report_wrong": "1022.43",
              "mortgage_servicing": "1024.35", "other": NONE}
    if problem in direct:
        return {"section": direct[problem], "account_guessed": False}
    if account == "credit_card":
        return {"section": "1026.13", "account_guessed": False}
    if account == "mortgage":
        return {"section": "1024.35", "account_guessed": False}
    if facts["method"] in ("paper_check", "bank_wire", "crypto", "remittance") or account == "other_loan":
        return {"section": NONE, "account_guessed": False}
    if account in ("deposit", "prepaid", "app_balance"):
        return {"section": "1005.11", "account_guessed": False}
    return {"section": "1026.13" if credit_card_chance >= 0.5 else "1005.11", "account_guessed": True,
            "guess_chance": round(max(credit_card_chance, 1 - credit_card_chance), 3)}


def user_prompt(narrative: str) -> str:
    return f"COMPLAINT:\n{narrative[:6000]}"


def pinpoint(section: str, kind: str, rules: list[dict]) -> dict | None:
    """The exact official paragraph for this section and kind of problem."""
    if section == NONE:
        return None
    points = next(rule for rule in rules if rule["section"] == section)["pinpoints"]
    return points.get(kind, points["default"])


def triage(narrative: str, raw: str, card_model: WordModel, rules: list[dict]) -> dict:
    """Full answer for one complaint, from Claude's raw reply. An unreadable reply is an error, never a guess."""
    try:
        facts = parse_facts(raw)
    except ValueError as problem:
        return {"section": "error", "needs_person": True, "why_person": f"Unreadable reply: {problem}"}
    answer = decide(facts, card_model.predict(narrative)["credit_card"])
    quoted = found(facts["problem_words"], narrative)
    why = ""
    if answer.get("guess_chance", 1) < SURE:
        why = "The complaint does not say if this is a credit card or a bank account."
    elif not quoted:
        why = "The quoted words were not found in the complaint."
    return {**answer, "facts": facts, "words_found": quoted, "needs_person": bool(why), "why_person": why,
            "rule": pinpoint(answer["section"], facts["kind"], rules)}
