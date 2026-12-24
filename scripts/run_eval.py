"""Run the narrative-only classifier over the 60 category-labeled CFPB cases."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.regcite import RegulationIndex, evaluate, load_json, parse_answer, validate_answer


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "site" / "data"
RESULTS = DATA / "narrative_runs.json"
MODEL = "claude-haiku-5-5"


def cache_key(prompt: str, model: str) -> str:
    return hashlib.sha256(json.dumps([model, prompt]).encode()).hexdigest()


def prompt_for(case: dict, regulations: list[dict]) -> str:
    candidates = "\n\n".join(
        f"SECTION {regulation['section']}\n{chr(10).join(regulation['paragraphs'])}" for regulation in regulations
    )
    return f"""You are a compliance triage assistant. You are not a lawyer and must not invent a rule.
Return only one JSON object with exactly these keys: section, quote, reason.
section must be exactly 1005.11, 1026.13, or none.
Use only the candidate eCFR paragraphs below. Choose 1005.11 only when the complaint clearly describes an electronic fund transfer or account error. Choose 1026.13 only when it clearly describes a credit card billing error. Otherwise choose none.
When citing a section, copy one complete sentence or paragraph exactly from that candidate text, including punctuation. When refusing, quote must be the empty string.
Complaint narrative: {case['narrative']}

Candidate eCFR text:
{candidates}
"""


def run_claude(prompt: str) -> tuple[str, float]:
    for attempt in range(3):
        started = time.perf_counter()
        try:
            result = subprocess.run(
                ["claude", "-p", "--model", MODEL, "--output-format", "json",
                 "--no-session-persistence", "--strict-mcp-config", "--tools", "", "--", prompt],
                cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                check=True, timeout=90,
            )
            envelope = json.loads(result.stdout)
            if (not isinstance(envelope, dict) or envelope.get("is_error")
                    or envelope.get("subtype", "success") != "success"
                    or not isinstance(envelope.get("result"), str)):
                raise ValueError("Claude CLI returned an error or incomplete envelope")
            if "modelUsage" in envelope and MODEL not in envelope["modelUsage"]:
                raise ValueError("Requested model missing from Claude CLI usage")
            return envelope["result"], round((time.perf_counter() - started) * 1000, 2)
        except (subprocess.SubprocessError, ValueError):
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)


def score_response(raw: str, regulations: list[dict]) -> dict:
    # The original runner accepted JSON inside Markdown fences.
    raw = raw.strip()
    if raw.startswith("```json\n") and raw.endswith("\n```"):
        raw = raw[8:-4]
    try:
        answer = parse_answer(raw)
    except ValueError as error:
        return {"answer": None, "valid": False, "validation": str(error)}
    valid, validation = validate_answer(answer, regulations)
    return {"answer": answer.model_dump(), "valid": valid, "validation": validation}


def main() -> None:
    cases = load_json(DATA / "eval_cases.json")
    regulations = load_json(DATA / "regulations.json")
    cache = {row["cache_hash"]: row for row in load_json(RESULTS)} if RESULTS.exists() else {}

    def classify(case):
        prompt = prompt_for(case, regulations)
        key = cache_key(prompt, MODEL)
        if key in cache:
            row = cache[key]
        else:
            raw, latency_ms = run_claude(prompt)
            row = {"cache_hash": key, "model": MODEL, "recorded_date": str(date.today()),
                   "raw": raw, "latency_ms": latency_ms}
        return {**row, "id": case["id"], **score_response(row["raw"], regulations)}

    runs = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        for run in pool.map(classify, cases):
            runs.append(run)
            print(f"{len(runs):02d}/{len(cases)} {run['id']} valid={run['valid']}", flush=True)
    metrics = evaluate(cases, runs, RegulationIndex(regulations))
    RESULTS.write_text(json.dumps(runs, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({key: metrics[key] for key in metrics if key != "rows"}, indent=2))


if __name__ == "__main__":
    main()
