"""The browser copy of the decision code must agree with Python."""

import json
import shutil
import subprocess

import pytest

from scripts.run_triage import DATA, SITE, load
from src import desk, triage


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_browser_and_python_agree():
    cases, runs = load(DATA / "final3_cases.json"), load(DATA / "runs_final3.json")["desk"]
    payload = [{"text": case["narrative"], "raw": runs[case["id"]]["raw"]} for case in cases]
    script = """
      const site = require('./site/app.js'), fs = require('fs');
      const json = (name) => JSON.parse(fs.readFileSync('site/data/' + name));
      const words = json('model_six_rules.json'), rules = json('rules.json');
      console.log(JSON.stringify(JSON.parse(fs.readFileSync(0)).map(({ text, raw }) => {
        const answer = site.decide(text, raw, rules);
        return { answer, credit: site.afterQuestion(answer, true, rules).rule.cite, bank: site.afterQuestion(answer, false, rules).rule.cite,
          none: site.predict(words, text).none, prompt: site.userPrompt(text) };
      })));"""
    done = subprocess.run(["node", "-e", script], cwd=SITE.parents[1], input=json.dumps(payload), capture_output=True, text=True, check=True)
    words, rules = triage.WordModel(SITE / "model_six_rules.json"), load(SITE / "rules.json")
    for case, page in zip(cases, json.loads(done.stdout), strict=True):
        text = case["narrative"]
        answer = desk.decide(text, runs[case["id"]]["raw"], rules)
        assert page["answer"] == {key: answer[key] for key in page["answer"]}
        assert [page["credit"], page["bank"]] == [desk.after_question(answer, card, rules)["rule"]["cite"] for card in (True, False)]
        assert page["none"] == pytest.approx(words.predict(text)["none"])
        assert page["prompt"] == triage.user_prompt(text)


def test_page_and_readme_show_the_saved_results():
    page, readme = (SITE.parent / "index.html").read_text(), (SITE.parents[1] / "README.md").read_text()
    result = load(SITE / "results.json")["desk"]
    asked = result["with_question"]
    numbers = [result["systems"][name]["correct"] / result["cases"] for name in ("desk", "plain_prompt", "version_2", "word_model")]
    for value in [*numbers, asked["filed_share"], asked["filed_accuracy"], asked["over_version_2"]["same_share_accuracy"]]:
        assert f"{value * 100:.1f}%" in page and f"{value * 100:.1f}%" in readme
    first = load(SITE / "results.json")["version_1_added_later"]
    for value in (first["desk"]["accuracy"], first["version_1_forgiven"]["accuracy"]):
        assert f"{value * 100:.1f}%" in page and f"{value * 100:.1f}%" in readme
    gain = result["gain"]["over_version_2"]
    assert f"{result['systems']['plain_prompt']['payment_rules_accuracy'] * 100:.1f}%" in page
    for text in (page, readme):
        assert f"{gain['all'] * 100:.1f} points better" in text and "{:.1f} to {:.1f}".format(*(100 * end for end in gain["all_interval"])) in text
        assert f"{first['version_1_forgiven']['gain'] * 100:.1f} points" in text
        assert f"{result['version_2_top_score']['cases']} of " in text
    assert "\u2014" not in page + readme


def test_page_opens_on_a_filed_correct_example():
    first = load(SITE / "examples.json")[0]
    assert first["route"] == "file" and first["section"] == first["checked"] != "none"
