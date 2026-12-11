# Security policy

## Reporting a problem

Please report security problems privately through GitHub's private vulnerability reporting: open this
repository's **Security** tab and choose **Report a vulnerability**. You can also write to
security@familydigital.org, the security contact of Family Digital Foundation, which publishes this
project. Do not open a public issue, pull request or discussion for a security problem.

Useful things to include: what is affected, how to reproduce it, what an attacker gains, and any fix you
have in mind. If the problem involves an API key, describe it; never send the key itself.

We will acknowledge the report, keep you informed while we work on it, and credit you in the fix unless
you ask us not to.

## Supported versions

The `main` branch. There are no releases; a fix lands on `main`.

## What is in scope

- Any way for the model's code, run in the interpreter's container (`harness/sandbox.py`), to reach a
  network, the API key, the host's environment, or a file outside the run's working directory.
- Any way for the harness to write the API key into a run's records (`runs.jsonl`, `runs/*.json.gz`),
  its output or a container's environment other than Claude Code's.
- Any way for a run to spend past the limits the README documents (`--cap-usd`, a run's budget).

## What is not in scope

- Claude Code's container (`harness/claude_code.py`): it holds the API key and has an open network by
  design, as Claude Code always does, and its permission prompts are off. The README says so; run it only
  on tasks you trust.
- Docker itself, the images this repository builds on, and Anthropic's API and Claude Code: report those
  to their owners.
