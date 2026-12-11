"""The Claude Code baseline: its command line and the reading of its report."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from harness import claude_code
from harness.agent import Limits


def test_the_command_runs_claude_code_headless_with_no_web_at_the_default_effort(tmp_path: Path) -> None:
    argv = claude_code.command("n", tmp_path, "the task", "opus", Limits(budget_usd=8, minutes=45))
    assert argv[:3] == ["docker", "run", "--rm"]
    assert argv[argv.index("--env") + 1] == "ANTHROPIC_API_KEY"  # by name: the value never reaches the command line
    assert argv[argv.index("-p") + 1] == "the task"
    assert argv[argv.index("--model") + 1] == "claude-opus-5-5"
    assert argv[argv.index("--effort") + 1] == "medium"
    assert json.loads(argv[argv.index("--settings") + 1]) == {"permissions": {"deny": ["WebFetch", "WebSearch"]}}
    assert argv[argv.index("--max-budget-usd") + 1] == "8"
    assert "--strict-mcp-config" in argv and "--no-session-persistence" in argv
    assert argv[argv.index("--cap-drop") + 1] == "ALL"
    assert argv[argv.index("--security-opt") + 1] == "no-new-privileges"
    sonnet = claude_code.command("n", tmp_path, "t", "sonnet", Limits())
    assert sonnet[sonnet.index("--effort") + 1] == "high"
    with pytest.raises(KeyError, match="haiku"):
        claude_code.command("n", tmp_path, "t", "haiku", Limits())


def test_the_report_gives_each_calls_last_usage_the_answer_and_the_cost() -> None:
    def assistant(mid: str, usage: dict | None, *blocks: dict) -> str:
        message = {"id": mid, "content": list(blocks)}
        if usage is not None:
            message["usage"] = usage
        return json.dumps({"type": "assistant", "message": message})

    u1 = {"input_tokens": 5, "cache_creation_input_tokens": 100, "cache_read_input_tokens": 0, "output_tokens": 7}
    u2 = {"input_tokens": 3, "cache_creation_input_tokens": 10, "cache_read_input_tokens": 100, "output_tokens": 9}
    lines = [
        json.dumps({"type": "system", "subtype": "init"}),
        assistant("m1", {**u1, "output_tokens": 1}, {"type": "text", "text": "looking"}),
        assistant("m1", u1, {"type": "tool_use", "id": "t1", "name": "Bash", "input": {}}),
        "not json",
        assistant("m2", u2, {"type": "text", "text": "ANSWER: 4"}),
        json.dumps(
            {"type": "result", "subtype": "success", "is_error": False, "result": "ANSWER: 4", "total_cost_usd": 0.0421}
        ),
    ]
    found = claude_code.parse(lines)
    assert found.state == "done" and found.answer == "ANSWER: 4" and found.cost_usd == 0.0421
    assert [c["usage"] for c in found.calls] == [u1, u2]
    assert found.tool_calls == 1


def test_a_report_without_a_result_or_with_an_error_is_a_failed_run() -> None:
    assert claude_code.parse([]).state == "failed"
    over = claude_code.parse(
        [json.dumps({"type": "result", "subtype": "error_max_budget_usd", "is_error": True, "total_cost_usd": 8.1})]
    )
    assert over.state == "failed" and "error_max_budget_usd" in over.error and over.cost_usd == 8.1
