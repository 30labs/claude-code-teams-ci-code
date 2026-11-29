# A clean developer machine: git, Python, uv and one pinned Claude Code.
# The version matches what claude-code-action v1.0.290 installs.
FROM debian:bookworm-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       ca-certificates curl git python3 jq \
    && rm -rf /var/lib/apt/lists/*

RUN useradd --create-home dev
USER dev
WORKDIR /home/dev
ENV PATH=/home/dev/.local/bin:$PATH

ARG CLAUDE_CODE_VERSION=2.1.332
RUN curl -fsSL https://claude.ai/install.sh | bash -s -- "$CLAUDE_CODE_VERSION" \
    && claude --version
