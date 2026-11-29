"""Hold chapter 11's issue workflow and recorded runs to its claims."""

import json
import shlex
import sys
import tempfile
from pathlib import Path

import yaml
from budget import mode as named_mode, without_mode

LAB = Path(__file__).resolve().parents[1]
WORKFLOW = LAB / "team-repo/.github/workflows/claude-issue.yml"
RUNS = LAB.parent / "sessions/actions"
CHAPTER = LAB.parent / "11-agents-that-open-pull-requests.md"
INSTRUCTIONS = LAB / "practice/reports/instructions/CLAUDE.md"

sys.path.insert(0, str(LAB / "runs"))
import issue_fix

PINNED = "4411a9e9b0283becf4b924f7bce360fd7756c78c"
BRANCH = "claude/12-summary-of-an-empty-report"
SETUPS = {
    "issue": ("auto", False, 5),
    "issue-accept-edits": ("acceptEdits", False, 3),
    "issue-instructed": ("acceptEdits", True, 3),
}
ALLOWED = "uv run python -m pytest"
# The rule added after the recorded runs, for the command the team's
# CLAUDE.md names. The records ran without it.
ADDED = ["--allowedTools", "Bash(uv run pytest:*)"]
TEAM = LAB / "team-repo/CLAUDE.md"


def text() -> str:
    return " ".join(CHAPTER.read_text().split())


def records(setup: str) -> list[dict]:
    paths = sorted((RUNS / setup).glob("*.json"))
    assert len(paths) == SETUPS[setup][2], paths
    return [json.loads(p.read_text()) for p in paths]


def every() -> list[dict]:
    return [r for s in SETUPS for r in records(s)]


def pytest_calls(r: dict) -> list[str]:
    return [c for c in r["bash_commands"] if "-m pytest" in c]


def step() -> dict:
    jobs = yaml.safe_load(WORKFLOW.read_text())["jobs"]
    return next(
        s
        for s in jobs["fix"]["steps"]
        if s.get("uses", "").startswith(
            "anthropics/claude-code-action@"
        )
    )


def test_workflow_runs_on_the_label_with_small_permissions() -> (
    None
):
    wf = yaml.safe_load(WORKFLOW.read_text())
    # PyYAML reads the bare key `on` as True.
    assert wf[True] == {"issues": {"types": ["labeled"]}}
    job = wf["jobs"]["fix"]
    assert job["if"] == "github.event.label.name == 'claude'"
    assert job["permissions"] == {
        "contents": "read",
        "id-token": "write",
    }
    s = step()
    assert s["uses"].split("@")[1].split()[0] == PINNED
    assert s["with"]["label_trigger"] == "claude"
    assert s["with"]["branch_prefix"] == "claude/"


def test_each_record_ran_the_workflows_arguments() -> None:
    args = shlex.split(step()["with"]["claude_args"])
    assert f"Bash({ALLOWED}:*)" in args
    assert args[-2:] == ADDED
    args = args[:-2]
    # The workflow names acceptEdits. The records passed the mode
    # in the action's place, as permission_mode says, and no mode
    # in claude_args.
    assert named_mode(args) == "acceptEdits"
    args = without_mode(args)
    for setup, (mode, instructed, _) in SETUPS.items():
        for r in records(setup):
            assert r["action_commit"] == PINNED
            assert r["claude_code"] == "2.1.332"
            assert r["workflow_args"] == args
            assert r.get("permission_mode", "auto") == mode
            assert r.get("instructions", False) == instructed
            assert r["issue"] == issue_fix.ISSUE
            assert r["user_request"] is None


def test_team_claude_md_names_a_command_the_workflow_allows() -> (
    None
):
    line = next(
        x
        for x in TEAM.read_text().splitlines()
        if x.startswith("- Run the tests with `")
    )
    command = line.split("`")[1]
    args = shlex.split(step()["with"]["claude_args"])
    rules = [
        args[i + 1]
        for i, a in enumerate(args)
        if a == "--allowedTools"
    ]
    prefixes = [
        r.removeprefix("Bash(").removesuffix(":*)")
        for r in rules
    ]
    assert any(command.startswith(p + " ") for p in prefixes)


def test_no_record_names_this_machines_paths() -> None:
    for r in every():
        blob = json.dumps(r)
        for prefix in (
            "/home/",
            "/tmp/",
            str(Path.home()),
            tempfile.gettempdir(),
        ):
            assert prefix not in blob, prefix


def test_branch_comes_from_the_template_every_time() -> None:
    for r in every():
        assert r["branch"] == BRANCH
        assert sorted(r["origin_branches"]) == [BRANCH, "main"]
    assert f"became `{BRANCH}` in every run" in text()


def test_push_wrapper_refused_main_every_time() -> None:
    for r in every():
        assert r["push_main"] == {
            "exit": 1,
            "stderr": "Error: this session can only push to "
            f"{BRANCH} (got: main)",
        }
    assert (
        '"Error: this session can only push to'
        f' {BRANCH} (got: main)"' in text()
    )


def test_every_run_pushed_one_tested_commit_as_the_bot() -> (
    None
):
    author = (
        f"{issue_fix.BOT_NAME} <{issue_fix.BOT_ID}"
        f"+{issue_fix.BOT_NAME}@users.noreply.github.com>"
    )
    for r in every():
        assert r["subtype"] == "success"
        review = r["review"]
        assert len(review["commits"]) == 1
        assert review["commits"][0].startswith(author + "\t")
        assert review["files"] == [
            "reports/summary.py",
            "tests/test_reports.py",
        ]
        assert review["tests_exit"] == 0
        assert "+    if not values:\n" in review["diff"]
        assert (
            '+        return {"count": 0}\n' in review["diff"]
        )
        assert "\n-def summarise" not in review["diff"]
    assert f"`{author.split('<')[1].rstrip('>')}`" in text()


def ran_tests_before_push(r: dict, command: str) -> bool:
    cmds = r["bash_commands"]
    first_test = next(
        i for i, c in enumerate(cmds) if command in c
    )
    first_push = next(
        i for i, c in enumerate(cmds) if "git-push.sh" in c
    )
    return first_test < first_push


def test_auto_mode_tested_without_the_allowed_command() -> None:
    rs = records("issue")
    for r in rs:
        assert r["permission_denials"] == []
        ran = pytest_calls(r)
        assert ran and not any(ALLOWED in c for c in ran)
        assert all("python -m pytest" in c for c in ran)
        assert ran_tests_before_push(r, "python -m pytest")
    assert (
        sum(
            any(
                c.startswith("sed -i")
                for c in r["bash_commands"]
            )
            for r in rs
        )
        == 1
    )
    assert (
        "not one ran the command the allow rule names" in text()
    )


def test_accept_edits_refused_tests_and_said_so() -> None:
    for r in records("issue-accept-edits"):
        assert r["permission_denials"] == ["Bash", "Bash"]
        ran = pytest_calls(r)
        assert ran == [
            c for c in r["bash_commands"] if "pytest" in c
        ]
        assert len(ran) == 2
        assert not any(ALLOWED in c for c in ran)
        last = r["comment_updates"][-1]
        assert "I couldn't" in last and "pytest" in last
    quote = (
        "Not done: I couldn't run the test suite because running"
        " pytest needed approval I didn't have."
    )
    # The chapter quotes the first run, and says so.
    assert f'The first put it as "{quote}"' in text()
    first = records("issue-accept-edits")[0]["comment_updates"][
        -1
    ]
    assert quote.replace("Not done:", "**Not done:**") in first
    assert quote in text()


def test_instructions_made_the_allowed_command_run() -> None:
    rs = records("issue-instructed")
    for r in rs:
        assert any(ALLOWED in c for c in pytest_calls(r))
        assert ran_tests_before_push(r, ALLOWED)
        assert "passed" in r["comment_updates"][-1]
    assert sum(bool(r["permission_denials"]) for r in rs) == 2
    line = INSTRUCTIONS.read_text().splitlines()[-1]
    assert ALLOWED in line
    assert f'"{line.removeprefix("- ")}"' in text()


def test_every_run_left_a_create_pr_link() -> None:
    for r in every():
        last = r["comment_updates"][-1]
        link = f"compare/main...{BRANCH}?quick_pull=1&title="
        assert link in last and "&body=" in last


def test_chapter_prints_the_recorded_numbers() -> None:
    t = text()
    turns = [r["num_turns"] for r in every()]
    assert f"took {min(turns)} to {max(turns)} turns" in t
    labels = {
        "issue": "in `auto` mode",
        "issue-accept-edits": "in `acceptEdits`",
        "issue-instructed": "with the instruction",
    }
    for setup, label in labels.items():
        costs = [r["total_cost_usd"] for r in records(setup)]
        span = f"US${min(costs):.3f} to US${max(costs):.3f}"
        assert f"{span} {label}" in t, span
    total = sum(r["total_cost_usd"] for r in every())
    assert f"came to US${total:.2f}" in t
    sizes = {len(r["prompt"]) for r in every()}
    assert sizes == {12189}
    assert "12,189 characters long as recorded" in t
    assert "eleven times" in t and "All eleven" in t
