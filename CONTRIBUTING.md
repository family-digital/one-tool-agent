# Contributing

Thank you for helping. This repository holds the runs, the lessons and a small harness from an experiment
on one-tool agent loops. Contributions of every size are welcome: a corrected figure, a rerun on other
models, a fix to the harness. A security problem goes to [SECURITY.md](SECURITY.md)'s private route, never
to a public issue.

## Ground rules

1. **The recorded runs are records.** `results/original/runs.csv` is what the original runs did; it is not
   edited. A rerun goes in a results folder of its own (`results/<name>/`), and `RESULTS.md` is generated
   from the runs, never written by hand.
2. **Nothing private.** No real hostnames, account ids, people's names or emails, internal repository
   names, or a machine's paths. Every invented name, address or account uses reserved space: `.example`
   and `.test` domains, the documentation address ranges `192.0.2.0/24`, `198.51.100.0/24` and
   `203.0.113.0/24`, the documentation AS numbers, and bank codes no bank holds. A real one appears only
   in a benign role: a public website a scenario's staff browse, an ISP's range their homes are drawn
   from. Never put a real party in a hostile role: an attacker's address, a fraud's account.
3. **No real secrets anywhere, tests included.** Tests never call Anthropic's API; they run the loop
   against a stand-in.

## How to make a change

1. Open an issue first for anything larger than a fix, so we can agree on the shape.
2. Work on a branch. Keep one change per pull request.
3. Run the checks:

   ```sh
   uv sync --frozen --group dev
   uv run ruff check . && uv run ruff format --check .
   docker build -f harness/Dockerfile --target interpreter -t one-tool-agent:interpreter .
   uv run pytest
   ```

   Without the image, the sandbox's tests are skipped; CI builds it and runs them.
4. After a change to the statistics or the runs, regenerate `RESULTS.md` with
   `uv run python -m stats.results`; a test fails while it is stale.
5. Describe in the pull request what changed and how you checked it. A pull request merges when CI passes
   and a maintainer approves it.
6. Record a decision others will need to know about in [DECISIONS.md](DECISIONS.md): what, and why.

## Licence of contributions

This repository is source-available under the MIT License with the Commons Clause ([LICENSE](LICENSE)),
not open source. A contribution is accepted under that same licence, the terms everyone receives the
repository under. GitHub's Terms of Service say the same for any repository with a licence notice: you
license what you add "under the same terms" and agree that you have the right to (section D.6,
"Contributions Under Repository License"). Submit only what you have the right to license that way, and
do not copy in code under a licence that conflicts with it.
