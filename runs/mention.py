"""Run the mention workflow's Claude step locally.

Usage: uv run python runs/mention.py [--repeat N]

Builds the median-bug practice repository (review_step's
practice_repo), then gives Claude Code the first message the
action's tag mode would send for a comment on that pull request.
The message is built by the action's own code at the pinned tag
(tools/tag_prompt.ts, run with bun on a checkout of that tag),
and the run gets the flags tag mode adds and the workflow's
claude_args after them, in the order the action joins them.

Two things differ from a runner, and the record says so. The
action's github_comment MCP server, which edits a GitHub
comment, is replaced by tools/comment_server.py, which records
each body it is sent. And the git and CI tools tag mode also
allows are left out: they need the runner's token and the
action's wrapper scripts, and answering a question uses neither.

Each run is written to sessions/actions/mention.json, or with
--repeat N to sessions/actions/mention/<i>.json.
"""

import argparse
import datetime
import json
import os
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

from review_step import (
    LOCAL_ONLY,
    claude_step,
    git,
    practice_repo,
)

LAB = Path(__file__).resolve().parents[1]
WORKFLOW = (
    LAB / "team-repo/.github/workflows/claude-mention.yml"
)
SESSIONS = LAB.parent / "sessions" / "actions"
SERVER = LAB / "tools/comment_server.py"
TAG_PROMPT = LAB / "tools/tag_prompt.ts"
ACTION_REPO = (
    "https://github.com/anthropics/claude-code-action.git"
)
BRANCH = "median-bug"
COMMENT = (
    "@claude why does median give the wrong answer for"
    " [1, 2, 3, 4]? Please explain; don't change any code."
)
# Tag mode's own tools, as src/modes/tag/index.ts lists them,
# less the git wrappers and the CI server (see the docstring).
TAG_TOOLS = [
    "Glob",
    "Grep",
    "LS",
    "Read",
    "mcp__github_comment__update_claude_comment",
]


def pinned_sha(workflow: Path) -> str:
    uses = claude_step_uses(workflow)
    return uses.split("@", 1)[1].split()[0]


def claude_step_uses(workflow: Path) -> str:
    text = workflow.read_text()
    for line in text.splitlines():
        line = line.strip()
        if line.startswith(
            "uses: anthropics/claude-code-action@"
        ):
            return line.removeprefix("uses: ")
    raise SystemExit(f"no action step in {workflow}")


def action_checkout(sha: str, dest: Path) -> None:
    git(dest.parent, "init", "-q", str(dest))
    git(dest, "fetch", "-q", "--depth", "1", ACTION_REPO, sha)
    git(dest, "checkout", "-q", "FETCH_HEAD")
    subprocess.run(
        [
            "bun",
            "install",
            "--ignore-scripts",
            "--frozen-lockfile",
        ],
        cwd=dest,
        check=True,
        capture_output=True,
    )


def event(work: Path) -> dict:
    numstat = subprocess.run(
        ["git", "diff", "--numstat", "origin/main...HEAD"],
        cwd=work,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split("\n")
    files = []
    for row in filter(None, numstat):
        added, deleted, path = row.split("\t")
        files.append(
            {
                "path": path,
                "additions": int(added),
                "deletions": int(deleted),
            }
        )
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=work,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    return {
        "repository": "team/stats",
        "number": 7,
        "title": "Add median",
        "body": "Adds median() next to mean().",
        "author": "ana",
        "commenter": "ben",
        "comment": COMMENT,
        "created_at": "2026-11-29T12:00:00Z",
        "trigger_phrase": "@claude",
        "base": "main",
        "head": BRANCH,
        "head_sha": head,
        "additions": sum(f["additions"] for f in files),
        "deletions": sum(f["deletions"] for f in files),
        "files": files,
    }


def build_message(action: Path, spec: dict) -> dict:
    out = subprocess.run(
        ["bun", "run", str(TAG_PROMPT), str(action)],
        input=json.dumps(spec),
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(out.stdout)


def run_once(action: Path, args: list[str]) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        work = practice_repo(BRANCH, root)
        spec = event(work)
        message = build_message(action, spec)
        log = root / "comment.jsonl"
        config = {
            "mcpServers": {
                "github_comment": {
                    "command": sys.executable,
                    "args": [str(SERVER)],
                    "env": {"COMMENT_LOG": str(log)},
                }
            }
        }
        tag_args = [
            "--mcp-config",
            json.dumps(config),
            "--permission-mode",
            "auto",
            "--allowedTools",
            ",".join(TAG_TOOLS),
        ]
        blocks = [{"type": "text", "text": message["prompt"]}]
        if message["user_request"]:
            blocks.append(
                {
                    "type": "text",
                    "text": message["user_request"],
                }
            )
        first = {
            "type": "user",
            "message": {"role": "user", "content": blocks},
        }
        cmd = [
            "claude",
            "-p",
            "--input-format",
            "stream-json",
            "--output-format",
            "stream-json",
            "--verbose",
            *tag_args,
            *args,
            *LOCAL_ONLY,
        ]
        env = {
            k: v
            for k, v in os.environ.items()
            if k != "ANTHROPIC_API_KEY"
        }
        try:
            out = subprocess.run(
                cmd,
                cwd=work,
                env=env,
                input=json.dumps(first) + "\n",
                capture_output=True,
                text=True,
                timeout=900,
                check=False,
            )
        except subprocess.TimeoutExpired:
            sys.exit("claude ran past 900 s; nothing recorded")
        updates = []
        if log.exists():
            updates = [
                json.loads(line)["body"]
                for line in log.read_text().splitlines()
            ]
    events = []
    for line in out.stdout.splitlines():
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            continue  # not a stream-json event
    result = next(
        (e for e in events if e.get("type") == "result"), None
    )
    # A failed run must not replace the record a chapter cites.
    if out.returncode != 0 or result is None:
        sys.exit(
            f"claude exited {out.returncode} without a result;"
            f" nothing recorded: {out.stderr[-2000:]}"
        )
    tools = [
        block["name"]
        for e in events
        if e.get("type") == "assistant"
        for block in e["message"]["content"]
        if block.get("type") == "tool_use"
    ]
    record = {
        "exit_status": out.returncode,
        "subtype": result.get("subtype"),
        "is_error": result.get("is_error"),
        "num_turns": result.get("num_turns"),
        "duration_ms": result.get("duration_ms"),
        "total_cost_usd": result.get("total_cost_usd"),
        "tool_calls": tools,
        "permission_denials": [
            d.get("tool_name")
            for d in result.get("permission_denials", [])
        ],
        "final_text": result.get("result"),
        "comment_updates": updates,
        "user_request": message["user_request"],
        "prompt_chars": len(message["prompt"]),
        "stderr": out.stderr[-2000:],
    }
    # Records name the checkout, never this machine's paths.
    text = json.dumps(record)
    for path, name in ((work, "$WORK"), (root, "$TMP")):
        text = text.replace(str(path), name)
    return json.loads(text)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeat", type=int, default=0)
    opts = parser.parse_args()
    step = claude_step(WORKFLOW)
    args = shlex.split(step["claude_args"])
    sha = pinned_sha(WORKFLOW)
    version = subprocess.run(
        ["claude", "--version"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()[0]
    with tempfile.TemporaryDirectory() as tmp:
        action = Path(tmp) / "action"
        action_checkout(sha, action)
        runs = max(opts.repeat, 1)
        for i in range(1, runs + 1):
            record = {
                "date": datetime.date.today().isoformat(),
                "claude_code": version,
                "action_commit": sha,
                "branch": BRANCH,
                "comment": COMMENT,
                "tag_tools": TAG_TOOLS,
                "workflow_args": args,
                "local_only_args": LOCAL_ONLY,
                **run_once(action, args),
            }
            if opts.repeat:
                dest = SESSIONS / "mention" / f"{i}.json"
            else:
                dest = SESSIONS / "mention.json"
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(json.dumps(record, indent=2) + "\n")
            print(
                f"recorded {dest.relative_to(LAB.parent)}:"
                f" {record['subtype']},"
                f" {len(record['comment_updates'])} updates,"
                f" US${record['total_cost_usd']}"
            )


if __name__ == "__main__":
    main()
