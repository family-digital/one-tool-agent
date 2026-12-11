# Two images, built from the repository's root:
#
#   docker build -f harness/Dockerfile --target interpreter -t one-tool-agent:interpreter .
#   docker build -f harness/Dockerfile --target claude-code -t one-tool-agent:claude-code .
#
# `interpreter` is where the model's code runs: Python with the libraries the original runs' interpreter
# had, at the versions it had, and `repl.py`. `claude-code` adds Claude Code, at the version the original
# Claude Code runs used, for the baseline (`harness/claude_code.py`).

FROM python:3.15-slim@sha256:41ffdbb4535cfbbf0217721cee1e491b961b3e72f2bd53b5504317a11f3ad381 AS interpreter
RUN pip install --no-cache-dir --root-user-action=ignore \
        numpy==2.5.5 pandas==3.1.1 openpyxl==3.1.5 pyyaml==6.0.3 pydantic==2.14.4 \
        matplotlib==3.11.2 pillow==13.0.0
ENV MPLBACKEND=Agg MPLCONFIGDIR=/tmp/matplotlib PYTHONDONTWRITEBYTECODE=1
COPY harness/repl.py /opt/repl.py
WORKDIR /work

FROM node:22-slim@sha256:bb1bfa8eeb0ecbb463fc52f1b689d147b73f53cc57ab6cf0d22eb27504e27070 AS node

FROM interpreter AS claude-code
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && npm install -g --no-fund --no-audit @anthropic-ai/claude-code@2.1.340 \
    && mkdir -p /home/agent && chmod 1777 /home/agent
ENV HOME=/home/agent DISABLE_AUTOUPDATER=1 CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1
