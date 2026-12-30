"""Fetch the six sections from the official eCFR and mark the paragraph each kind of problem points to."""

from __future__ import annotations

import gzip
import json
import re
import sys
from pathlib import Path
from urllib.request import Request, urlopen
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.prepare_data import clean_text

DATE = "2026-12-01"
# kind of problem -> (citation, how the official paragraph starts). "default" covers the rest.
SECTIONS = {
    "1005.11": ("Debit card and transfer errors rule", {
        "unauthorized": ("(a)(1)(i)", "(i) An unauthorized electronic fund transfer"),
        "wrong_amount": ("(a)(1)(ii)", "(ii) An incorrect electronic fund transfer"),
        "not_credited": ("(a)(1)(ii)", "(ii) An incorrect electronic fund transfer"),
        "statement_missing": ("(a)(1)(iii)", "(iii) The omission of an electronic fund transfer"),
        "default": ("(a)(1)", "(a) Definition of error"),
    }),
    "1026.13": ("Credit card billing errors rule", {
        "unauthorized": ("(a)(1)", "(1) A reflection on or with a periodic statement of an extension of credit that is not made to the consumer"),
        "wrong_amount": ("(a)(5)", "(5) A reflection on a periodic statement of a computational"),
        "not_as_agreed": ("(a)(3)", "(3) A reflection on or with a periodic statement of an extension of credit for property"),
        "not_credited": ("(a)(4)", "(4) A reflection on a periodic statement of the creditor's failure to credit"),
        "statement_missing": ("(a)(7)", "(7) The creditor's failure to mail"),
        "default": ("(a)", "(a) Definition of billing error"),
    }),
    "1002.9": ("Credit denial notice rule", {"default": ("(a)(2)", "(2) Content of notification when adverse action is taken")}),
    "1006.38": ("Debt collection disputes rule", {"default": ("(d)(2)", "(2) Response to disputes")}),
    "1022.43": ("Credit report disputes rule", {"default": ("(a)", "(a) General rule")}),
    "1024.35": ("Mortgage servicing errors rule", {"default": ("(e)(1)", "(e) Response to notice of error")}),
}

# Version 3 lets Claude pick one of these paragraphs: citation -> its place in the official section. The last is the general one.
CHOICES = {
    "1005.11": {"(a)(1)(i)": 1, "(a)(1)(ii)": 2, "(a)(1)(iii)": 3, "(a)(1)(iv)": 4, "(a)(1)(v)": 5, "(a)(1)(vii)": 7, "(a)(1)": 0},
    "1026.13": {"(a)(1)": 1, "(a)(3)": 3, "(a)(4)": 4, "(a)(5)": 5, "(a)(6)": 6, "(a)(7)": 7, "(a)": 0},
    "1002.9": {"(a)(1)(i)": 1, "(a)(2)(i)": 6, "(a)(1)(iii)": 3, "(a)(2)": 5},
    "1006.38": {"(c)": 7, "(d)(2)": 11},
    "1022.43": {"(a)(1)": 1, "(a)(2)": 2, "(a)(3)": 3, "(a)(4)": 4},
    "1024.35": {f"(b)({i})": i + 1 for i in range(1, 12)},
}

# What the company must do once it hears of the problem. Shown when no paragraph was picked.
DUTY = {"1005.11": ("(c)(1)", 18), "1026.13": ("(c)(2)", 13), "1002.9": ("(a)(1)", 0), "1006.38": ("(d)(2)", 11),
        "1022.43": ("(e)(1)", 23), "1024.35": ("(e)(1)(i)", 15)}


def choices(section: str, paragraphs: list[str]) -> dict[str, str]:
    out = {}
    for cite, place in CHOICES[section].items():
        last = re.findall(r"\(\w+\)", cite)[-1]
        if last not in paragraphs[place].split(" The ")[0]:
            raise RuntimeError(f"{section}{cite} does not start with {last}")
        out[section + cite] = paragraphs[place]
    return out


def main() -> None:
    rules = []
    for section, (name, points) in SECTIONS.items():
        url = f"https://www.ecfr.gov/api/versioner/v1/full/{DATE}/title-12.xml?part={section.split('.')[0]}&section={section}"
        with urlopen(Request(url, headers={"User-Agent": "research-client/1.0", "Accept-Encoding": "gzip"}), timeout=60) as reply:
            page = gzip.decompress(reply.read())
        paragraphs = [clean_text("".join(p.itertext())) for p in ElementTree.fromstring(page).findall(".//P")]
        pinpoints = {}
        for kind, (cite, start) in points.items():
            matches = [text for text in paragraphs if text.startswith(start)]
            if len(matches) != 1:
                raise RuntimeError(f"{section}{cite}: {len(matches)} paragraphs start with {start!r}")
            pinpoints[kind] = {"cite": f"12 CFR {section}{cite}", "text": matches[0]}
        rules.append({"section": section, "name": name, "url": f"https://www.ecfr.gov/on/{DATE}/title-12/section-{section}",
                      "pinpoints": pinpoints, "choices": choices(section, paragraphs), "duty": {"cite": f"12 CFR {section}{DUTY[section][0]}", "text": paragraphs[DUTY[section][1]]}, "paragraphs": paragraphs})
    (ROOT / "site/data/rules.json").write_text(json.dumps(rules, indent=1, ensure_ascii=False) + "\n")
    print({rule["section"]: len(rule["paragraphs"]) for rule in rules})


if __name__ == "__main__":
    main()
