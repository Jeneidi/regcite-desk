"""The browser copy of the decision code must agree with Python."""

import json
import shutil
import subprocess

import pytest

from scripts import run_desk
from scripts.run_triage import DATA, SITE, load
from src import desk, triage


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_browser_and_python_agree():
    cases, runs = run_desk.load_split("check")[0], load(DATA / "runs_check.json")["version_3"]
    payload = [{"id": case["id"], "date": case["date_received"], "text": case["narrative"], "raw": runs[case["id"]]["raw"]} for case in cases]
    script = """
      const site = require('./site/app.js'), fs = require('fs');
      const json = (name) => JSON.parse(fs.readFileSync('site/data/' + name));
      const words = json('model_six_rules.json'), rules = json('rules.json'), past = site.indexPast(json('past_cases.json'));
      console.log(JSON.stringify(JSON.parse(fs.readFileSync(0)).map(({ id, date, text, raw }) => {
        const answer = site.decide(text, raw, rules);
        return { answer, credit: site.afterQuestion(answer, true, rules).rule.cite, bank: site.afterQuestion(answer, false, rules).rule.cite,
          none: site.predict(words, text).none, prompt: site.userPrompt(text, site.similar(past, text, date, id)) };
      })));"""
    done = subprocess.run(["node", "-e", script], cwd=SITE.parents[1], input=json.dumps(payload), capture_output=True, text=True, check=True)
    words, rules, past = triage.WordModel(SITE / "model_six_rules.json"), load(SITE / "rules.json"), desk.PastCases(load(SITE / "past_cases.json"))
    for case, page in zip(cases, json.loads(done.stdout), strict=True):
        text = case["narrative"]
        answer = desk.decide(text, runs[case["id"]]["raw"], rules)
        assert page["answer"] == {key: answer[key] for key in page["answer"]}
        assert [page["credit"], page["bank"]] == [desk.after_question(answer, card, rules)["rule"]["cite"] for card in (True, False)]
        assert page["none"] == pytest.approx(words.predict(text)["none"])
        assert page["prompt"] == desk.user_prompt(text, past.similar(text, case["date_received"], case["id"]))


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
