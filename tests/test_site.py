"""The browser copy of the decision code must agree with Python."""

import json
import shutil
import subprocess

import pytest

from scripts.run_triage import DATA, SITE
from src import triage


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_browser_and_python_agree():
    cases = json.loads((DATA / "dev_cases.json").read_text())
    runs = json.loads((DATA / "runs_dev.json").read_text())["version_2"]
    payload = [{"text": case["narrative"], "raw": runs[case["id"]]["raw"]} for case in cases]
    script = """
      const site = require('./site/app.js'), fs = require('fs');
      const model = JSON.parse(fs.readFileSync('site/data/model_card.json')), three = JSON.parse(fs.readFileSync('site/data/model_six_rules.json'));
      const rows = JSON.parse(fs.readFileSync(0)).map(({ text, raw }) => {
        const facts = site.parseFacts(raw);
        return [site.decide(facts, site.predict(model, text).credit_card).section, site.predict(three, text).none, site.wordsFound(facts.problem_words, text)];
      });
      console.log(JSON.stringify(rows));"""
    done = subprocess.run(["node", "-e", script], cwd=SITE.parents[1], input=json.dumps(payload), capture_output=True, text=True, check=True)
    card, three = triage.WordModel(SITE / "model_card.json"), triage.WordModel(SITE / "model_six_rules.json")
    for case, (section, none, words) in zip(cases, json.loads(done.stdout), strict=True):
        facts = triage.parse_facts(runs[case["id"]]["raw"])
        assert section == triage.decide(facts, card.predict(case["narrative"])["credit_card"])["section"]
        assert none == pytest.approx(three.predict(case["narrative"])["none"])
        assert words == triage.found(facts["problem_words"], case["narrative"])


def test_page_shows_the_saved_results():
    page, results = (SITE.parent / "index.html").read_text(), json.loads((SITE / "results.json").read_text())
    readme = (SITE.parents[1] / "README.md").read_text()
    for name in ("version_1", "version_1_forgiven", "version_2", "word_model", "bm25"):
        number = f"{results['systems'][name]['checked']['accuracy'] * 100:.1f}%"
        assert number in page and number in readme
    six = results["seven_way"]
    for value in (six["accuracy"], six["word_model_accuracy"]):
        assert f"{value * 100:.1f}%" in page and f"{value * 100:.1f}%" in readme
    assert "\u2014" not in page + readme
