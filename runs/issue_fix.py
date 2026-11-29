"""Run the issue workflow's Claude step locally.

Usage: uv run python runs/issue_fix.py [--repeat N]
       [--accept-edits [--instructions]]

Builds the reports practice repository with an origin whose main
holds practice/reports/base, then does what the action's tag mode
does for an issue given the trigger label: it names the branch
and builds the first message with the action's own code at the
pinned tag (tools/issue_prompt.ts), creates the branch from main,
sets the commit identity from the action's bot_name and bot_id
defaults, and runs Claude Code with the tools tag mode allows,
the action's own git wrappers among them, and the workflow's
claude_args after them.

Two things differ from a runner, and the record says so. The
github_comment MCP server is replaced by tools/comment_server.py,
which records each body it is sent, and the CI status server is
left out. The origin is a bare repository on this machine.

After the run the record holds what a reviewer would see: the
commits on the branch at origin, their author, the diff against
main, and the practice tests run on a fresh clone of the branch.
It also holds what the push wrapper says when asked to push main.
Each run is written to sessions/actions/issue/<n>.json, or with
--accept-edits, which gives the run the permission mode tag mode
uses when the workflow's settings set another defaultMode, to
sessions/actions/issue-accept-edits/<n>.json. --instructions adds
practice/reports/instructions/CLAUDE.md to main, which names the
test command, and records under issue-instructed/.
"""

import argparse
import datetime
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from mention import action_checkout, pinned_sha
from review_step import LOCAL_ONLY, claude_step, git

LAB = Path(__file__).resolve().parents[1]
WORKFLOW = LAB / "team-repo/.github/workflows/claude-issue.yml"
PRACTICE = LAB / "practice/reports/base"
INSTRUCTIONS = LAB / "practice/reports/instructions/CLAUDE.md"
SESSIONS = LAB.parent / "sessions" / "actions" / "issue"
SERVER = LAB / "tools/comment_server.py"
ISSUE_PROMPT = LAB / "tools/issue_prompt.ts"
# The action's defaults for bot_name and bot_id (action.yml).
BOT_NAME = "claude[bot]"
BOT_ID = "41898282"
WRAPPERS = [
    "git-add.sh",
    "git-commit.sh",
    "git-push.sh",
    "git-rm.sh",
]
ISSUE = {
    "repository": "team/reports",
    "number": 12,
    "title": "Summary of an empty report crashes",
    "body": (
        "Saving a report with no values works, but asking for its"
        " summary fails with `ValueError: mean of an empty list`."
        '\n\nExpected: `summarise([])` returns `{"count": 0}`'
        " and no other figures, so the index can show the report"
        " as empty. Reports with values should be summarised as"
        " they are now."
    ),
    "author": "cara",
    "labeller": "ana",
    "label": "claude",
    "created_at": "2026-11-29T12:00:00Z",
    "base": "main",
}


def run(
    cwd: Path, *cmd: str, env=None
) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )


def origin_repo(
    root: Path, instructions: bool
) -> tuple[Path, Path]:
    origin, work = root / "origin.git", root / "work"
    git(root, "init", "-q", "--bare", "-b", "main", str(origin))
    git(root, "clone", "-q", str(origin), str(work))
    git(work, "config", "user.email", "dev@example.com")
    git(work, "config", "user.name", "Practice Dev")
    shutil.copytree(
        PRACTICE,
        work,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    if instructions:
        shutil.copy(INSTRUCTIONS, work / "CLAUDE.md")
    git(work, "add", "-A")
    git(work, "commit", "-q", "-m", "base")
    git(work, "push", "-q", "origin", "main")
    return origin, work


def with_inputs(step: dict[str, str]) -> dict:
    return {
        **ISSUE,
        "branch_prefix": step["branch_prefix"],
        "branch_name_template": step["branch_name_template"],
    }


def build_message(action: Path, spec: dict) -> dict:
    out = subprocess.run(
        ["bun", "run", str(ISSUE_PROMPT), str(action)],
        input=json.dumps(spec),
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(out.stdout)


def tag_tools(scripts: Path) -> list[str]:
    # src/modes/tag/index.ts, less the CI server.
    return [
        "Glob",
        "Grep",
        "LS",
        "Read",
        "mcp__github_comment__update_claude_comment",
        *(f"Bash({scripts / w}:*)" for w in WRAPPERS),
    ]


def review_view(origin: Path, branch: str, root: Path) -> dict:
    """What a reviewer sees: commits, diff and tests."""
    view = root / "review"
    git(
        root,
        "clone",
        "-q",
        "-b",
        branch,
        str(origin),
        str(view),
    )
    log = run(
        view,
        "git",
        "log",
        "--format=%an <%ae>%x09%s",
        "origin/main..HEAD",
    ).stdout.splitlines()
    diff = run(view, "git", "diff", "origin/main...HEAD").stdout
    stat = run(
        view, "git", "diff", "--numstat", "origin/main...HEAD"
    ).stdout.splitlines()
    tests = run(
        view,
        "uv",
        "run",
        "--quiet",
        "python",
        "-m",
        "pytest",
        "-q",
        "-p",
        "no:cacheprovider",
    )
    return {
        "commits": log,
        "files": [row.split("\t")[2] for row in stat],
        "diff": diff,
        "tests_exit": tests.returncode,
        "tests_tail": tests.stdout.strip().splitlines()[-1:],
    }


def run_once(
    action: Path,
    args: list[str],
    step: dict,
    mode: str,
    instructions: bool,
) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        origin, work = origin_repo(root, instructions)
        base_sha = run(
            work, "git", "rev-parse", "HEAD"
        ).stdout.strip()
        scripts = action / "scripts"
        spec = {
            **with_inputs(step),
            "base_sha": base_sha,
            "action_path": str(action),
        }
        message = build_message(action, spec)
        branch = message["branch"]
        # setupBranch: the new branch starts from the base branch.
        git(work, "checkout", "-q", "-b", branch)
        # configureGitAuth: the bot's identity for commits.
        git(work, "config", "user.name", BOT_NAME)
        git(
            work,
            "config",
            "user.email",
            f"{BOT_ID}+{BOT_NAME}@users.noreply.github.com",
        )
        # pinPushBranch: git-push.sh reads the one branch it may
        # update from this file.
        (scripts / ".push-branch").write_text(branch)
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
        tools = tag_tools(scripts)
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
            "--mcp-config",
            json.dumps(config),
            "--permission-mode",
            mode,
            "--allowedTools",
            ",".join(tools),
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
                timeout=1200,
                check=False,
            )
        except subprocess.TimeoutExpired:
            sys.exit("claude ran past 1200 s; nothing recorded")
        events = []
        for line in out.stdout.splitlines():
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue  # not a stream-json event
        result = next(
            (e for e in events if e.get("type") == "result"),
            None,
        )
        if out.returncode != 0 or result is None:
            sys.exit(
                f"claude exited {out.returncode} without a result;"
                f" nothing recorded: {out.stderr[-2000:]}"
            )
        calls = [
            block
            for e in events
            if e.get("type") == "assistant"
            for block in e["message"]["content"]
            if block.get("type") == "tool_use"
        ]
        heads = run(
            origin,
            "git",
            "for-each-ref",
            "--format=%(refname:short)",
            "refs/heads",
        ).stdout.split()
        refused = run(
            work, str(scripts / "git-push.sh"), "origin", "main"
        )
        updates = []
        if log.exists():
            updates = [
                json.loads(line)["body"]
                for line in log.read_text().splitlines()
            ]
        record = {
            "subtype": result.get("subtype"),
            "is_error": result.get("is_error"),
            "num_turns": result.get("num_turns"),
            "duration_ms": result.get("duration_ms"),
            "total_cost_usd": result.get("total_cost_usd"),
            "branch": branch,
            "tag_tools": tools,
            "tool_calls": [c["name"] for c in calls],
            "bash_commands": [
                c["input"].get("command", "")
                for c in calls
                if c["name"] == "Bash"
            ],
            "permission_denials": [
                d.get("tool_name")
                for d in result.get("permission_denials", [])
            ],
            "origin_branches": heads,
            "push_main": {
                "exit": refused.returncode,
                "stderr": refused.stderr.strip(),
            },
            "comment_updates": updates,
            "user_request": message["user_request"],
            "prompt": message["prompt"],
            "final_text": result.get("result"),
        }
        if branch in heads:
            record["review"] = review_view(origin, branch, root)
        text = json.dumps(record)
        for path, name in (
            (action, "$ACTION_PATH"),
            (work, "$WORK"),
            (root, "$TMP"),
        ):
            text = text.replace(str(path), name)
        return json.loads(text)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--accept-edits", action="store_true")
    parser.add_argument("--instructions", action="store_true")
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
    if opts.instructions and not opts.accept_edits:
        sys.exit(__doc__)
    mode = "acceptEdits" if opts.accept_edits else "auto"
    dest_dir = SESSIONS.with_name(
        "issue-instructed"
        if opts.instructions
        else "issue-accept-edits"
        if opts.accept_edits
        else "issue"
    )
    dest_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        action = Path(tmp) / "action"
        action_checkout(sha, action)
        for i in range(1, opts.repeat + 1):
            record = {
                "date": datetime.date.today().isoformat(),
                "claude_code": version,
                "action_commit": sha,
                "issue": ISSUE,
                "workflow_args": args,
                "local_only_args": LOCAL_ONLY,
                "permission_mode": mode,
                "instructions": opts.instructions,
                **run_once(
                    action, args, step, mode, opts.instructions
                ),
            }
            dest = dest_dir / f"{i}.json"
            dest.write_text(json.dumps(record, indent=2) + "\n")
            review = record.get("review", {})
            print(
                f"recorded {dest.relative_to(LAB.parent)}:"
                f" {record['subtype']},"
                f" {len(review.get('commits', []))} commits,"
                f" tests exit {review.get('tests_exit')},"
                f" US${record['total_cost_usd']}"
            )


if __name__ == "__main__":
    main()
