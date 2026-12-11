"""The loop: the model writes Python, and that is how it does everything.

One tool, `python`, runs the model's code in an interpreter that keeps its state (`sandbox.py`). The
loop sends the conversation, runs the calls the model makes, appends their results, and stops when
the model answers without calling the tool, or when the run's time, budget or steps are used up.
That is all of it: no planner, no sub-agents, no compaction.

What differs between the arms is only what the model is told (`ARMS`), whether a meter line follows
each step, and, for the Freehand arms, whether its context is a file it may edit. Every request
asks Anthropic's API to cache the conversation so far (`cache_control` at the top level), so each
step pays full price only for what is new. Thinking and effort are each model's defaults.

The prompts' text adapts Freehand's (https://github.com/microsoft/FreeHand, `src/freehand/prompt.md`
at commit a00c66cddd3e), Copyright (c) Microsoft Corporation, under the MIT License
(`THIRD_PARTY_NOTICES.md`).
"""

from __future__ import annotations

import dataclasses
import datetime
import hashlib
import json
import os
import shutil
import stat
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import anthropic

from harness.sandbox import Sandbox

MODELS = {
    "opus": {"id": "claude-opus-5-5", "input": 4.0, "output": 20.0, "cache_read": 0.20, "cache_write": 5.0},
    "sonnet": {"id": "claude-sonnet-5-5", "input": 2.0, "output": 10.0, "cache_read": 0.10, "cache_write": 2.5},
}
"""Each model's id and Anthropic's list prices in USD per million tokens (December 2026): input, output,
a cache read, and a 5-minute cache write."""

MAX_TOKENS = 32_000
RESULT_CHARS = 12_000
"""The most of one tool result the model is shown: its head and its tail."""
DEFAULT_TIMEOUT_S = 60
MAX_TIMEOUT_S = 600

FRAMING = (
    "You run inside a minimal framework: one loop that sends this conversation to you, runs the tool you call, "
    "and appends its results. Nothing else is decided for you. How you approach the task, how you use your "
    "context, and so on are all yours to manage. We do not restrict how you complete the task; your goal is to "
    "complete it as efficiently and accurately as possible, giving it your best effort."
)
TOOL_PARAGRAPH = (
    "Tool: python. It runs Python in an interpreter that keeps its variables, imports and functions between "
    "calls. There is no network and no file but your working directory. You set how long each call may run "
    "(`timeout_s`)."
)
CONTEXT = (
    "Everything a call prints stays in this conversation and is sent to you again on every later step, so print "
    "what you need and no more: good context management reduces overhead and keeps you focused."
)
TRANSCRIPT_FILE = "transcript.json"
TRANSCRIPT = (
    f"Your editable context is stored in `{TRANSCRIPT_FILE}` in your working directory, as "
    '{"items": [...]}: the messages of this conversation. The framework writes it after every step. You can '
    "edit it to remove, shorten or reorganize anything; if the file changes, your version is what gets sent "
    "next. Good context management should reduce overhead and remove irrelevant information from the context "
    "so you can stay more focused and do better work."
)
FINISH = (
    "When the task is done, reply without calling the tool: that reply ends the task, so say what was produced "
    "and where."
)
METER = (
    "After each step the framework appends one line with the step number, the current context size, tokens "
    "and cost so far, and elapsed time."
)
PRESCRIPTIVE = (
    "You work by writing Python. Your one tool runs it in an interpreter that keeps its variables, imports and "
    "functions between calls; there is no network and no file but your own scratch directory. Batch work into "
    "one call where you can, and print summaries rather than raw dumps (long output is cut to its head and "
    "tail). When you have the answer, reply in plain words without calling the tool."
)

TOOL = {
    "name": "python",
    "description": (
        "Run Python in a sandboxed interpreter. Variables, imports and functions persist between calls unless "
        "one times out or you pass reset. There is no network. The answer is what the code printed and the "
        "value of its last expression."
    ),
    "input_schema": {
        "type": "object",
        "required": ["code"],
        "additionalProperties": False,
        "properties": {
            "code": {"type": "string", "minLength": 1, "description": "Python source to run"},
            "intent": {
                "type": "string",
                "maxLength": 200,
                "description": "A few plain words for the person waiting, saying what this code does",
            },
            "timeout_s": {"type": "number", "minimum": 1, "maximum": MAX_TIMEOUT_S},
            "reset": {"type": "boolean", "description": "Start a fresh interpreter first"},
        },
    },
}


@dataclasses.dataclass(frozen=True)
class Arm:
    """What the model is told, and what the loop shows it."""

    guide: str | None
    """The system prompt's guide; None sends no system prompt at all."""
    meter: bool = False
    """A meter line after every step."""
    transcript: bool = False
    """The context is `transcript.json`, which the model may edit (Freehand)."""
    prompt: str | None = None
    """The whole of the first message, in place of the task's statement, which is then `TASK.md`."""
    empty_retries: int = 1


ARMS = {
    "minimal": Arm("\n\n".join([FRAMING, TOOL_PARAGRAPH, CONTEXT, f"{METER} {FINISH}"]), meter=True),
    "framed": Arm("\n\n".join([FRAMING, TOOL_PARAGRAPH, FINISH])),
    "prescriptive": Arm(PRESCRIPTIVE),
    "freehand": Arm(
        "\n\n".join([FRAMING, TOOL_PARAGRAPH, TRANSCRIPT, f"{METER} {FINISH}"]),
        meter=True,
        transcript=True,
        empty_retries=2,
    ),
    "freehand-no-meter": Arm(
        "\n\n".join([FRAMING, TOOL_PARAGRAPH, TRANSCRIPT, FINISH]), transcript=True, empty_retries=2
    ),
    "no-prompt": Arm(None, prompt="go"),
    "be-curious": Arm(None, prompt="be curious"),
}
TASK_FILE = "TASK.md"


@dataclasses.dataclass(frozen=True)
class Limits:
    """What one run may use. A run past one of them ends without an answer."""

    budget_usd: float = 8.0
    minutes: float = 45.0
    max_steps: int = 200


@dataclasses.dataclass
class Run:
    """What a run did: its answer, how it ended, and what it used."""

    answer: str = ""
    state: str = "done"
    error: str | None = None
    messages: list[dict[str, Any]] = dataclasses.field(default_factory=list)
    calls: list[dict[str, Any]] = dataclasses.field(default_factory=list)
    """One entry per model call: its usage and its cost."""
    tool_calls: int = 0
    transcript_edits: int = 0
    elapsed_s: float = 0.0

    @property
    def cost_usd(self) -> float:
        return sum(c["cost_usd"] for c in self.calls)


class AccountRefused(RuntimeError):
    """The API refused the account (no credit, a bad key): every run after this one would fail too."""


def system_prompt(arm: Arm, today: datetime.date | None = None) -> str | None:
    """The arm's system prompt: the date, then its guide; None for an arm that sends none."""
    if arm.guide is None:
        return None
    return f"Today is {(today or datetime.date.today()).isoformat()}.\n\n{arm.guide}"


def cost(model: str, usage: dict[str, int]) -> float:
    """What one call's usage costs at list prices, in USD."""
    price = MODELS[model]
    return (
        usage["input_tokens"] * price["input"]
        + usage["cache_creation_input_tokens"] * price["cache_write"]
        + usage["cache_read_input_tokens"] * price["cache_read"]
        + usage["output_tokens"] * price["output"]
    ) / 1_000_000


def trim(text: str, limit: int = RESULT_CHARS) -> str:
    """`text` cut to its head and tail, saying how much was left out."""
    if len(text) <= limit:
        return text
    half = limit // 2
    return f"{text[:half]}\n[… {len(text) - 2 * half} characters left out …]\n{text[-half:]}"


class Meter:
    """The run's tokens, spend and time, as the line after each step says them."""

    def __init__(self, limits: Limits) -> None:
        self.limits = limits
        self.started = time.monotonic()
        self.context = self.input = self.cached = self.output = 0
        self.spent = 0.0

    def count(self, usage: dict[str, int], dollars: float) -> None:
        self.context = usage["input_tokens"] + usage["cache_read_input_tokens"] + usage["cache_creation_input_tokens"]
        self.input += self.context
        self.cached += usage["cache_read_input_tokens"]
        self.output += usage["output_tokens"]
        self.spent += dollars

    def elapsed_s(self) -> float:
        return time.monotonic() - self.started

    def line(self, step: int) -> str:
        return " | ".join(
            [
                f"[harness] step {step}",
                f"context {self.context:,} tokens",
                f"total in {self.input:,} (cached {self.cached:,}) out {self.output:,}",
                f"${self.spent:.2f} of ${self.limits.budget_usd:.2f}",
                f"{self.elapsed_s() / 60:.1f} of {self.limits.minutes:.0f} min elapsed",
            ]
        )


Send = Callable[[dict[str, Any]], Any]
"""One Messages request to the API's reply (an `anthropic.types.Message`)."""


def anthropic_sender(client: anthropic.Anthropic) -> Send:
    """Sends each request streaming, as the API asks of a request that may run long."""

    def send(request: dict[str, Any]) -> Any:
        with client.messages.stream(**request) as stream:
            return stream.get_final_message()

    return send


def run(prompt: str, arm: Arm, model: str, sandbox: Sandbox, send: Send, limits: Limits | None = None) -> Run:
    """Runs one task to its end and returns what happened. Raises `AccountRefused` when the API
    refuses the account; every other failure ends the run with `state` "failed" and `error`."""
    limits = limits or Limits()
    result = Run()
    meter = Meter(limits)
    system = system_prompt(arm)
    messages: list[dict[str, Any]] = [{"role": "user", "content": prompt}]
    transcript = Transcript(sandbox.workdir / TRANSCRIPT_FILE) if arm.transcript else None
    if transcript:
        transcript.write(messages)
    fallback = None  # the conversation without the model's edit, until the API has taken it
    empty = 0
    try:
        for step in range(1, limits.max_steps + 1):
            if meter.spent >= limits.budget_usd:
                raise Stop(f"the run's budget of ${limits.budget_usd:.2f} is spent")
            if meter.elapsed_s() >= limits.minutes * 60:
                raise Stop(f"the run's {limits.minutes:g} minutes are up")
            request: dict[str, Any] = {
                "model": MODELS[model]["id"],
                "max_tokens": MAX_TOKENS,
                "messages": messages,
                "tools": [TOOL],
                "cache_control": {"type": "ephemeral"},
            }
            if system:
                request["system"] = system
            try:
                reply = send(request)
            except anthropic.APIStatusError as error:
                if _account(error):
                    raise AccountRefused(f"the API refused the account: {error.message}") from None
                if fallback is None or error.status_code != 400:
                    raise Stop(f"the API refused a request ({error.status_code}): {error.message}") from None
                messages = _noted(
                    fallback,
                    f"[harness] the API refused your edited transcript, so it was undone: {str(error.message)[:1500]}",
                )
                fallback = None
                transcript.write(messages)
                continue
            except anthropic.APIConnectionError as error:
                raise Stop(f"the API could not be reached: {error}") from None
            fallback = None
            usage = _usage(reply.usage)
            dollars = cost(model, usage)
            meter.count(usage, dollars)
            result.calls.append({"usage": usage, "cost_usd": dollars, "stop_reason": reply.stop_reason})

            # Thinking is not sent back: the conversation carries the text and the calls.
            text = "".join(b.text for b in reply.content if b.type == "text")
            calls = [b for b in reply.content if b.type == "tool_use"]
            if not calls and not text.strip():
                empty += 1
                if empty > arm.empty_retries:
                    raise Stop(f"the model's reply was empty {empty} times in a row")
                continue
            empty = 0
            said = {
                "role": "assistant",
                "content": ([{"type": "text", "text": text}] if text else [])
                + [{"type": "tool_use", "id": c.id, "name": c.name, "input": c.input} for c in calls],
            }
            if not calls:
                messages.append(said)
                result.answer = text
                return result

            results = []
            for call in calls:
                result.tool_calls += 1
                left = limits.minutes * 60 - meter.elapsed_s()
                results.append(_use(call, sandbox, left))
            answered: dict[str, Any] = {"role": "user", "content": results}
            line = [meter.line(step)] if arm.meter else []
            if transcript is None:
                messages += [said, _noted(answered, *line)]
                continue
            # Freehand: the model's code may have edited the file this step.
            messages, fallback = _freehand_step(transcript, messages, said, answered, line)
            result.transcript_edits += fallback is not None
            transcript.write(messages)
        raise Stop(f"the run used its {limits.max_steps} steps without an answer")
    except Stop as stop:
        result.state, result.error = "failed", str(stop)
        return result
    finally:
        result.messages = messages
        result.elapsed_s = meter.elapsed_s()


def _freehand_step(
    transcript: Transcript,
    messages: list[dict[str, Any]],
    said: dict[str, Any],
    answered: dict[str, Any],
    line: list[str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]] | None]:
    """The conversation after a Freehand step, and what to fall back to if the API refuses it (None
    when the model made no edit). When the model's code changed the transcript, its version is sent
    next, with this step's call and results after it and a note saying so."""
    edited = transcript.edited()
    if edited is None:
        return [*messages, said, _noted(answered, *line)], None
    if edited is Transcript.MISSING:
        note = f"[harness] {TRANSCRIPT_FILE} was not in the working directory, so it was written again."
        return [*messages, said, _noted(answered, note, *line)], None
    if isinstance(edited, Unusable):
        taken, why = None, edited.why
    else:
        taken, why = _conversation(edited)
    if taken is None:
        note = f"[harness] {TRANSCRIPT_FILE} was edited but could not be taken ({why}); the previous one is used."
        return [*messages, said, _noted(answered, note, *line)], None
    note = f"[harness] loaded your edited {TRANSCRIPT_FILE} ({len(messages)} -> {len(taken)} items)."
    return [*taken, said, _noted(answered, note, *line)], [*messages, said, answered]


class Stop(Exception):
    """Ends a run without an answer, saying why."""


def _account(error: anthropic.APIStatusError) -> bool:
    return error.status_code in (401, 403) or "credit balance" in str(error.message).lower()


def _usage(usage: Any) -> dict[str, int]:
    return {
        "input_tokens": int(usage.input_tokens or 0),
        "cache_creation_input_tokens": int(getattr(usage, "cache_creation_input_tokens", 0) or 0),
        "cache_read_input_tokens": int(getattr(usage, "cache_read_input_tokens", 0) or 0),
        "output_tokens": int(usage.output_tokens or 0),
    }


def _use(call: Any, sandbox: Sandbox, seconds_left: float) -> dict[str, Any]:
    """One tool call, run, as its `tool_result` block."""
    given = call.input if isinstance(call.input, dict) else {}
    if call.name != TOOL["name"] or not isinstance(given.get("code"), str) or not given["code"].strip():
        body = {
            "error": f"call the tool `python` with `code`, the Python to run (got {call.name!r} with {sorted(given)})"
        }
        return {"type": "tool_result", "tool_use_id": call.id, "content": json.dumps(body), "is_error": True}
    wanted = given.get("timeout_s")
    timeout = float(wanted) if isinstance(wanted, int | float) and not isinstance(wanted, bool) else DEFAULT_TIMEOUT_S
    timeout = max(1.0, min(timeout, MAX_TIMEOUT_S, seconds_left))
    answer = sandbox.run(given["code"], timeout, reset=bool(given.get("reset")))
    return {"type": "tool_result", "tool_use_id": call.id, "content": trim(json.dumps(answer, ensure_ascii=False))}


def _noted(message_or_messages: Any, *notes: str) -> Any:
    """A message (or the newest of a list) with `notes` added as text blocks at its end. The
    message is replaced, never changed, so what was sent before stays as it was sent."""
    if isinstance(message_or_messages, list):
        if not notes:
            return list(message_or_messages)
        return [*message_or_messages[:-1], _noted(message_or_messages[-1], *notes)]
    if not notes:
        return message_or_messages
    content = message_or_messages["content"]
    blocks = list(content) if isinstance(content, list) else [{"type": "text", "text": str(content)}]
    return {**message_or_messages, "content": blocks + [{"type": "text", "text": n} for n in notes]}


@dataclasses.dataclass(frozen=True)
class Unusable:
    """What the model's code left in the transcript's place, when it is not a file the loop may read."""

    why: str


class Transcript:
    """`transcript.json` in the working directory: written whole by the loop after every step, and
    read back when the model's code has changed it.

    The working directory is the model's, so whatever is at the path may be what its code put there: a
    symbolic link to a file of the host's, a named pipe, a folder. The loop follows none of them. It reads
    only a regular file, opened without following a link and without waiting on a pipe, and it writes by
    removing whatever is there and creating a new file, so nothing outside the working directory is ever
    read or written through it."""

    MISSING = "missing"
    MAX_BYTES = 64 * 1024 * 1024
    """The largest edited transcript the loop reads back."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._sha = ""

    def write(self, messages: list[dict[str, Any]]) -> None:
        data = json.dumps({"items": messages}, ensure_ascii=False, indent=1).encode()
        try:
            there = os.lstat(self.path)
        except FileNotFoundError:
            pass
        else:
            if stat.S_ISDIR(there.st_mode):
                shutil.rmtree(self.path)
            else:
                os.unlink(self.path)
        try:
            fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
        except FileExistsError:
            raise Stop(f"{TRANSCRIPT_FILE} was put back by the model's code while the loop was writing it") from None
        with os.fdopen(fd, "wb") as file:
            file.write(data)
        self._sha = hashlib.sha256(data).hexdigest()

    def edited(self) -> str | Unusable | None:
        """None when the file is as the loop wrote it; `MISSING` when it is gone; `Unusable` when what is
        there is not a regular file the loop may read; else its text."""
        try:
            fd = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError:
            return self.MISSING
        except OSError:
            return Unusable("it is not a regular file")
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode):
                return Unusable("it is not a regular file")
            if info.st_size > self.MAX_BYTES:
                return Unusable(f"it is larger than {self.MAX_BYTES // (1024 * 1024)} MiB")
            with os.fdopen(fd, "rb", closefd=False) as file:
                data = file.read(self.MAX_BYTES + 1)
        finally:
            os.close(fd)
        return None if hashlib.sha256(data).hexdigest() == self._sha else data.decode("utf-8", "replace")


def _conversation(text: str) -> tuple[list[dict[str, Any]] | None, str | None]:
    """The messages of an edited transcript, or None and why not."""
    try:
        data = json.loads(text)
    except ValueError as error:
        return None, f"it is not JSON: {error}"
    items = data.get("items") if isinstance(data, dict) else data
    if not isinstance(items, list) or not items:
        return None, 'expected {"items": [...]} with at least one message'
    for index, item in enumerate(items):
        if not isinstance(item, dict) or item.get("role") not in ("user", "assistant"):
            return None, f"items[{index}] is not a message with role user or assistant"
        content = item.get("content")
        if not isinstance(content, str) and not (
            isinstance(content, list) and all(isinstance(b, dict) and isinstance(b.get("type"), str) for b in content)
        ):
            return None, f"items[{index}].content is neither text nor a list of blocks with a type"
    return items, None


def task_files(arm: Arm, statement: str) -> dict[str, str]:
    """The files an arm puts beside the task's `data/`: the statement as `TASK.md` when the arm
    does not send it."""
    return {TASK_FILE: statement} if arm.prompt is not None else {}


def first_message(arm: Arm, statement: str) -> str:
    """The run's first message: the task's statement, or the arm's own few words."""
    return arm.prompt if arm.prompt is not None else statement


def workdir_ready(workdir: Path, task_dir: Path, arm: Arm, statement: str) -> None:
    """Puts the task's `data/` (and any file the arm adds) into `workdir`."""
    data = task_dir / "data"
    if not data.is_dir():
        raise RuntimeError(f"{task_dir.name}: no data/ folder; make it first with `python -m harness.make_tasks`")
    shutil.copytree(data, workdir / "data", ignore=shutil.ignore_patterns(".DS_Store"))
    for name, text in task_files(arm, statement).items():
        (workdir / name).write_text(text, encoding="utf-8")
