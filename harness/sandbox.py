"""The model's interpreter, in a Docker container of its own.

The container has no network, a read-only root, a memory and process cap, and one folder from the
host: the run's working directory, mounted at `/work` (also its `HOME`). It runs as the host user,
so the files it writes there are the user's. Nothing of the host's environment goes in: the API
key stays in the harness's process.

One container is one interpreter (`repl.py`): its variables live as long as it does. A run that
takes longer than its time is stopped by killing the container; the next call starts a fresh one,
in the same folder, with the files kept and the variables gone, and the answer says so.
"""

from __future__ import annotations

import json
import os
import queue
import subprocess
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from harness.repl import MARK

IMAGE = "one-tool-agent:interpreter"


class Sandbox:
    """An interpreter for one run, in `workdir`. Use as a context manager, or call `close()`."""

    def __init__(self, workdir: Path, *, image: str = IMAGE, memory: str = "4g", cpus: str = "2") -> None:
        self.workdir = Path(workdir).resolve()
        self.image = image
        self.memory = memory
        self.cpus = cpus
        self.interpreters = 0
        self._proc: subprocess.Popen[str] | None = None
        self._name = ""
        self._lines: queue.Queue[str | None] = queue.Queue()

    def __enter__(self) -> Sandbox:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def command(self, name: str) -> list[str]:
        """The `docker run` command line for one interpreter."""
        return [
            "docker",
            "run",
            "--rm",
            "-i",
            "--name",
            name,
            "--network",
            "none",
            "--read-only",
            "--tmpfs",
            "/tmp:size=1g",  # noqa: S108 - the container's own /tmp, not the host's
            "--memory",
            self.memory,
            "--cpus",
            self.cpus,
            "--pids-limit",
            "512",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--user",
            f"{os.getuid()}:{os.getgid()}",
            "--volume",
            f"{self.workdir}:/work",
            "--workdir",
            "/work",
            "--env",
            "HOME=/work",
            self.image,
            "python",
            "-u",
            "/opt/repl.py",
        ]

    def _start(self) -> None:
        self._name = f"one-tool-agent-{uuid.uuid4().hex[:12]}"
        self._lines = queue.Queue()
        try:
            self._proc = subprocess.Popen(
                self.command(self._name),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
        except FileNotFoundError:
            raise RuntimeError("the sandbox needs Docker, and `docker` is not on PATH") from None
        threading.Thread(target=_pump, args=(self._proc.stdout, self._lines), daemon=True).start()

    def run(self, code: str, timeout_s: float, *, reset: bool = False) -> dict[str, Any]:
        """Runs `code` and returns `{"status", "duration_s", "outputs"}`. The status is `success`,
        `error` or `timeout`; a timeout or a crash ends the interpreter. `reset` starts a fresh one."""
        note = None
        if reset:
            self.close()
        if self._proc is None or self._proc.poll() is not None:
            if self.interpreters and not reset:
                note = "A new interpreter started: the variables of the last one are gone; the files are kept."
            self._start()
            self.interpreters += 1
        assert self._proc is not None and self._proc.stdin is not None
        started = time.monotonic()
        try:
            self._proc.stdin.write(json.dumps({"code": code}) + "\n")
            self._proc.stdin.flush()
        except (BrokenPipeError, OSError):
            return self._lost(started, note, "the interpreter could not be reached")
        deadline = started + timeout_s
        while True:
            try:
                line = self._lines.get(timeout=max(0.0, deadline - time.monotonic()))
            except queue.Empty:
                self._kill()
                answer = {
                    "status": "timeout",
                    "outputs": [
                        {
                            "kind": "error",
                            "text": f"The code ran past its {timeout_s:g} s and was stopped; the interpreter's "
                            "variables are gone, the files in the working directory are kept.",
                        }
                    ],
                }
                return _finish(answer, started, note)
            if line is None:
                return self._lost(started, note, self._stderr() or "the interpreter exited")
            if line.startswith(MARK):
                return _finish(json.loads(line[len(MARK) :]), started, note)

    def _lost(self, started: float, note: str | None, why: str) -> dict[str, Any]:
        self._kill()
        text = f"The interpreter exited ({why.strip()[-500:]}); its variables are gone, the files are kept."
        return _finish({"status": "error", "outputs": [{"kind": "error", "text": text}]}, started, note)

    def _stderr(self) -> str:
        if self._proc is None or self._proc.stderr is None or self._proc.poll() is None:
            return ""
        return self._proc.stderr.read() or ""

    def _kill(self) -> None:
        if self._proc is None:
            return
        subprocess.run(["docker", "kill", self._name], capture_output=True, check=False)
        try:
            self._proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            self._proc.kill()
        self._proc = None

    def close(self) -> None:
        """Stops the interpreter, if one is running."""
        if self._proc is not None and self._proc.poll() is None:
            self._kill()
        self._proc = None


def _pump(stream: Any, lines: queue.Queue[str | None]) -> None:
    for line in stream:
        lines.put(line.rstrip("\n"))
    lines.put(None)


def _finish(answer: dict[str, Any], started: float, note: str | None) -> dict[str, Any]:
    outputs = list(answer.get("outputs") or [])
    if note:
        outputs.insert(0, {"kind": "note", "text": note})
    return {
        "status": answer.get("status", "error"),
        "duration_s": round(time.monotonic() - started, 3),
        "outputs": outputs,
    }
