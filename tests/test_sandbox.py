"""The interpreter: `repl.py` as a local process, and the sandbox around it in Docker."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from harness.repl import MARK
from harness.sandbox import IMAGE, Sandbox

REPL = Path(__file__).resolve().parents[1] / "harness" / "repl.py"


def talk(*codes: str) -> list[dict]:
    """Each code's answer from one local `repl.py` process."""
    requests = "".join(json.dumps({"code": c}) + "\n" for c in codes)
    done = subprocess.run(
        [sys.executable, "-I", "-u", str(REPL)], input=requests, capture_output=True, text=True, timeout=60, check=True
    )
    return [json.loads(line[len(MARK) :]) for line in done.stdout.splitlines() if line.startswith(MARK)]


def test_state_persists_and_the_last_expression_is_the_result() -> None:
    first, second = talk("x = 41\nprint('hi')", "x + 1")
    assert first == {"status": "success", "outputs": [{"kind": "stdout", "text": "hi\n"}]}
    assert second == {"status": "success", "outputs": [{"kind": "result", "text": "42"}]}


def test_output_of_programs_the_code_starts_is_captured_and_stdin_is_empty() -> None:
    (child,) = talk("import subprocess, sys; subprocess.run([sys.executable, '-c', 'print(7)']); sys.stdin.read()")
    assert child["outputs"] == [{"kind": "stdout", "text": "7\n"}, {"kind": "result", "text": "''"}]


def test_errors_come_back_as_tracebacks_of_the_cell_alone() -> None:
    raised, syntax, exited, after = talk("1/0", "def f(:", "raise SystemExit(3)", "print('alive')")
    assert raised["status"] == "error"
    assert raised["outputs"][-1]["text"].endswith("ZeroDivisionError: division by zero")
    assert "repl.py" not in raised["outputs"][-1]["text"]
    assert syntax["outputs"][-1]["text"].endswith("SyntaxError: invalid syntax")
    assert exited["outputs"][-1]["text"].endswith("SystemExit: 3")
    assert after["outputs"] == [{"kind": "stdout", "text": "alive\n"}]


def test_a_bad_request_is_answered_not_fatal() -> None:
    done = subprocess.run(
        [sys.executable, "-I", "-u", str(REPL)],
        input='{"nocode": 1}\n' + json.dumps({"code": "1"}) + "\n",
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    answers = [json.loads(line[len(MARK) :]) for line in done.stdout.splitlines() if line.startswith(MARK)]
    assert answers[0]["status"] == "error" and "bad request" in answers[0]["outputs"][0]["text"]
    assert answers[1]["outputs"] == [{"kind": "result", "text": "1"}]


def _docker_image() -> bool:
    if not shutil.which("docker"):
        return False
    found = subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True, check=False)
    return found.returncode == 0


REQUIRED = os.environ.get("ONE_TOOL_AGENT_DOCKER_REQUIRED") == "1"
"""Set in CI, where the image is built first: there a missing image fails the tests rather than skips them."""
docker = pytest.mark.skipif(not REQUIRED and not _docker_image(), reason=f"needs Docker and the {IMAGE} image")


@docker
def test_the_sandbox_holds_no_capability_and_cannot_gain_privileges(tmp_path: Path) -> None:
    with Sandbox(tmp_path) as sandbox:
        status = sandbox.run("print(open('/proc/self/status').read())", 60)
    text = status["outputs"][0]["text"]
    assert "CapBnd:\t0000000000000000" in text and "CapEff:\t0000000000000000" in text
    assert "NoNewPrivs:\t1" in text


@docker
def test_the_sandbox_has_no_network_no_key_and_the_working_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-not-a-key")
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "a.txt").write_text("hello")
    with Sandbox(tmp_path) as sandbox:
        seen = sandbox.run("import os; (os.getcwd(), os.environ.get('HOME'), open('data/a.txt').read())", 60)
        key = sandbox.run("import os; [k for k in os.environ if 'ANTHROPIC' in k]", 60)
        net = sandbox.run("import socket; socket.create_connection(('1.1.1.1', 443), timeout=5)", 60)
        written = sandbox.run("open('out.txt', 'w').write('x')", 60)
    assert seen["outputs"] == [{"kind": "result", "text": "('/work', '/work', 'hello')"}]
    assert key["outputs"] == [{"kind": "result", "text": "[]"}]
    assert net["status"] == "error" and "OSError" in net["outputs"][-1]["text"]
    assert written["status"] == "success" and (tmp_path / "out.txt").stat().st_uid == os.getuid()


@docker
def test_a_timeout_stops_the_interpreter_and_the_next_call_says_so(tmp_path: Path) -> None:
    with Sandbox(tmp_path) as sandbox:
        sandbox.run("x = 1", 60)
        stopped = sandbox.run("import time; time.sleep(30)", 2)
        after = sandbox.run("x", 60)
        fresh = sandbox.run("y = 2", 60, reset=True)
    assert stopped["status"] == "timeout" and stopped["duration_s"] < 10
    assert after["outputs"][0]["kind"] == "note" and "NameError" in after["outputs"][-1]["text"]
    assert fresh["outputs"] == [] and sandbox.interpreters == 3
    left = subprocess.run(
        ["docker", "ps", "-q", "--filter", "name=one-tool-agent-"], capture_output=True, text=True, check=True
    )
    assert left.stdout.strip() == ""
