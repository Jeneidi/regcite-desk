"""Fetch the six sections from the official eCFR and mark the paragraph each kind of problem points to."""

from __future__ import annotations

import json
import sys
from pathlib import Path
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
        "default": ("(c)(1)", "(c) Time limits and extent of investigation"),
    }),
    "1026.13": ("Credit card billing errors rule", {
        "unauthorized": ("(a)(1)", "(1) A reflection on or with a periodic statement of an extension of credit that is not made to the consumer"),
        "wrong_amount": ("(a)(5)", "(5) A reflection on a periodic statement of a computational"),
        "not_as_agreed": ("(a)(3)", "(3) A reflection on or with a periodic statement of an extension of credit for property"),
        "not_credited": ("(a)(4)", "(4) A reflection on a periodic statement of the creditor's failure to credit"),
        "statement_missing": ("(a)(7)", "(7) The creditor's failure to mail"),
        "default": ("(f)", "(f) Procedures if different billing error"),
    }),
    "1002.9": ("Credit denial notice rule", {"default": ("(a)(2)", "(2) Content of notification when adverse action is taken")}),
    "1006.38": ("Debt collection disputes rule", {"default": ("(d)(2)", "(2) Response to disputes")}),
    "1022.43": ("Credit report disputes rule", {"default": ("(a)", "(a) General rule")}),
    "1024.35": ("Mortgage servicing errors rule", {"default": ("(e)(1)", "(e) Response to notice of error")}),
}


def main() -> None:
    import requests

    rules = []
    for section, (name, points) in SECTIONS.items():
        url = f"https://www.ecfr.gov/api/versioner/v1/full/{DATE}/title-12.xml?part={section.split('.')[0]}&section={section}"
        reply = requests.get(url, timeout=60, headers={"User-Agent": "research-client/1.0"})
        reply.raise_for_status()
        paragraphs = [clean_text("".join(p.itertext())) for p in ElementTree.fromstring(reply.content).findall(".//P")]
        pinpoints = {}
        for kind, (cite, start) in points.items():
            matches = [text for text in paragraphs if text.startswith(start)]
            if len(matches) != 1:
                raise RuntimeError(f"{section}{cite}: {len(matches)} paragraphs start with {start!r}")
            pinpoints[kind] = {"cite": f"12 CFR {section}{cite}", "text": matches[0]}
        rules.append({"section": section, "name": name, "url": f"https://www.ecfr.gov/on/{DATE}/title-12/section-{section}",
                      "pinpoints": pinpoints, "paragraphs": paragraphs})
    (ROOT / "site/data/rules.json").write_text(json.dumps(rules, indent=1, ensure_ascii=False) + "\n")
    print({rule["section"]: len(rule["paragraphs"]) for rule in rules})


if __name__ == "__main__":
    main()
