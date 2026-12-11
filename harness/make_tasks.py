"""Makes every task's `data/` with its generator, then checks that its reference solution, run on
that data, gives the task's answer key.

    uv run --group tasks python -m harness.make_tasks [--only df-app-sessions,...]

The generators are seeded, and the `tasks` dependency group pins the libraries at the versions the
original runs' data was made with. A task whose reference disagrees with its key stops the build,
named: its data is not what the runs were graded on.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from harness.grade import correct

ROOT = Path(__file__).resolve().parents[1]


def make(task_dir: Path) -> str | None:
    """Makes one task's data and checks it. Returns None when the reference gives the key, else why not."""
    made = subprocess.run(
        [sys.executable, "-I", "make_data.py"], cwd=task_dir, capture_output=True, text=True, check=False
    )
    if made.returncode != 0:
        return f"make_data.py failed: {made.stderr.strip()[-800:]}"
    solved = subprocess.run(
        [sys.executable, "-I", "solution.py"], cwd=task_dir, capture_output=True, text=True, check=False
    )
    if solved.returncode != 0:
        return f"solution.py failed: {solved.stderr.strip()[-800:]}"
    lines = [line for line in solved.stdout.splitlines() if line.strip()]
    if not lines:
        return "solution.py printed nothing"
    task = json.loads((task_dir / "task.json").read_text(encoding="utf-8"))
    if not correct(lines[-1].strip(), task["answer"], task.get("check") or {}):
        return f"solution.py gave {lines[-1][:200]!r}, and the key is {str(task['answer'])[:200]!r}"
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tasks", type=Path, default=ROOT / "tasks")
    parser.add_argument("--only", default="", help="comma-separated task ids")
    args = parser.parse_args()
    wanted = {t for t in args.only.split(",") if t}
    folders = sorted(d for d in args.tasks.iterdir() if (d / "task.json").is_file())
    folders = [d for d in folders if not wanted or d.name in wanted]
    if wanted - {d.name for d in folders}:
        raise SystemExit(f"no such task: {', '.join(sorted(wanted - {d.name for d in folders}))}")
    failed = 0
    for folder in folders:
        why = make(folder)
        print(f"{folder.name}: {'ok' if why is None else why}", flush=True)
        failed += why is not None
    if failed:
        raise SystemExit(f"{failed} of {len(folders)} tasks did not check out")


if __name__ == "__main__":
    main()
