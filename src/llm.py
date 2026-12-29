"""One cached call to Claude through the logged-in Claude Code CLI. No API key."""

from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

_lock = threading.Lock()


def ask(system: str, user: str, model: str, attempts: int = 4) -> dict:
    for attempt in range(attempts):
        try:
            with tempfile.TemporaryDirectory() as empty:
                done = subprocess.run(
                    ["claude", "-p", "--model", model, "--output-format", "json", "--no-session-persistence",
                     "--setting-sources", "", "--strict-mcp-config", "--tools", "", "--system-prompt", system, "--", user],
                    cwd=empty, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=True, timeout=240)
            reply = json.loads(done.stdout)
            if reply.get("is_error") or not isinstance(reply.get("result"), str):
                raise ValueError("Claude CLI returned an error")
            if model not in reply.get("modelUsage", {}):
                raise ValueError("a different model answered")
            return {"raw": reply["result"], "cost_usd": reply["total_cost_usd"], "ms": reply["duration_ms"]}
        except (subprocess.SubprocessError, ValueError):
            if attempt == attempts - 1:
                raise
            time.sleep(5 * 2 ** attempt)


def run_all(jobs: list[tuple[str, str, str]], model: str, cache_path: Path, workers: int = 4) -> dict[str, dict]:
    """jobs are (case id, system, user). Answers land in a JSONL cache as they arrive, so a stop can resume."""
    cache = {}
    if cache_path.exists():
        cache = {row["key"]: row for row in map(json.loads, cache_path.read_text().splitlines())}

    def one(job):
        case_id, system, user = job
        key = hashlib.sha256(json.dumps([model, system, user]).encode()).hexdigest()[:24]
        if key not in cache:
            row = {"key": key, "id": case_id, "model": model, **ask(system, user, model)}
            with _lock:
                cache[key] = row
                with cache_path.open("a") as handle:
                    handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        return case_id, cache[key]

    cache_path.parent.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return dict(pool.map(one, jobs))


def read_json(raw: str) -> dict:
    """Take the one JSON object in a reply, with or without a Markdown fence."""
    start, end = raw.find("{"), raw.rfind("}")
    if start < 0 or end < start:
        raise ValueError("no JSON object in the reply")
    value = json.loads(raw[start:end + 1])
    if not isinstance(value, dict):
        raise ValueError("reply is not an object")
    return value
