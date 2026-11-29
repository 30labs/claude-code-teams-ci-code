"""Hold chapter 9's mention workflow and recorded runs to its claims."""

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from budget import mode, without_mode

from tests.test_runs import ACTION_INPUTS, actionlint

LAB = Path(__file__).resolve().parents[1]
WORKFLOWS = LAB / "team-repo/.github/workflows"
MENTION = WORKFLOWS / "claude-mention.yml"
RUNS = LAB.parent / "sessions/actions"
CHAPTER = LAB.parent / "09-claude-code-in-github-actions.md"
SERVER = LAB / "tools/comment_server.py"

sys.path.insert(0, str(LAB / "runs"))
import mention  # noqa: E402

PINNED = "4411a9e9b0283becf4b924f7bce360fd7756c78c"
TOOLS = [
    "ToolSearch",
    "Read",
    "mcp__github_comment__update_claude_comment",
]


def workflow() -> dict:
    return yaml.safe_load(MENTION.read_text())


def claude_step() -> dict:
    steps = workflow()["jobs"]["answer"]["steps"]
    return next(
        s
        for s in steps
        if s.get("uses", "").startswith(
            "anthropics/claude-code-action@"
        )
    )


def records() -> list[dict]:
    paths = [RUNS / "mention.json"] + sorted(
        (RUNS / "mention").glob("*.json")
    )
    assert len(paths) == 4, paths
    return [json.loads(p.read_text()) for p in paths]


@pytest.mark.parametrize(
    "path",
    sorted(WORKFLOWS.glob("*.yml")),
    ids=lambda p: p.name,
)
def test_every_workflow_passes_actionlint(path: Path) -> None:
    out = subprocess.run(
        [actionlint(), "-no-color", str(path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert out.returncode == 0, out.stdout + out.stderr


def test_mention_step_is_tag_mode_on_the_app_token() -> None:
    step = claude_step()
    assert set(step["with"]) <= ACTION_INPUTS
    # No prompt: tag mode. No github_token: the app's token.
    assert "prompt" not in step["with"]
    assert "github_token" not in step["with"]
    assert step["uses"].split("@")[1].startswith(PINNED)
    job = workflow()["jobs"]["answer"]
    assert job["permissions"] == {
        "contents": "read",
        "id-token": "write",
    }
    assert job["timeout-minutes"] == 20
    group = job["concurrency"]["group"]
    assert "github.event.issue.number" in group
    assert "github.event.pull_request.number" in group
    assert job["concurrency"]["cancel-in-progress"] is False


def test_mention_runs_only_on_created_comments() -> None:
    # PyYAML reads the bare key `on` as True.
    on = workflow()[True]
    assert on == {
        "issue_comment": {"types": ["created"]},
        "pull_request_review_comment": {"types": ["created"]},
    }
    cond = workflow()["jobs"]["answer"]["if"]
    assert (
        "contains(github.event.comment.body, '@claude')" in cond
    )
    for role in ("OWNER", "MEMBER", "COLLABORATOR"):
        assert f"== '{role}'" in cond


def test_each_record_ran_the_workflows_arguments() -> None:
    args = shlex.split(claude_step()["with"]["claude_args"])
    # The workflow names acceptEdits; the recorded runs had only
    # the action's auto.
    assert mode(args) == "acceptEdits"
    args = without_mode(args)
    for r in records():
        assert r["workflow_args"] == args
        assert r["action_commit"] == PINNED
        assert r["claude_code"] == "2.1.332"
        assert r["comment"] == mention.COMMENT
        assert r["tag_tools"] == mention.TAG_TOOLS
        assert r[
            "user_request"
        ] == mention.COMMENT.removeprefix("@claude ")


def test_no_record_names_this_machines_paths() -> None:
    for p in RUNS.rglob("mention*.json"):
        text = p.read_text()
        assert "/tmp" not in text and "/home" not in text, p
    for p in (RUNS / "mention").glob("*.json"):
        text = p.read_text()
        assert "/tmp" not in text and "/home" not in text, p


def test_each_run_answered_once_without_touching_code() -> None:
    for r in records():
        assert r["exit_status"] == 0
        assert r["subtype"] == "success"
        assert r["is_error"] is False
        assert r["num_turns"] == 4
        assert 7800 <= r["duration_ms"] <= 8800
        assert r["tool_calls"] == TOOLS
        assert r["permission_denials"] == []
        assert len(r["comment_updates"]) == 1


def test_each_comment_explains_the_bug_and_links_the_run() -> (
    None
):
    for r in records():
        body = r["comment_updates"][0]
        assert "2.5" in body
        assert "IndexError" in body
        assert "ValueError" in body
        assert "[View job run]" in body
        # Posted once, every box already ticked.
        assert "- [x]" in body and "- [ ]" not in body


def test_the_prompt_is_the_size_the_chapter_prints() -> None:
    for r in records():
        assert r["prompt_chars"] == 11986
    assert "11,986 characters" in CHAPTER.read_text()


def test_chapter_prints_the_recorded_costs() -> None:
    costs = [r["total_cost_usd"] for r in records()]
    text = " ".join(CHAPTER.read_text().split())
    assert f"US${costs[0]:.3f} for the first run" in text
    rest = sorted(costs[1:])
    assert f"US${rest[0]:.3f} to US${rest[-1]:.3f}" in text


def rpc(proc: subprocess.Popen, msg: dict) -> dict | None:
    assert proc.stdin and proc.stdout
    proc.stdin.write(json.dumps(msg) + "\n")
    proc.stdin.flush()
    if "id" not in msg:
        return None
    return json.loads(proc.stdout.readline())


def test_stand_in_server_records_each_body(
    tmp_path: Path,
) -> None:
    log = tmp_path / "comment.jsonl"
    proc = subprocess.Popen(
        [sys.executable, str(SERVER)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        env={**os.environ, "COMMENT_LOG": str(log)},
    )
    try:
        init = rpc(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": "2025-06-18"},
            },
        )
        assert init and init["result"]["serverInfo"][
            "name"
        ] == ("github_comment")
        rpc(
            proc,
            {
                "jsonrpc": "2.0",
                "method": "notifications/initialized",
            },
        )
        listed = rpc(
            proc,
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        )
        assert listed
        names = [t["name"] for t in listed["result"]["tools"]]
        assert names == ["update_claude_comment"]
        for i, body in enumerate(["first", "second"], start=3):
            done = rpc(
                proc,
                {
                    "jsonrpc": "2.0",
                    "id": i,
                    "method": "tools/call",
                    "params": {
                        "name": "update_claude_comment",
                        "arguments": {"body": body},
                    },
                },
            )
            assert done and "result" in done
        unknown = rpc(
            proc,
            {"jsonrpc": "2.0", "id": 9, "method": "nope"},
        )
        assert unknown and unknown["error"]["code"] == -32601
    finally:
        assert proc.stdin and proc.stdout
        proc.stdin.close()
        proc.wait(timeout=10)
        proc.stdout.close()
    lines = log.read_text().splitlines()
    assert [json.loads(x)["body"] for x in lines] == [
        "first",
        "second",
    ]
