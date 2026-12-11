"""The loop, with a stand-in for the API and for the sandbox."""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import anthropic
import httpx2 as httpx
import pytest

from harness import agent


def usage(inp: int = 100, write: int = 0, read: int = 0, out: int = 10) -> SimpleNamespace:
    return SimpleNamespace(
        input_tokens=inp, cache_creation_input_tokens=write, cache_read_input_tokens=read, output_tokens=out
    )


def reply(text: str = "", code: str | None = None, call_id: str = "c1", **u: int) -> SimpleNamespace:
    content = []
    if text:
        content.append(SimpleNamespace(type="text", text=text))
    if code is not None:
        content.append(SimpleNamespace(type="tool_use", id=call_id, name="python", input={"code": code}))
    return SimpleNamespace(content=content, usage=usage(**u), stop_reason="tool_use" if code else "end_turn")


class FakeAPI:
    """Answers each request with the next of `replies`, and keeps a copy of every request."""

    def __init__(self, *replies: Any) -> None:
        self.replies = list(replies)
        self.requests: list[dict[str, Any]] = []

    def __call__(self, request: dict[str, Any]) -> Any:
        self.requests.append(copy.deepcopy(request))
        answer = self.replies.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


class FakeSandbox:
    def __init__(self, workdir: Path, on_run: Any = None) -> None:
        self.workdir = workdir
        self.codes: list[str] = []
        self.on_run = on_run
        self.interpreters = 1

    def run(self, code: str, timeout_s: float, *, reset: bool = False) -> dict[str, Any]:
        self.codes.append(code)
        if self.on_run:
            self.on_run(self)
        return {"status": "success", "duration_s": 0.1, "outputs": [{"kind": "stdout", "text": f"ran {code}\n"}]}


def test_minimal_sends_its_guide_the_tool_and_caching_and_a_meter_line_after_each_step(tmp_path: Path) -> None:
    api = FakeAPI(reply(code="print(1)"), reply(text="done\nANSWER: 1"))
    done = agent.run("the task", agent.ARMS["minimal"], "opus", FakeSandbox(tmp_path), api)

    first, second = api.requests
    assert first["system"].startswith("Today is ")
    assert agent.FRAMING in first["system"] and agent.CONTEXT in first["system"] and agent.METER in first["system"]
    assert first["tools"] == [agent.TOOL]
    assert first["cache_control"] == {"type": "ephemeral"}
    assert first["model"] == "claude-opus-5-5"
    assert first["messages"] == [{"role": "user", "content": "the task"}]
    results = second["messages"][-1]["content"]
    assert results[0]["type"] == "tool_result" and results[0]["tool_use_id"] == "c1"
    assert json.loads(results[0]["content"])["outputs"][0]["text"] == "ran print(1)\n"
    assert results[-1]["type"] == "text" and results[-1]["text"].startswith("[harness] step 1 | context 100 tokens")
    assert "$0.00 of $8.00" in results[-1]["text"]
    assert done.state == "done" and done.answer == "done\nANSWER: 1"
    assert done.tool_calls == 1 and len(done.calls) == 2


def test_each_request_starts_with_the_previous_one_so_the_cache_holds(tmp_path: Path) -> None:
    api = FakeAPI(reply(code="a"), reply(code="b", call_id="c2"), reply(code="c", call_id="c3"), reply(text="x"))
    agent.run("t", agent.ARMS["minimal"], "sonnet", FakeSandbox(tmp_path), api)
    for before, after in zip(api.requests, api.requests[1:], strict=False):
        assert after["messages"][: len(before["messages"])] == before["messages"]


def test_the_prescriptive_and_framed_arms_send_no_meter_line(tmp_path: Path) -> None:
    for name in ("prescriptive", "framed"):
        api = FakeAPI(reply(code="print(1)"), reply(text="ANSWER: 1"))
        agent.run("t", agent.ARMS[name], "opus", FakeSandbox(tmp_path), api)
        blocks = api.requests[1]["messages"][-1]["content"]
        assert [b["type"] for b in blocks] == ["tool_result"], name
        assert agent.METER not in api.requests[0]["system"]


def test_the_unprompted_arms_send_no_system_prompt_and_put_the_task_in_a_file(tmp_path: Path) -> None:
    arm = agent.ARMS["no-prompt"]
    api = FakeAPI(reply(text="what task?"))
    agent.run(agent.first_message(arm, "the statement"), arm, "opus", FakeSandbox(tmp_path), api)
    assert "system" not in api.requests[0]
    assert api.requests[0]["messages"] == [{"role": "user", "content": "go"}]
    assert agent.first_message(agent.ARMS["be-curious"], "s") == "be curious"
    assert agent.task_files(arm, "the statement") == {"TASK.md": "the statement"}
    assert agent.task_files(agent.ARMS["minimal"], "the statement") == {}


def test_freehand_writes_its_transcript_and_sends_the_models_edit(tmp_path: Path) -> None:
    def edit(sandbox: FakeSandbox) -> None:
        if len(sandbox.codes) == 2:  # the model's second call shortens its own transcript
            items = json.loads((tmp_path / "transcript.json").read_text())["items"]
            (tmp_path / "transcript.json").write_text(json.dumps({"items": items[:1]}))

    api = FakeAPI(reply(code="a"), reply(code="b", call_id="c2"), reply(text="ANSWER: 2"))
    done = agent.run("t", agent.ARMS["freehand"], "opus", FakeSandbox(tmp_path, edit), api)

    assert "transcript.json" in api.requests[0]["system"]
    third = api.requests[2]["messages"]
    assert third[0] == {"role": "user", "content": "t"}
    assert third[1]["content"][-1]["id"] == "c2"  # the edit dropped the first step; this step follows it
    notes = [b["text"] for b in third[-1]["content"] if b["type"] == "text"]
    assert notes[0] == "[harness] loaded your edited transcript.json (3 -> 1 items)."
    assert notes[1].startswith("[harness] step 2")
    assert done.transcript_edits == 1
    written = json.loads((tmp_path / "transcript.json").read_text())["items"]
    assert written == third


def test_freehand_does_not_take_an_edit_that_is_not_a_conversation(tmp_path: Path) -> None:
    def spoil(sandbox: FakeSandbox) -> None:
        (tmp_path / "transcript.json").write_text("not json")

    api = FakeAPI(reply(code="a"), reply(text="ANSWER: 1"))
    done = agent.run("t", agent.ARMS["freehand"], "opus", FakeSandbox(tmp_path, spoil), api)
    note = api.requests[1]["messages"][-1]["content"][1]["text"]
    assert note.startswith("[harness] transcript.json was edited but could not be taken (it is not JSON")
    assert done.transcript_edits == 0


@pytest.mark.parametrize("kind", ["symlink", "fifo", "folder"])
def test_freehand_never_reads_or_writes_through_what_the_model_puts_in_the_transcripts_place(
    tmp_path: Path, kind: str
) -> None:
    """The model's code may replace `transcript.json` with a link to a file of the host's, a named pipe
    or a folder. The loop neither reads nor writes through it, and goes on with a transcript of its own."""
    workdir = tmp_path / "work"
    workdir.mkdir()
    host_file = tmp_path / "host-file.txt"
    host_file.write_text("the host's own")
    transcript = workdir / "transcript.json"

    def replace(sandbox: FakeSandbox) -> None:
        transcript.unlink()
        if kind == "symlink":
            transcript.symlink_to(host_file)
        elif kind == "fifo":
            os.mkfifo(transcript)
        else:
            transcript.mkdir()

    api = FakeAPI(reply(code="a"), reply(text="ANSWER: 1"))
    done = agent.run("t", agent.ARMS["freehand"], "opus", FakeSandbox(workdir, replace), api)

    note = api.requests[1]["messages"][-1]["content"][1]["text"]
    assert note == (
        "[harness] transcript.json was edited but could not be taken (it is not a regular file); "
        "the previous one is used."
    )
    assert done.state == "done" and done.transcript_edits == 0
    assert host_file.read_text() == "the host's own"
    assert transcript.is_file() and not transcript.is_symlink()
    assert json.loads(transcript.read_text())["items"] == api.requests[1]["messages"]


def test_freehand_does_not_read_back_a_transcript_past_its_size_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(agent.Transcript, "MAX_BYTES", 1024 * 1024)

    def grow(sandbox: FakeSandbox) -> None:
        (tmp_path / "transcript.json").write_bytes(b" " * (1024 * 1024 + 1))

    api = FakeAPI(reply(code="a"), reply(text="ANSWER: 1"))
    done = agent.run("t", agent.ARMS["freehand"], "opus", FakeSandbox(tmp_path, grow), api)
    note = api.requests[1]["messages"][-1]["content"][1]["text"]
    assert note.startswith("[harness] transcript.json was edited but could not be taken (it is larger than 1 MiB)")
    assert done.transcript_edits == 0


def test_freehand_undoes_an_edit_the_api_refuses(tmp_path: Path) -> None:
    def edit(sandbox: FakeSandbox) -> None:
        (tmp_path / "transcript.json").write_text(json.dumps({"items": [{"role": "assistant", "content": "x"}]}))

    refused = anthropic.BadRequestError(
        "messages: the first message must use the user role",
        response=httpx.Response(400, request=httpx.Request("POST", "https://api.example")),
        body=None,
    )
    api = FakeAPI(reply(code="a"), refused, reply(text="ANSWER: 1"))
    done = agent.run("t", agent.ARMS["freehand"], "opus", FakeSandbox(tmp_path, edit), api)
    after = api.requests[2]["messages"]
    assert after[0] == {"role": "user", "content": "t"}
    assert after[-1]["content"][-1]["text"].startswith("[harness] the API refused your edited transcript")
    assert done.state == "done"


def test_a_run_ends_without_an_answer_when_its_budget_is_spent(tmp_path: Path) -> None:
    api = FakeAPI(reply(code="a", inp=3_000_000), reply(text="never sent"))
    done = agent.run("t", agent.ARMS["minimal"], "opus", FakeSandbox(tmp_path), api, agent.Limits(budget_usd=1.0))
    assert done.state == "failed" and "budget of $1.00 is spent" in done.error
    assert len(api.requests) == 1 and done.cost_usd == pytest.approx(12.0002)


def test_empty_replies_are_asked_again_then_end_the_run(tmp_path: Path) -> None:
    api = FakeAPI(reply(), reply(text="ANSWER: 1"))
    assert agent.run("t", agent.ARMS["minimal"], "opus", FakeSandbox(tmp_path), api).state == "done"
    api = FakeAPI(reply(), reply())
    done = agent.run("t", agent.ARMS["minimal"], "opus", FakeSandbox(tmp_path), api)
    assert done.state == "failed" and done.error == "the model's reply was empty 2 times in a row"


def test_a_refused_account_stops_everything(tmp_path: Path) -> None:
    refused = anthropic.AuthenticationError(
        "invalid x-api-key",
        response=httpx.Response(401, request=httpx.Request("POST", "https://api.example")),
        body=None,
    )
    with pytest.raises(agent.AccountRefused, match="refused the account"):
        agent.run("t", agent.ARMS["minimal"], "opus", FakeSandbox(tmp_path), FakeAPI(refused))


def test_a_call_without_code_is_answered_with_an_error_the_model_can_act_on(tmp_path: Path) -> None:
    bad = SimpleNamespace(
        content=[SimpleNamespace(type="tool_use", id="c1", name="python", input={})], usage=usage(), stop_reason="x"
    )
    api = FakeAPI(bad, reply(text="ANSWER: 1"))
    sandbox = FakeSandbox(tmp_path)
    agent.run("t", agent.ARMS["minimal"], "opus", sandbox, api)
    result = api.requests[1]["messages"][-1]["content"][0]
    assert result["is_error"] is True and "call the tool `python` with `code`" in result["content"]
    assert sandbox.codes == []


def test_cost_uses_each_kind_of_token_at_its_price() -> None:
    u = {
        "input_tokens": 1_000_000,
        "cache_creation_input_tokens": 1_000_000,
        "cache_read_input_tokens": 1_000_000,
        "output_tokens": 1_000_000,
    }
    assert agent.cost("opus", u) == pytest.approx(4.0 + 5.0 + 0.20 + 20.0)
    assert agent.cost("sonnet", u) == pytest.approx(2.0 + 2.5 + 0.10 + 10.0)


@pytest.mark.parametrize(("length", "cut"), [(12_000, False), (12_001, True)])
def test_trim_keeps_the_head_and_tail_of_a_long_result(length: int, cut: bool) -> None:
    text = "h" * (length // 2) + "t" * (length - length // 2)
    trimmed = agent.trim(text)
    assert (trimmed != text) is cut
    if cut:
        assert trimmed.startswith("h" * 6000) and trimmed.endswith("t" * 6000)
        assert "[… 1 characters left out …]" in trimmed


def test_the_meter_line_reads_as_the_original_loops(tmp_path: Path) -> None:
    meter = agent.Meter(agent.Limits(budget_usd=8, minutes=45))
    meter.count(
        {
            "input_tokens": 10,
            "cache_creation_input_tokens": 2000,
            "cache_read_input_tokens": 4049,
            "output_tokens": 321,
        },
        0.0123,
    )
    assert meter.line(3) == (
        "[harness] step 3 | context 6,059 tokens | total in 6,059 (cached 4,049) out 321 | $0.01 of $8.00 | "
        "0.0 of 45 min elapsed"
    )
