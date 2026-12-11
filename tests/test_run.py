"""The driver's pure parts: limits, behaviour flags, token totals."""

from __future__ import annotations

import argparse

from harness import run


def test_long_tasks_get_the_long_limits_unless_told_otherwise() -> None:
    none = argparse.Namespace(budget_usd=0.0, minutes=0.0)
    assert run.limits_for("df-app-sessions", none).budget_usd == 8.0
    assert run.limits_for("lr-billing", none).minutes == 90.0
    assert run.limits_for("lb-galley", argparse.Namespace(budget_usd=2.0, minutes=5.0)).budget_usd == 2.0


def test_behaviour_reads_asking_seeing_and_reading_the_task_file() -> None:
    asked = [{"role": "user", "content": "go"}, {"role": "assistant", "content": [{"type": "text", "text": "what?"}]}]
    assert run.behaviour(asked) == {"asked_without_tool": True, "saw_task_file": False, "read_task_file": False}
    found = [
        {"role": "user", "content": "be curious"},
        {"role": "assistant", "content": [{"type": "tool_use", "id": "1", "name": "python", "input": {"code": "ls"}}]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "1", "content": "['TASK.md', 'data']"}]},
        {
            "role": "assistant",
            "content": [{"type": "tool_use", "id": "2", "name": "python", "input": {"code": "open('TASK.md').read()"}}],
        },
    ]
    assert run.behaviour(found) == {"asked_without_tool": False, "saw_task_file": True, "read_task_file": True}


def test_usage_totals_count_all_input_cached_or_not() -> None:
    calls = [
        {
            "usage": {
                "input_tokens": 10,
                "cache_creation_input_tokens": 90,
                "cache_read_input_tokens": 0,
                "output_tokens": 5,
            }
        },
        {
            "usage": {
                "input_tokens": 4,
                "cache_creation_input_tokens": 6,
                "cache_read_input_tokens": 100,
                "output_tokens": 7,
            }
        },
    ]
    assert run.usage_totals(calls) == {
        "model_calls": 2,
        "input_tokens": 210,
        "cached_input_tokens": 100,
        "cache_write_tokens": 96,
        "output_tokens": 12,
    }
