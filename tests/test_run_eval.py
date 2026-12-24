import json
import shutil
import subprocess
from unittest.mock import Mock, patch

import pytest

from scripts import run_eval as runner
from src.regcite import RegulationIndex, evaluate, load_json


RULES = load_json(runner.DATA / "regulations.json")
CASE = {"id": "a", "narrative": "account", "gold_section": "none", "product": "SECRET", "issue": "LABEL"}


def test_narrative_only():
    prompt = runner.prompt_for(CASE, RULES)
    assert prompt == runner.prompt_for({"narrative": "account"}, RULES)
    assert "Complaint narrative: account" in prompt
    assert "SECRET" not in prompt and "LABEL" not in prompt


def test_no_recall_at_three():
    index = RegulationIndex(RULES)
    assert len(index.retrieve("", top_k=3)) == len(RULES) == 2
    run = {"id": "a", "answer": {"section": "none", "quote": "", "reason": ""},
           "valid": True, "latency_ms": 1, "retrieved": index.retrieve("")}
    assert "retrieval_recall_at_3" not in evaluate([CASE], [run], index)


def test_full_sections():
    prompt = runner.prompt_for(CASE, RULES)
    for rule in RULES:
        assert "SECTION " + rule["section"] + "\n" + "\n".join(rule["paragraphs"]) in prompt


def test_cache_key():
    prompt = runner.prompt_for(CASE, RULES)
    key = runner.cache_key(prompt, "model")
    assert key != runner.cache_key(prompt, "other")
    assert key != runner.cache_key(prompt + " extra", "model")
    changed = [dict(RULES[0], paragraphs=["updated"]), RULES[1]]
    assert key != runner.cache_key(runner.prompt_for(CASE, changed), "model")


@pytest.mark.parametrize("raw", [
    "garbage", '[]', '{"section":"none"}',
    '{"section":"none","quote":"bad","reason":""}',
    '{"section":"1026.13","quote":"made up","reason":""}',
])
def test_errors_are_wrong(raw):
    run = runner.score_response(raw, RULES)
    metrics = evaluate([CASE], [dict(run, id="a", latency_ms=1)], RegulationIndex(RULES))
    assert metrics["agent_accuracy"] == 0
    assert metrics["failures"] == 1
    assert metrics["rows"][0]["predicted"] == "error"
    assert metrics["verbatim_quote_total"] == 1
    assert metrics["verbatim_quote_rate"] == 0


def cli(payload):
    return subprocess.CompletedProcess([], 0, stdout=json.dumps(payload), stderr="")


@patch("time.sleep")
@patch("subprocess.run")
def test_retry(run, sleep):
    run.side_effect = [subprocess.TimeoutExpired("claude", 90), cli({"is_error": True, "result": "busy"}),
                       cli({"result": "bad JSON"})]
    raw, latency = runner.run_claude("prompt")
    assert raw == "bad JSON" and latency >= 0
    assert run.call_count == 3
    assert all(0 < call.kwargs["timeout"] <= 120 for call in run.call_args_list)
    assert runner.MODEL in run.call_args.args[0]


@patch("time.sleep")
@patch("subprocess.run")
def test_retry_limit(run, sleep):
    run.side_effect = subprocess.CalledProcessError(1, "claude")
    with pytest.raises(subprocess.CalledProcessError):
        runner.run_claude("prompt")
    assert run.call_count == 3


def test_live_prompt_matches_evaluation():
    if not shutil.which("node"):
        pytest.skip("Live prompt comparison needs Node.js")
    app = (runner.ROOT / "site/app.js").read_text().removesuffix("boot();\n")
    script = app + f"process.stdout.write(promptFor('account', {json.dumps(RULES)}));"
    assert subprocess.check_output(["node", "-e", script], text=True) == runner.prompt_for(CASE, RULES)


@patch("time.sleep")
@patch("subprocess.run")
def test_bad_envelope_is_retried(run, sleep):
    run.side_effect = [cli({}), cli({"result": "wrong", "modelUsage": {"other": {}}}),
                       cli({"result": "ok", "modelUsage": {runner.MODEL: {}}})]
    assert runner.run_claude("prompt")[0] == "ok"


def test_cached_run(monkeypatch):
    data = {"eval_cases.json": [CASE], "regulations.json": RULES}
    output = Mock()
    output.exists.side_effect = lambda: output.write_text.called
    output.read_text.side_effect = lambda: output.write_text.call_args.args[0]
    monkeypatch.setattr(runner, "RESULTS", output)
    monkeypatch.setattr(runner, "load_json", lambda path: json.loads(output.read_text()) if path is output else data[path.name])
    with patch("subprocess.run", return_value=cli({"result": "bad JSON"})) as call:
        runner.main()
        runner.main()
        assert call.call_count == 1
        row, = json.loads(output.read_text())
        assert row["raw"] == "bad JSON" and row["answer"] is None and not row["valid"]
        data["regulations.json"] = [dict(RULES[0], paragraphs=["changed"]), RULES[1]]
        runner.main()
        assert call.call_count == 2


def test_fenced_json():
    raw = '```json\n{"section":"none","quote":"","reason":"no match"}\n```'
    assert runner.score_response(raw, RULES)["valid"]
    assert not runner.score_response("comment\n" + raw, RULES)["valid"]
    assert not runner.score_response("```json\nbroken\n```", RULES)["valid"]


def test_published_results():
    cases = load_json(runner.DATA / "eval_cases.json")
    runs = load_json(runner.RESULTS)
    original = load_json(runner.DATA / "agent_runs.json")
    ids = [case["id"] for case in cases]
    assert len(set(ids)) == len(ids) == 60
    assert [row["id"] for row in original] == [row["id"] for row in runs] == ids
    for case, row in zip(cases, runs):
        assert row["model"] == runner.MODEL
        assert row["cache_hash"] == runner.cache_key(runner.prompt_for(case, RULES), runner.MODEL)
        assert runner.score_response(row["raw"], RULES) == {
            key: row[key] for key in ("answer", "valid", "validation")
        }

    index = RegulationIndex(RULES)
    current = evaluate(cases, runs, index)
    earlier = evaluate(cases, original, index)
    assert (current["agent_accuracy"], current["failures"]) == (35 / 60, 0)
    assert (earlier["agent_accuracy"], earlier["failures"]) == (45 / 60, 1)
    assert (current["verbatim_quote_count"], current["verbatim_quote_total"]) == (24, 24)
    assert (earlier["verbatim_quote_count"], earlier["verbatim_quote_total"]) == (29, 30)
    assert current["baseline_accuracy"] == 21 / 60
    assert current["baseline_threshold0_accuracy"] == 20 / 60
    assert current["baseline_tuned_threshold"] == 17.42344988843139
    fenced = {row["id"] for row in runs if row["raw"].startswith("```json")}
    assert len(fenced) == 8
    assert sum(row["gold"] == row["predicted"] for row in current["rows"]
               if row["id"] not in fenced) == 30
