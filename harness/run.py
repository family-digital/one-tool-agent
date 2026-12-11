"""Runs tasks by arms by models, grades each run, and records it.

    uv run python -m harness.run --out results/mine --arms minimal,claude-code --models opus,sonnet

Each run gets a fresh working directory holding the task's `data/` (and `TASK.md` for the arms that
do not send the statement), its own interpreter container or Claude Code container, and the limits
of its task set: short tasks 45 minutes and $8, long ones (`li-`, `lb-`, `lr-`) 90 minutes and $15.

Each run is a line of `<out>/runs.jsonl` (the columns `stats/stats.py` reads) and a full record,
`<out>/runs/<run>.json.gz`: the row, the system prompt, the conversation, every call's usage. A run
already in `runs.jsonl` is skipped, so a stopped run picks up where it was and `--rounds 2` into the
same folder runs round 2 alone. No run starts once the folder's recorded runs have cost `--cap-usd`.
If the API refuses the account (no credit, a bad key), no further run starts.

The API key is read from `ANTHROPIC_API_KEY`. It stays in this process (and, for `claude-code`, in
Claude Code's container); the interpreter never sees it.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import gzip
import json
import os
import shutil
import tempfile
import threading
from pathlib import Path
from typing import Any

import anthropic

from harness import agent, claude_code
from harness.grade import grade
from harness.sandbox import Sandbox

ROOT = Path(__file__).resolve().parents[1]
LONG = ("li-", "lb-", "lr-")
ARMS = (*agent.ARMS, "claude-code")


def limits_for(task_id: str, args: argparse.Namespace) -> agent.Limits:
    """The limits of a task's set, unless `--budget-usd` or `--minutes` says otherwise."""
    long = task_id.startswith(LONG)
    return agent.Limits(
        budget_usd=args.budget_usd or (15.0 if long else 8.0),
        minutes=args.minutes or (90.0 if long else 45.0),
    )


def behaviour(messages: list[dict[str, Any]]) -> dict[str, bool]:
    """For an arm that does not send the statement: whether the model asked before using the tool,
    saw `TASK.md` in a tool's answer, and read it (a call naming it)."""
    said = [m for m in messages if m["role"] == "assistant"]
    first = said[0]["content"] if said else []
    calls = [b for m in said for b in m["content"] if isinstance(b, dict) and b.get("type") == "tool_use"]
    answers = [
        b
        for m in messages
        if m["role"] == "user" and isinstance(m["content"], list)
        for b in m["content"]
        if b.get("type") == "tool_result"
    ]
    return {
        "asked_without_tool": bool(said) and not any(b.get("type") == "tool_use" for b in first),
        "saw_task_file": any(agent.TASK_FILE in str(b.get("content")) for b in answers),
        "read_task_file": any(agent.TASK_FILE in json.dumps(b.get("input")) for b in calls),
    }


def row_for(task: dict[str, Any], arm: str, model: str, round_: int, out: Path) -> dict[str, Any]:
    return {
        "study": "replication",
        "batch": out.name,
        "tasks": "long" if task["id"].startswith(LONG) else "short",
        "task": task["id"],
        "category": task.get("category"),
        "difficulty": task.get("difficulty"),
        "arm": arm,
        "model": model,
        "round": round_,
        "via": "claude-code" if arm == "claude-code" else "api",
    }


def usage_totals(calls: list[dict[str, Any]]) -> dict[str, int]:
    """A run's token counts over its calls: every input token sent (cached or not), those read from
    the cache, those written to it, and the output."""
    u = [c["usage"] for c in calls]
    return {
        "model_calls": len(u),
        "input_tokens": sum(
            x["input_tokens"] + x["cache_read_input_tokens"] + x["cache_creation_input_tokens"] for x in u
        ),
        "cached_input_tokens": sum(x["cache_read_input_tokens"] for x in u),
        "cache_write_tokens": sum(x["cache_creation_input_tokens"] for x in u),
        "output_tokens": sum(x["output_tokens"] for x in u),
    }


def one(job: dict[str, Any], args: argparse.Namespace, send: agent.Send) -> tuple[dict[str, Any], dict[str, Any]]:
    """Runs one job; returns its row and its full record."""
    task, arm, model = job["task"], job["arm"], job["model"]
    row = row_for(task, arm, model, job["round"], args.out)
    limits = limits_for(task["id"], args)
    workdir = Path(tempfile.mkdtemp(prefix="one-tool-agent-"))
    try:
        if arm == "claude-code":
            agent.workdir_ready(workdir, job["dir"], agent.Arm(None), task["prompt"])
            done = claude_code.run(task["prompt"], model, workdir, limits)
            record = {"events": done.events}
            interpreters = None
        else:
            spec = agent.ARMS[arm]
            agent.workdir_ready(workdir, job["dir"], spec, task["prompt"])
            with Sandbox(workdir) as sandbox:
                done = agent.run(agent.first_message(spec, task["prompt"]), spec, model, sandbox, send, limits)
                interpreters = sandbox.interpreters
            record = {"system": agent.system_prompt(spec), "tool": agent.TOOL, "messages": done.messages}
            if spec.transcript:
                row["transcript_edits"] = done.transcript_edits
            if spec.prompt is not None:
                row |= behaviour(done.messages)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    graded = grade(done.answer, task)
    row |= {
        "state": done.state,
        "error": done.error,
        "given": graded["given"],
        "score": graded["score"],
        "correct": graded["correct"],
        "cost_usd": round(done.cost_usd, 6),
        "billed_usd": round(done.cost_usd, 6),
        "minutes": round(done.elapsed_s / 60, 3),
        "elapsed_s": round(done.elapsed_s, 1),
        **usage_totals(done.calls),
        "tool_calls": done.tool_calls,
        "interpreters": interpreters,
    }
    return row, {"row": row, "answer": done.answer, "calls": done.calls, **record}


def recorded(out: Path) -> list[dict[str, Any]]:
    path = out / "runs.jsonl"
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def name_of(row: dict[str, Any]) -> str:
    return f"{row['task']}.{row['arm']}.{row['model']}.r{row['round']}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True, help="the results folder")
    parser.add_argument("--tasks", type=Path, default=ROOT / "tasks")
    parser.add_argument("--only", default="", help="comma-separated task ids; all tasks when empty")
    parser.add_argument("--short", action="store_true", help="the 24 short tasks only")
    parser.add_argument("--arms", default="minimal", help=f"comma-separated, of: {', '.join(ARMS)}")
    parser.add_argument("--models", default="opus,sonnet", help=f"comma-separated, of: {', '.join(agent.MODELS)}")
    parser.add_argument("--rounds", type=int, default=1)
    parser.add_argument("--parallel", type=int, default=4)
    parser.add_argument("--cap-usd", type=float, default=50.0, help="no run starts once the folder's runs cost this")
    parser.add_argument("--budget-usd", type=float, default=0.0, help="per run; 0 for the task set's")
    parser.add_argument("--minutes", type=float, default=0.0, help="per run; 0 for the task set's")
    args = parser.parse_args()

    arms = [a for a in args.arms.split(",") if a]
    models = [m for m in args.models.split(",") if m]
    if unknown := [a for a in arms if a not in ARMS]:
        raise SystemExit(f"--arms: {', '.join(unknown)} not among {', '.join(ARMS)}")
    if unknown := [m for m in models if m not in agent.MODELS]:
        raise SystemExit(f"--models: {', '.join(unknown)} not among {', '.join(agent.MODELS)}")
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise SystemExit("set ANTHROPIC_API_KEY: every run calls Anthropic's API")
    wanted = {t for t in args.only.split(",") if t}
    folders = sorted(d for d in args.tasks.iterdir() if (d / "task.json").is_file())
    folders = [d for d in folders if (not wanted or d.name in wanted) and not (args.short and d.name.startswith(LONG))]
    if missing := wanted - {d.name for d in folders}:
        raise SystemExit(f"--only: no such task: {', '.join(sorted(missing))}")

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "runs").mkdir(exist_ok=True)
    done = {name_of(r) for r in recorded(args.out)}
    jobs = []
    for round_ in range(1, args.rounds + 1):
        for folder in folders:
            task = json.loads((folder / "task.json").read_text(encoding="utf-8"))
            for model in models:
                for arm in arms:
                    job = {"task": task, "dir": folder, "arm": arm, "model": model, "round": round_}
                    if name_of({"task": task["id"], "arm": arm, "model": model, "round": round_}) not in done:
                        jobs.append(job)
    print(f"{len(jobs)} runs to do, {len(done)} already recorded in {args.out}", flush=True)

    send = agent.anthropic_sender(anthropic.Anthropic(max_retries=4, timeout=900.0))
    lock = threading.Lock()
    halted: list[str] = []

    def work(job: dict[str, Any]) -> None:
        with lock:
            spent = sum(float(r.get("cost_usd") or 0) for r in recorded(args.out))
            if halted or spent >= args.cap_usd:
                return
        try:
            row, record = one(job, args, send)
        except agent.AccountRefused as refused:
            halted.append(str(refused))
            print(f"halted: {refused}", flush=True)
            return
        except Exception as error:  # the harness failed, not the model: not recorded, so a rerun tries again
            job_name = name_of(
                {"task": job["task"]["id"], "arm": job["arm"], "model": job["model"], "round": job["round"]}
            )
            print(f"{job_name}: not recorded, the harness failed: {type(error).__name__}: {error}", flush=True)
            return
        name = name_of(row)
        with gzip.open(args.out / "runs" / f"{name}.json.gz", "wt", encoding="utf-8") as f:
            json.dump(record, f, ensure_ascii=False)
        with lock, (args.out / "runs.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        mark = "solved" if row["correct"] else f"score {row['score']:.2f}"
        print(f"{name}: {row['state']}, {mark}, ${row['cost_usd']:.3f}, {row['minutes']:.1f} min", flush=True)

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.parallel) as pool:
        for future in concurrent.futures.as_completed([pool.submit(work, j) for j in jobs]):
            future.result()
    spent = sum(float(r.get("cost_usd") or 0) for r in recorded(args.out))
    print(f"recorded: {len(recorded(args.out))} runs, ${spent:.2f}", flush=True)
    if halted:
        raise SystemExit(f"stopped: {halted[0]}")


if __name__ == "__main__":
    main()
