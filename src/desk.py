"""Version 3: one read, six decided cases beside it, and three ways out.

Claude reads the complaint next to the most similar complaints a reviewer has already decided. It
names a section, a paragraph, the next best section and how sure it is, and copies the words that
show the problem. Code checks the words, looks up the official paragraph and chooses the route:
  file    sure enough to open the case under that section
  ask     only the kind of account is missing, so ask the customer one question
  person  a reviewer decides, with both candidates on screen
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from rank_bm25 import BM25Okapi

from src.llm import read_json
from src.triage import NONE, found

ROOT = Path(__file__).resolve().parents[1]
PROMPT = (ROOT / "site/data/desk_prompt.txt").read_text().strip()  # the browser demo reads the same file
SECTIONS = ("1005.11", "1026.13", "1002.9", "1006.38", "1022.43", "1024.35", NONE)
PAYMENT = {"1005.11", "1026.13"}
FILE_AT = 60  # chosen on development cases
SHOWN = 6
QUESTION = "Is this a credit card, or a bank account, debit card or payment app?"


def tokens(text: str) -> list[str]:
    return re.findall(r"[a-z]{2,}", re.sub(r"x{2,}", "", text.lower()))


def past_case(case: dict, label: dict) -> dict:
    """What the desk keeps of a decided complaint. The end is kept apart because long ones are cut in the middle."""
    text = case["narrative"]
    return {"id": case["id"], "date": case["date_received"], "text": text[:1500], "end": text[-150:] if len(text) > 500 else "",
            "answer": label["label"], "why": label["why"]}


class PastCases:
    def __init__(self, cases: list[dict]):
        self.cases = cases
        self.index = BM25Okapi([tokens(case["text"]) for case in cases])

    def similar(self, narrative: str, before: str = "9999", skip: str = "") -> list[dict]:
        """The decided complaints with the most words in common, received before this one."""
        scores = self.index.get_scores(list(dict.fromkeys(tokens(narrative[:1500]))))
        order = sorted(range(len(self.cases)), key=lambda i: -scores[i])
        return [self.cases[i] for i in order if self.cases[i]["date"] < before and self.cases[i]["id"] != skip][:SHOWN]


def user_prompt(narrative: str, similar: list[dict]) -> str:
    shown = [f"PAST COMPLAINT: {case['text'][:350] + ' ... ' + case['end'] if case['end'] else case['text']}\nANSWER: {case['answer']}. {case['why']}"
             for case in similar]
    return "\n\n".join([*shown, f"COMPLAINT:\n{narrative[:6000]}"])


def section_in(value: object) -> str:
    """"1026.13 (Regulation Z)" and "1026.13(a)(3)" both mean 1026.13. Anything outside the list is empty."""
    match = re.match(r"\d{4}\.\d+|none", str(value).strip().lower())
    return match.group() if match and match.group() in SECTIONS else ""


def decide(narrative: str, raw: str, rules: list[dict]) -> dict:
    """Full answer for one complaint, from Claude's raw reply. An unreadable reply goes to a person, never a guess."""
    try:
        reply = read_json(raw)
        section, second, sure = section_in(reply.get("label")), section_in(reply.get("second")), float(reply.get("sure"))
        if not section or not 0 <= sure <= 100:
            raise ValueError("no valid section or chance")
    except (ValueError, TypeError) as problem:
        return {"section": "error", "second": "", "sure": 0, "route": "person", "why_person": f"Unreadable reply: {problem}"}
    words = str(reply.get("words", ""))
    checked = found(words, narrative)
    if sure >= FILE_AT and checked:
        route = "file"
    elif {section, second} == PAYMENT:
        route = "ask"
    else:
        route = "person"
    return {"section": section, "second": second if second != section else "", "sure": round(sure), "route": route,
            "why_person": "" if checked else "The quoted words were not found in the complaint.",
            "words": words, "words_found": checked, "wants": str(reply.get("wants", "")), "account": str(reply.get("account", "")),
            "why": str(reply.get("why", "")), "rule": paragraph(section, str(reply.get("paragraph", "")), rules)}


def paragraph(section: str, cite: str, rules: list[dict]) -> dict | None:
    """The official text of the paragraph Claude pointed to. An unknown citation falls back to the general one."""
    if section == NONE:
        return None
    rule = next(rule for rule in rules if rule["section"] == section)
    default = list(rule["choices"])[-1]
    cite = cite.strip().removeprefix("12 CFR ")
    cite = cite if cite in rule["choices"] else default
    return {"cite": f"12 CFR {cite}", "text": rule["choices"][cite]}


def after_question(answer: dict, credit_card: bool, rules: list[dict]) -> dict:
    """The answer once the customer has said which kind of account it is."""
    section = "1026.13" if credit_card else "1005.11"
    rule = answer["rule"] if answer["section"] == section else None
    if not rule:  # "not authorized by the customer" exists in both rules, everything else falls back to the general paragraph
        same = answer["rule"] and answer["rule"]["cite"].endswith(("1005.11(a)(1)(i)", "1026.13(a)(1)"))
        rule = paragraph(section, ("1026.13(a)(1)" if credit_card else "1005.11(a)(1)(i)") if same else "", rules)
    return {**answer, "section": section, "second": "", "route": "file", "rule": rule}
