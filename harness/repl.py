"""The interpreter inside the sandbox. It runs in the container, with the standard library alone.

It reads one request per line on stdin, `{"code": "..."}`, runs the code in one namespace kept from
request to request, and answers one line on the real stdout: `MARK` and then a JSON object
`{"status": "success" | "error", "outputs": [{"kind": ..., "text": ...}]}`. The kinds are `stdout`,
`stderr`, `result` (the repr of the cell's last expression, when it is not None, as a notebook
shows it) and `error` (the traceback).

During a run, file descriptors 1 and 2 point at temporary files, so whatever the code writes is
captured: its prints, a library's C-level output, and the output of programs it starts. The answer
goes out on a copy of the original stdout taken before any code ran. The code's stdin is empty, so
reading it cannot consume a request.

The host stops a run that takes too long by killing the container (`harness/sandbox.py`).
"""

import ast
import json
import os
import sys
import tempfile
import traceback

MARK = "#REPL# "


def run(code, namespace):
    """Runs `code` in `namespace` and returns its outputs and status."""
    outputs = []
    status = "success"
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        sys.stdout.flush()
        sys.stderr.flush()
        saved = os.dup(1), os.dup(2)
        os.dup2(out.fileno(), 1)
        os.dup2(err.fileno(), 2)
        result = None
        try:
            tree = ast.parse(code, "<cell>", "exec")
            last = tree.body.pop() if tree.body and isinstance(tree.body[-1], ast.Expr) else None
            exec(compile(tree, "<cell>", "exec"), namespace)  # noqa: S102 - running the model's code is the point
            if last is not None:
                value = eval(compile(ast.Expression(last.value), "<cell>", "eval"), namespace)  # noqa: S307
                if value is not None:
                    result = repr(value)
        except BaseException as error:  # the model's code may raise anything, SystemExit included
            status = "error"
            result = None
            if isinstance(error, SyntaxError):
                lines = traceback.format_exception_only(type(error), error)
            else:
                lines = traceback.format_exception(type(error), error, error.__traceback__.tb_next)
            failure = "".join(lines).rstrip("\n")
        finally:
            sys.stdout.flush()
            sys.stderr.flush()
            os.dup2(saved[0], 1)
            os.dup2(saved[1], 2)
            os.close(saved[0])
            os.close(saved[1])
        for kind, stream in (("stdout", out), ("stderr", err)):
            stream.seek(0)
            text = stream.read().decode("utf-8", "replace")
            if text:
                outputs.append({"kind": kind, "text": text})
    if result is not None:
        outputs.append({"kind": "result", "text": result})
    if status == "error":
        outputs.append({"kind": "error", "text": failure})
    return {"status": status, "outputs": outputs}


def main():
    requests = os.fdopen(os.dup(0), "r", encoding="utf-8")
    answers = os.fdopen(os.dup(1), "w", encoding="utf-8")
    empty = os.open(os.devnull, os.O_RDONLY)
    os.dup2(empty, 0)
    sys.stdin = open(os.devnull, encoding="utf-8")  # noqa: SIM115 - kept open for the session
    namespace = {"__name__": "__main__", "__builtins__": __builtins__}
    for line in requests:
        if not line.strip():
            continue
        try:
            code = json.loads(line)["code"]
        except (ValueError, KeyError, TypeError) as error:
            answer = {
                "status": "error",
                "outputs": [{"kind": "error", "text": f"bad request to the interpreter: {error}"}],
            }
        else:
            answer = run(code, namespace)
        answers.write(MARK + json.dumps(answer, ensure_ascii=False) + "\n")
        answers.flush()


if __name__ == "__main__":
    main()
