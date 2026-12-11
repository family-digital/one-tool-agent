"""Claude Code itself, as the baseline arm `claude-code`: headless (`claude -p`), on the same tasks.

It runs in a container of its own (`one-tool-agent:claude-code`, `harness/Dockerfile`): Claude Code at
the version the original runs used, the same Python and libraries as the interpreter, the task's
`data/` in its working directory, and nothing of the host's own setup (no settings, plugins, hooks,
MCP servers, skills or `CLAUDE.md`). Each model runs at the API's default effort, as the loop's
runs do (Opus medium, Sonnet high), with the same time and budget. Web search and fetch are denied.

Unlike the loop's interpreter, this container has a network (Claude Code calls the API from inside
it) and holds the API key, as Claude Code always does: its key is in its own process.

What it cost is what Claude Code reports at list prices (`total_cost_usd`), caching as it used it.
"""

from __future__ import annotations

import dataclasses
import json
import os
import queue
import subprocess
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from harness.agent import MODELS, Limits

IMAGE = "one-tool-agent:claude-code"
EFFORT = {"opus": "medium", "sonnet": "high"}
SETTINGS = {"permissions": {"deny": ["WebFetch", "WebSearch"]}}


@dataclasses.dataclass
class ClaudeRun:
    """What a Claude Code run did, from its own `stream-json` report."""

    answer: str = ""
    state: str = "done"
    error: str | None = None
    cost_usd: float = 0.0
    calls: list[dict[str, Any]] = dataclasses.field(default_factory=list)
    tool_calls: int = 0
    events: list[str] = dataclasses.field(default_factory=list)
    elapsed_s: float = 0.0


def command(name: str, workdir: Path, prompt: str, model: str, limits: Limits, image: str = IMAGE) -> list[str]:
    """The `docker run` command line for one run. Raises `KeyError` for a model with no id or effort."""
    if model not in MODELS or model not in EFFORT:
        raise KeyError(f"model {model!r}: both MODELS (harness/agent.py) and EFFORT must name it")
    return [
        "docker",
        "run",
        "--rm",
        "--name",
        name,
        "--memory",
        "4g",
        "--cpus",
        "2",
        "--pids-limit",
        "512",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--user",
        f"{os.getuid()}:{os.getgid()}",
        "--env",
        "ANTHROPIC_API_KEY",
        "--volume",
        f"{Path(workdir).resolve()}:/work",
        "--workdir",
        "/work",
        image,
        "claude",
        "-p",
        prompt,
        "--model",
        MODELS[model]["id"],
        "--effort",
        EFFORT[model],
        "--setting-sources",
        "project",
        "--strict-mcp-config",
        "--disable-slash-commands",
        "--no-session-persistence",
        "--permission-mode",
        "bypassPermissions",
        "--settings",
        json.dumps(SETTINGS),
        "--output-format",
        "stream-json",
        "--verbose",
        "--max-budget-usd",
        f"{limits.budget_usd:g}",
    ]


def parse(lines: list[str]) -> ClaudeRun:
    """What a run's `stream-json` says: each model call's usage (a call's message can come in
    several events; the last usage seen for it stands), its tool calls, its answer and its cost.
    Lines that are not JSON are skipped."""
    found = ClaudeRun(events=list(lines))
    usage_by_call: dict[str, dict[str, Any]] = {}
    final = None
    for line in lines:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        if event.get("type") == "assistant":
            message = event.get("message") or {}
            key = str(message.get("id") or f"call-{len(usage_by_call)}")
            if isinstance(message.get("usage"), dict):
                usage_by_call[key] = message["usage"]
            else:
                usage_by_call.setdefault(key, {})
            found.tool_calls += sum(1 for b in message.get("content") or () if b.get("type") == "tool_use")
        elif event.get("type") == "result":
            final = event
    for usage in usage_by_call.values():
        found.calls.append(
            {
                "usage": {
                    "input_tokens": int(usage.get("input_tokens") or 0),
                    "cache_creation_input_tokens": int(usage.get("cache_creation_input_tokens") or 0),
                    "cache_read_input_tokens": int(usage.get("cache_read_input_tokens") or 0),
                    "output_tokens": int(usage.get("output_tokens") or 0),
                }
            }
        )
    if final is None:
        found.state, found.error = "failed", "Claude Code ended without a result"
        return found
    found.cost_usd = float(final.get("total_cost_usd") or 0.0)
    found.answer = str(final.get("result") or "")
    if final.get("is_error") or final.get("subtype") != "success":
        found.state, found.error = "failed", f"Claude Code ended with {final.get('subtype')!r}"
    return found


def run(prompt: str, model: str, workdir: Path, limits: Limits, image: str = IMAGE) -> ClaudeRun:
    """Runs Claude Code on one task to its end, or until its time is up."""
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise RuntimeError("Claude Code runs on an API key here: set ANTHROPIC_API_KEY")
    name = f"one-tool-agent-cc-{uuid.uuid4().hex[:12]}"
    started = time.monotonic()
    proc = subprocess.Popen(
        command(name, workdir, prompt, model, limits, image),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    lines: queue.Queue[str | None] = queue.Queue()

    def pump() -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            lines.put(line.rstrip("\n"))
        lines.put(None)

    threading.Thread(target=pump, daemon=True).start()
    seen: list[str] = []
    deadline = started + limits.minutes * 60
    timed_out = False
    while True:
        try:
            line = lines.get(timeout=max(0.0, deadline - time.monotonic()))
        except queue.Empty:
            timed_out = True
            subprocess.run(["docker", "kill", name], capture_output=True, check=False)
            break
        if line is None:
            break
        seen.append(line)
    proc.wait(timeout=60)
    found = parse(seen)
    found.elapsed_s = time.monotonic() - started
    if timed_out:
        found.state, found.error = "failed", f"the run's {limits.minutes:g} minutes are up"
    elif found.state == "failed" and found.error == "Claude Code ended without a result":
        stderr = proc.stderr.read() if proc.stderr else ""
        found.error += f": {stderr.strip()[-500:]}" if stderr.strip() else ""
    return found
