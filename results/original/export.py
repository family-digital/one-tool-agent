"""Writes `results/original/runs.csv`, a row per run of the original study,
from the experiment's records.

It was run once, from the experiment's own folder (its 13 results folders'
`runs.jsonl`, and the full record of each run in `runs/*.json.gz` for what the
model did), and is kept as the record of how the CSV was made: those records
are not published here, so it cannot be run again from this repository alone.

    uv run python results/original/export.py --source <the experiment's folder>

What each column holds:

- `study` is `original`; `batch` the results folder the run was recorded in;
  `line` the run's line in that folder's `runs.jsonl` (the experiment's
  `report.py` read the runs in that order, and its bootstrap's draws depend
  on it); `tasks` is `long` for the `li-`, `lb-` and `lr-` tasks, else `short`.
- `arm` is the arm's public name, `original_arm` the name it was recorded
  under (`ARMS`). `variant` tells the two tool descriptions the unprompted
  runs saw apart: `scratch-sentence` where it still said there was "no file
  but a scratch directory" (batches `no-prompt`, `no-prompt-long`),
  `no-sentence` after (`no-prompt-v2`, `be-curious`).
- `via` is where the run's model calls went: `gateway` (Anthropic's cache,
  billed), `compat` (the OpenAI-compatible endpoint, no cache) or
  `claude-code` (Claude Code, headless). 72 runs of `round1` were
  recorded before the field existed; they ran at the compatible endpoint, as
  every short-task run of the harness did, and are written `compat`.
- `given` is the answer read from the run's reply; `score` that answer graded
  now against the task's key in this repository's `tasks/<id>/task.json`
  (copied from the experiment's), so a key corrected after a run applies to
  it, as `report.py` grades; `correct` is whether the score is 1.
- `cost_usd` is the cost with a provider's cache, as `report.py` counts it:
  what was billed through the gateway, what Claude Code reported at list
  prices, and for a `compat` run a modelled cache (`cached_cost`).
  `billed_usd` is the cost the run recorded.
- `minutes` is the run's recorded time (`elapsed_s`) over 60, unrounded:
  rounded to three places, it moves a published interval (Claude Code's time
  on the long tasks, Opus). Every float is written to the digits that read
  back as the same float, so the CSV gives `report.py`'s numbers. The token
  columns are as recorded, blank where a run recorded none.
- `transcript_edits` (Freehand's two arms only) is how many times the model
  edited its `transcript.json`. `first_call_help` (every arm but Claude
  Code's) is whether the run's first tool call was `print(sdk.help())` and
  nothing else.
- For the unprompted arms (`no-prompt`, `be-curious`) only, from the run's
  conversation: `asked_without_tool`, the model made no tool call at all;
  `saw_task_file`, a tool's answer named `TASK.md` (as a listing of the
  folder does); `read_task_file`, a call's code named it;
  `asked_model_handle`, a call's code put a question to the model handle
  (`sdk.model.complete`).

Rows are sorted by batch, task, model, arm and round. The CSV holds nothing of
the machine the runs were made on: the records were scrubbed of it before
they were committed, and `main` refuses to write a row that names a home
folder or a temporary one.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from harness.grade import score  # noqa: E402

TASKS = ROOT / "tasks"
OUT = Path(__file__).resolve().parent / "runs.csv"
BATCHES = (
    "bare-long",
    "be-curious",
    "claude-code",
    "claude-code-long",
    "long",
    "long-build",
    "long-repair",
    "next-long",
    "no-prompt",
    "no-prompt-long",
    "no-prompt-v2",
    "nometer-long",
    "round1",
)
"""The results folders of the 600 runs. Each folder's `set-aside.jsonl` holds
runs that ended when the API account ran out of credit: not results, and not exported."""
ARMS = {
    "code": "prescriptive",
    "code-bare": "framed",
    "code-next": "minimal",
    "freehand": "freehand",
    "freehand-no-meter": "freehand-no-meter",
    "claude-code": "claude-code",
    "no-prompt": "no-prompt",
    "be-curious": "be-curious",
}
"""Each recorded arm's public name."""
FREEHAND_ARMS = ("freehand", "freehand-no-meter")
UNPROMPTED_ARMS = ("no-prompt", "be-curious")
SCRATCH_SENTENCE = ("no-prompt", "no-prompt-long")
"""The batches whose tool description still said "no file but a scratch directory"."""
LONG_PREFIXES = ("li-", "lb-", "lr-")
HELP_FIRST = "print(sdk.help())"
PRICES = {
    "opus": {"output": 20.0, "cache_read": 0.20, "cache_write": 5.0},
    "sonnet": {"output": 10.0, "cache_read": 0.10, "cache_write": 2.5},
}
"""Anthropic's list prices in USD per million tokens (2026-12), as the
experiment's `prices.py` had them: what a `compat` run's modelled cache is
priced at."""
PRIVATE = ("/Users/", "/home/", "/var/folders", "/private/var")
"""What no row may contain: a home folder or the temporary one."""
COLUMNS = (
    "study",
    "batch",
    "line",
    "tasks",
    "task",
    "category",
    "difficulty",
    "arm",
    "original_arm",
    "variant",
    "model",
    "round",
    "via",
    "state",
    "given",
    "score",
    "correct",
    "cost_usd",
    "billed_usd",
    "minutes",
    "model_calls",
    "input_tokens",
    "cached_input_tokens",
    "cache_write_tokens",
    "output_tokens",
    "transcript_edits",
    "first_call_help",
    "asked_without_tool",
    "saw_task_file",
    "read_task_file",
    "asked_model_handle",
)


def cached_cost(row: Mapping[str, Any]) -> float:
    """The run's cost with a provider's cache, as the experiment's
    `report.py` counts it: billed, through the gateway; as Claude Code
    reports it at list prices, for Claude Code; otherwise modelled, each
    call reading from the cache the share of its request the previous call
    also sent (`shared_chars / chars`) and writing the rest."""
    if row.get("via") in ("gateway", "claude-code"):
        return float(row["cost_usd"])
    price = PRICES[row["model"]]
    total = 0.0
    for call in row.get("calls") or []:
        usage = call.get("usage") or {}
        tokens = int(usage.get("input_tokens") or 0)
        share = (call.get("shared_chars") or 0) / call["chars"] if call.get("chars") else 0.0
        read = tokens * share
        total += read * price["cache_read"] + (tokens - read) * price["cache_write"]
        total += int(usage.get("output_tokens") or 0) * price["output"]
    return total / 1_000_000


def current_score(row: Mapping[str, Any], task: Mapping[str, Any]) -> float:
    """The run's recorded answer graded against its task's key as it is now;
    no answer scores 0."""
    if row.get("given") is None:
        return 0.0
    return score(row["given"], task["answer"], task.get("check") or {})


def tool_code(record: Mapping[str, Any]) -> list[str]:
    """The code of every tool call in a run's record, in order."""
    return [
        block["input"].get("code", "")
        for message in (record.get("answer") or {}).get("messages") or []
        if message["role"] == "assistant" and isinstance(message["content"], list)
        for block in message["content"]
        if block.get("type") == "tool_call"
    ]


def tool_output(record: Mapping[str, Any]) -> list[str]:
    """What every tool call in a run's record answered, in order."""
    return [
        block["content"] if isinstance(block["content"], str) else json.dumps(block["content"])
        for message in (record.get("answer") or {}).get("messages") or []
        if isinstance(message["content"], list)
        for block in message["content"]
        if block.get("type") == "tool_result"
    ]


def behaviour(record: Mapping[str, Any], unprompted: bool) -> dict[str, bool]:
    """What the run's conversation shows: whether its first call was
    `print(sdk.help())` alone, and for an unprompted run whether it called
    no tool, saw `TASK.md`, read it, and asked the model handle."""
    code = tool_code(record)
    out = {"first_call_help": bool(code) and code[0].strip() == HELP_FIRST}
    if unprompted:
        out |= {
            "asked_without_tool": not code,
            "saw_task_file": any("TASK.md" in answer for answer in tool_output(record)),
            "read_task_file": any("TASK.md" in c for c in code),
            "asked_model_handle": any("sdk.model.complete" in c for c in code),
        }
    return out


def text(value: Any) -> str:
    """A value as its CSV cell: blank for none, `true`/`false`, a float to
    the digits that read back as the same float."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return repr(value) if isinstance(value, float) else str(value)


def csv_row(batch: str, line: int, row: Mapping[str, Any], record: Mapping[str, Any] | None) -> dict[str, str]:
    """The CSV's row for one recorded run (`row`, from `runs.jsonl`) and its
    full record (`record`; None for Claude Code, which has none)."""
    arm = row["arm"]
    if arm not in ARMS:
        raise ValueError(
            f"{batch}/runs.jsonl line {line}: arm {arm!r} is not one this export names ({', '.join(ARMS)})"
        )
    task_path = TASKS / row["task"] / "task.json"
    if not task_path.is_file():
        raise ValueError(f"{batch}/runs.jsonl line {line}: task {row['task']!r} has no {task_path} to grade against")
    given = row.get("given")
    if given == "":
        raise ValueError(f"{batch}/runs.jsonl line {line}: an empty answer, which the CSV cannot tell from none")
    graded = current_score(row, json.loads(task_path.read_text(encoding="utf-8")))
    flags: dict[str, bool] = {}
    if arm != "claude-code":
        if record is None:
            raise ValueError(f"{batch}/runs/{row['name']}.json.gz: the run's record is missing")
        flags = behaviour(record, arm in UNPROMPTED_ARMS)
    variant = None
    if arm == "no-prompt" or arm == "be-curious":
        variant = "scratch-sentence" if batch in SCRATCH_SENTENCE else "no-sentence"
    values = {
        "study": "original",
        "batch": batch,
        "line": line,
        "tasks": "long" if row["task"].startswith(LONG_PREFIXES) else "short",
        "task": row["task"],
        "category": row.get("category"),
        "difficulty": row.get("difficulty"),
        "arm": ARMS[arm],
        "original_arm": arm,
        "variant": variant,
        "model": row["model"],
        "round": row["round"],
        "via": row.get("via") or "compat",
        "state": row.get("state"),
        "given": given,
        "score": graded,
        "correct": graded == 1.0,
        "cost_usd": cached_cost(row),
        "billed_usd": float(row["cost_usd"]),
        "minutes": float(row["elapsed_s"]) / 60,
        "model_calls": row.get("model_calls"),
        "input_tokens": row.get("input_tokens"),
        "cached_input_tokens": row.get("cached_input_tokens"),
        "cache_write_tokens": row.get("cache_write_tokens"),
        "output_tokens": row.get("output_tokens"),
        "transcript_edits": row.get("transcript_edits") if arm in FREEHAND_ARMS else None,
        **flags,
    }
    return {column: text(values.get(column)) for column in COLUMNS}


def read_batch(source: Path, batch: str) -> list[dict[str, str]]:
    """The CSV's rows for one results folder, in its `runs.jsonl`'s order."""
    path = source / "results" / batch / "runs.jsonl"
    if not path.is_file():
        raise ValueError(f"{path}: the batch's runs are not there; is --source the experiment's folder?")
    rows = []
    for line, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not raw.strip():
            continue
        row = json.loads(raw)
        record = None
        if row["arm"] != "claude-code":
            record_path = source / "results" / batch / "runs" / f"{row['name']}.json.gz"
            if not record_path.is_file():
                raise ValueError(f"{record_path}: the record of {batch}/runs.jsonl line {line} is missing")
            with gzip.open(record_path, "rt", encoding="utf-8") as f:
                record = json.load(f)
            if record.get("name") != row["name"]:
                raise ValueError(f"{record_path}: the record is of {record.get('name')!r}, not {row['name']!r}")
        rows.append(csv_row(batch, line, row, record))
    return rows


def sort_key(row: Mapping[str, str]) -> tuple[str, str, str, str, int]:
    return row["batch"], row["task"], row["model"], row["arm"], int(row["round"])


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", type=Path, required=True, help="the experiment's folder, holding results/")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    rows = sorted((row for batch in BATCHES for row in read_batch(args.source, batch)), key=sort_key)
    for row in rows:
        for column, value in row.items():
            if any(p in value for p in PRIVATE):
                raise SystemExit(
                    f"export: {row['batch']}/runs.jsonl line {row['line']}, column {column}, names a private path"
                )
    with args.out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"export: wrote {len(rows)} runs to {args.out}")


if __name__ == "__main__":
    try:
        main()
    except ValueError as e:
        raise SystemExit(f"export: {e}") from None
