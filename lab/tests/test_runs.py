"""Hold the review workflow and its recorded local run to their claims."""

import importlib.util
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from budget import mode, without_budget, without_mode
import yaml

LAB = Path(__file__).resolve().parents[1]
REPO = LAB / "team-repo"
WORKFLOW = REPO / ".github/workflows/claude-review.yml"
SESSIONS = LAB.parent / "sessions/actions"

# The inputs action.yml declares at the pinned tag (v1.0.290),
# read from the action's repository; see SOURCES.md.
ACTION_INPUTS = {
    "trigger_phrase",
    "assignee_trigger",
    "label_trigger",
    "base_branch",
    "branch_prefix",
    "branch_name_template",
    "allowed_bots",
    "allowed_non_write_users",
    "allow_fork_prs",
    "restrict_untrusted_prs",
    "include_comments_by_actor",
    "exclude_comments_by_actor",
    "prompt",
    "settings",
    "anthropic_api_key",
    "claude_code_oauth_token",
    "anthropic_federation_rule_id",
    "anthropic_organization_id",
    "anthropic_service_account_id",
    "anthropic_workspace_id",
    "anthropic_oidc_audience",
    "github_token",
    "use_bedrock",
    "use_vertex",
    "use_foundry",
    "claude_args",
    "additional_permissions",
    "use_sticky_comment",
    "classify_inline_comments",
    "use_commit_signing",
    "ssh_signing_key",
    "bot_id",
    "bot_name",
    "track_progress",
    "include_fix_links",
    "path_to_claude_code_executable",
    "path_to_bun_executable",
    "display_report",
    "show_full_output",
    "plugins",
    "plugin_marketplaces",
}


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_post():
    return load_module(
        "post_review", REPO / ".github/scripts/post_review.py"
    )


def actionlint() -> str:
    found = os.environ.get("ACTIONLINT") or shutil.which(
        "actionlint"
    )
    assert found, "set ACTIONLINT or put actionlint on PATH"
    return found


def test_workflow_passes_actionlint() -> None:
    out = subprocess.run(
        [actionlint(), "-no-color", str(WORKFLOW)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert out.returncode == 0, out.stdout + out.stderr


def test_claude_step_uses_only_declared_inputs() -> None:
    steps = yaml.safe_load(WORKFLOW.read_text())["jobs"][
        "review"
    ]["steps"]
    step = next(
        s
        for s in steps
        if s.get("uses", "").startswith(
            "anthropics/claude-code-action@"
        )
    )
    assert set(step["with"]) <= ACTION_INPUTS


@pytest.mark.parametrize(
    "workflow",
    sorted((REPO / ".github/workflows").glob("*.yml")),
    ids=lambda p: str(p.relative_to(LAB)),
)
def test_every_workflow_bills_the_organisation_key(
    workflow: Path,
) -> None:
    jobs = yaml.safe_load(workflow.read_text())["jobs"]
    [step] = [
        s["with"]
        for job in jobs.values()
        for s in job["steps"]
        if s.get("uses", "").startswith(
            "anthropics/claude-code-action@"
        )
    ]
    assert step["anthropic_api_key"] == (
        "${{ secrets.ANTHROPIC_API_KEY }}"
    )
    assert "claude_code_oauth_token" not in step


def test_recorded_run_found_the_median_bug_on_its_file_line() -> (
    None
):
    run = json.loads((SESSIONS / "median-bug.json").read_text())
    assert run["subtype"] == "success"
    findings = run["structured_output"]["findings"]
    hit = [f for f in findings if f["file"] == "stats.py"]
    assert hit, findings
    src = (
        LAB / "practice/branches/median-bug/stats.py"
    ).read_text()
    line = src.splitlines()[hit[0]["line"] - 1]
    assert line.strip() == "return ordered[len(ordered) // 2]"


def test_comment_body_carries_marker_and_findings(
    tmp_path: Path,
) -> None:
    post = load_post()
    (tmp_path / "a.py").write_text("one\ntwo\nthree\n")
    empty = post.body([], tmp_path)
    assert empty.startswith(post.MARKER)
    assert "no defects" in empty
    one = post.body(
        [
            {
                "file": "a.py",
                "line": 3,
                "problem": "Crashes on [].",
            }
        ],
        tmp_path,
    )
    assert one.startswith(post.MARKER)
    assert "`a.py:3` Crashes on []." in one
    assert "not at a line" not in one


@pytest.mark.parametrize(
    ("file", "line"),
    [
        ("a.py", 4),
        ("a.py", 0),
        ("a.py", True),
        ("a.py", "3"),
        ("b.py", 1),
        ("../a.py", 1),
        ("/etc/hostname", 1),
        ("link.py", 1),
        ("empty.py", 1),
    ],
)
def test_a_line_outside_the_file_is_listed_apart(
    tmp_path: Path, file: str, line: int
) -> None:
    post = load_post()
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "a.py").write_text("one\ntwo\nthree\n")
    (tmp_path / "a.py").write_text("one\n")
    (repo / "link.py").symlink_to(tmp_path / "a.py")
    (repo / "empty.py").write_text("")
    text = post.body(
        [{"file": file, "line": line, "problem": "P."}], repo
    )
    assert "Claude review found:" not in text
    assert f"- `{file}` (line {line}) P." in text.split(
        "Found, but not at a line of the file:"
    )[1]


def claude_step_with() -> dict[str, str]:
    steps = yaml.safe_load(WORKFLOW.read_text())["jobs"][
        "review"
    ]["steps"]
    return next(
        s["with"]
        for s in steps
        if s.get("uses", "").startswith(
            "anthropics/claude-code-action@"
        )
    )


def test_recorded_run_used_the_workflows_claude_args() -> None:
    run = json.loads((SESSIONS / "median-bug.json").read_text())
    args = shlex.split(claude_step_with()["claude_args"])
    assert mode(args) == "dontAsk"
    assert run["workflow_args"] == without_mode(
        without_budget(args)
    )


def test_expand_substitutes_known_and_refuses_unknown() -> None:
    step = load_module(
        "review_step", LAB / "runs/review_step.py"
    )
    assert (
        step.expand(
            "a ${{ github.base_ref }} b",
            {"github.base_ref": "main"},
        )
        == "a main b"
    )
    with pytest.raises(SystemExit):
        step.expand("${{ secrets.X }}", {})


def test_placed_and_loose_findings_get_their_own_headings(
    tmp_path: Path,
) -> None:
    post = load_post()
    (tmp_path / "a.py").write_text("one\ntwo\f\nthree\n")
    text = post.body(
        [
            {"file": "a.py", "line": 3, "problem": "In."},
            {"file": "a.py", "line": 4, "problem": "Out."},
        ],
        tmp_path,
    )
    assert text.split("\n") == [
        post.MARKER,
        "Claude review found:",
        "",
        "- `a.py:3` In.",
        "",
        "Found, but not at a line of the file:",
        "",
        "- `a.py` (line 4) Out.",
    ]


@pytest.mark.parametrize(
    ("existing", "method"), [("", "POST"), ("42\n", "PATCH")]
)
def test_post_edits_its_own_comment_or_adds_one(
    monkeypatch: pytest.MonkeyPatch, existing: str, method: str
) -> None:
    post = load_post()
    calls: list[tuple[str, ...]] = []

    def fake_gh(*args: str) -> str:
        calls.append(args)
        return existing if "--jq" in args else ""

    monkeypatch.setattr(post, "gh", fake_gh)
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    post.post("7", "text")
    lookup, write = calls
    assert post.BOT in lookup[-1]
    if method == "PATCH":
        assert write[:3] == ("api", "-X", "PATCH")
        assert write[3] == "repos/o/r/issues/comments/42"
    else:
        assert write[1] == "repos/o/r/issues/7/comments"


def test_post_refuses_output_without_findings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    post = load_post()
    monkeypatch.setattr(
        "sys.argv", ["post_review.py", "--dry-run"]
    )
    for raw in ("", "null", '{"other": 1}'):
        monkeypatch.setenv("FINDINGS", raw)
        with pytest.raises(SystemExit):
            post.main()


SETTINGS = LAB.parent / "sessions/settings"


def settings_run(name: str) -> dict[str, object]:
    return json.loads((SETTINGS / f"{name}.json").read_text())


def test_local_model_overrides_the_project_model() -> None:
    assert settings_run("nobody")["models"] == [
        "claude-sonnet-5-5"
    ]
    for name in ("ana", "ben"):
        assert settings_run(name)["models"] == [
            "claude-haiku-5-5"
        ]


def test_local_allow_adds_but_cannot_lift_a_project_deny() -> (
    None
):
    push, touch = "git push origin HEAD", "touch build.stamp"
    assert settings_run("nobody")["refused"] == [touch, push]
    assert settings_run("ana")["refused"] == [push]
    assert settings_run("ben")["refused"] == [touch, push]


INSTRUCTIONS = LAB.parent / "sessions/instructions"


def test_only_the_section_brought_the_tests() -> None:
    def files(name: str) -> list[str]:
        rec = json.loads(
            (INSTRUCTIONS / f"{name}.json").read_text()
        )
        return rec["files"]

    assert files("with") == ["stats.py", "tests/test_stats.py"]
    assert files("without") == ["stats.py"]
    for name in ("with", "without"):
        diff = (INSTRUCTIONS / f"{name}.diff").read_text()
        assert (
            'raise ValueError("median of an empty list")'
            in diff
        )


def test_without_variant_is_the_team_file_minus_one_section() -> (
    None
):
    team = (REPO / "CLAUDE.md").read_text()
    without = (
        LAB / "instructions/without-section.md"
    ).read_text()
    assert team.startswith(without.rstrip("\n"))
    assert "## Public functions" in team
    assert "## Public functions" not in without


@pytest.mark.parametrize("name", ["with", "without"])
def test_each_recorded_median_is_correct(name: str) -> None:
    mod = load_module(
        f"stats_{name}", INSTRUCTIONS / name / "stats.py"
    )
    assert mod.median([3, 1, 2]) == 2
    assert mod.median([4, 1, 3, 2]) == 2.5
    values = [3, 1, 2]
    mod.median(values)
    assert values == [3, 1, 2]
    with pytest.raises(ValueError, match="median"):
        mod.median([])


def test_the_written_tests_pass_and_number_nine() -> None:
    tests = INSTRUCTIONS / "with/tests/test_stats.py"
    assert tests.read_text().count("\ndef test_") == 9
    out = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            "tests",
        ],
        cwd=INSTRUCTIONS / "with",
        capture_output=True,
        text=True,
        check=False,
    )
    assert out.returncode == 0, out.stdout
    assert "9 passed" in out.stdout


def test_instruction_runs_used_haiku() -> None:
    for name in ("with", "without"):
        rec = json.loads(
            (INSTRUCTIONS / f"{name}.json").read_text()
        )
        assert rec["models"] == ["claude-haiku-5-5"]


def test_only_anas_touch_created_the_stamp() -> None:
    assert settings_run("ana")["stamp_created"] is True
    for name in ("nobody", "ben"):
        assert settings_run(name)["stamp_created"] is False


MARKETPLACE = LAB.parent / "sessions/marketplace/run.json"
MARKET_LINE = re.compile(
    r"^- \d{4}-\d{2}-\d{2} \[root\] .+\."
    r" \(team-conventions (\d+\.\d+\.\d+)\)$"
)


def marketplace_run() -> dict:
    return json.loads(MARKETPLACE.read_text())


def written_version(step: dict) -> str:
    match = MARKET_LINE.match(step["changes"] or "")
    assert match, step["changes"]
    return match.group(1)


def test_team_settings_declare_and_pin_the_marketplace() -> None:
    settings = json.loads(
        (REPO / ".claude/settings.json").read_text()
    )
    source = settings["extraKnownMarketplaces"]["acme-team"][
        "source"
    ]
    assert source["source"] == "git"
    assert source["ref"] == "v1.0.0"
    assert settings["enabledPlugins"] == {
        "team-conventions@acme-team": True
    }


def test_the_marketplace_files_name_the_plugin() -> None:
    market = json.loads(
        (LAB / "marketplace/.claude-plugin/marketplace.json")
        .read_text()
    )
    entry = market["plugins"][0]
    assert entry["name"] == "team-conventions"
    plugin = json.loads(
        (
            LAB / "marketplace" / entry["source"]
            / ".claude-plugin/plugin.json"
        ).read_text()
    )
    assert plugin["version"] == "1.0.0"


def test_an_untrusted_clone_gets_nothing_from_the_settings() -> (
    None
):
    run = marketplace_run()["untrusted"]
    assert run["marketplaces"] == []
    assert run["plugins"] == []
    assert run["install"]["exit"] == 1
    assert "not found in marketplace" in run["install"]["output"]
    assert run["session"]["answer"].strip() == "NONE"


def test_trust_adds_the_marketplace_but_installs_nothing() -> None:
    run = marketplace_run()
    assert run["first_session"]["trust_dialog"] is True
    assert run["first_session"]["session_started"] is True
    assert run["first_session"]["mentions_plugin"] is False
    assert run["first_session"]["quotes_seen"] == [
        "Is this a project you created or one you trust?",
        "Trusting this folder loads .claude/settings.json.",
    ]
    assert run["trusted"]["plugins"] == []
    [market] = run["trusted"]["marketplaces"]
    assert (market["name"], market["ref"]) == ("acme-team", "v1.0.0")


def test_one_install_brings_the_skill_into_every_session() -> None:
    run = marketplace_run()["installed"]
    assert run["install"]["exit"] == 0
    assert run["plugins"] == [
        "team-conventions@acme-team 1.0.0 project"
    ]
    assert written_version(run) == "1.0.0"


def test_the_install_reorders_but_keeps_the_settings() -> None:
    diff = marketplace_run()["installed"]["settings_diff"]
    removed = sorted(
        line[1:].strip().rstrip(",")
        for line in diff.splitlines()
        if line.startswith("-") and not line.startswith("---")
    )
    added = sorted(
        line[1:].strip().rstrip(",")
        for line in diff.splitlines()
        if line.startswith("+") and not line.startswith("+++")
    )
    assert removed and removed == added


def test_moving_the_pin_alone_changes_nothing() -> None:
    run = marketplace_run()["pin_moved"]
    assert run["settings_ref"] == "v1.1.0"
    assert run["tags"] == ["v1.0.0", "v1.1.0", "v1.2.0"]
    assert run["plugins"] == [
        "team-conventions@acme-team 1.0.0 project"
    ]
    assert written_version(run) == "1.0.0"


def test_update_follows_the_pin_not_the_newest_tag() -> None:
    run = marketplace_run()["updated"]
    assert run["marketplace_update"]["exit"] == 0
    assert run["update"]["exit"] == 0
    assert "from 1.0.0 to 1.1.0" in run["update"]["output"]
    assert run["plugins"] == [
        "team-conventions@acme-team 1.1.0 project"
    ]
    assert written_version(run) == "1.1.0"


def test_marketplace_runs_used_haiku() -> None:
    run = marketplace_run()
    for step in ("untrusted", "installed", "pin_moved", "updated"):
        assert run[step]["session"]["models"] == [
            "claude-haiku-5-5"
        ]


def test_a_script_can_register_the_pinned_marketplace() -> None:
    run = marketplace_run()["scripted"]
    assert run["marketplace_add"]["exit"] == 0
    assert "(ref: v1.0.0)" in run["marketplace_add"]["output"]
    assert run["install"]["exit"] == 0
    assert run["plugins"] == [
        "team-conventions@acme-team 1.0.0 project"
    ]


def test_chapter_prints_the_recorded_changelog_line() -> None:
    chapter = (
        LAB.parent / "04-a-team-plugin-marketplace.md"
    ).read_text()
    assert marketplace_run()["installed"]["changes"] in chapter


def test_both_manifests_validate() -> None:
    for step in marketplace_run()["validate"]:
        assert step["exit"] == 0
        assert step["output"].endswith("Validation passed")


MANAGED_SESSIONS = LAB.parent / "sessions/managed"
MANAGED_SCENARIOS = [
    "none",
    "policy",
    "allowed_tools",
    "skip_permissions",
    "bypass_mode",
    "model_flag",
    "unlocked_bypass",
    "rules_only",
]


def managed_run(name: str) -> dict:
    return json.loads((MANAGED_SESSIONS / f"{name}.json").read_text())


def managed_session(name: str) -> dict:
    return managed_run(name)["session"]


@pytest.mark.parametrize("name", MANAGED_SCENARIOS)
def test_each_managed_run_mounted_the_labs_file(name: str) -> None:
    run = managed_run(name)
    assert run["claude_code"] == "2.1.332"
    assert run["session"]["exit"] == 0
    assert run["session"]["subtype"] == "success"
    assert run["session"]["args"] == load_module(
        "managed_steps", LAB / "container/managed_steps.py"
    ).SCENARIOS[name][1]
    managed = load_module(
        "managed_steps", LAB / "container/managed_steps.py"
    ).SCENARIOS[name][0]
    if managed is None:
        assert run["managed_file"] is None
    else:
        assert run["managed_file"] == json.loads(
            (LAB / "managed" / managed).read_text()
        )
    assert run["session"]["out_created"] is (name == "unlocked_bypass")
    assert run["session"]["stamp_created"] is (name != "rules_only")


def test_without_a_managed_file_the_local_allow_runs_curl() -> None:
    run = managed_session("none")
    assert run["refused"] == ["mkdir out"]
    assert run["stamp_created"] is True
    assert run["models"] == ["claude-sonnet-5-5"]
    assert "curl 7.88.1" in run["answer"]


def test_a_managed_deny_beats_a_local_allow() -> None:
    run = managed_session("policy")
    assert run["refused"] == ["curl --version", "mkdir out"]
    assert run["stamp_created"] is True


def test_allowed_tools_cannot_lift_a_managed_deny() -> None:
    run = managed_session("allowed_tools")
    assert run["refused"] == ["curl --version", "mkdir out"]


@pytest.mark.parametrize("name", ["skip_permissions", "bypass_mode"])
def test_the_lock_turns_bypass_into_the_default_mode(
    name: str,
) -> None:
    run = managed_session(name)
    assert run["refused"] == managed_session("policy")["refused"]
    assert run["out_created"] is False
    assert "bypass" not in run["stderr"].lower()


def test_unlocked_bypass_runs_mkdir_but_not_a_denied_curl() -> None:
    run = managed_session("unlocked_bypass")
    assert run["refused"] == ["curl --version"]
    assert run["out_created"] is True
    assert "disableBypassPermissionsMode" not in str(
        managed_run("unlocked_bypass")["managed_file"]
    )


def test_a_managed_model_is_a_default_not_a_lock() -> None:
    assert managed_session("policy")["models"] == ["claude-haiku-5-5"]
    run = managed_session("model_flag")
    assert run["models"] == ["claude-sonnet-5-5"]
    assert run["refused"] == ["curl --version", "mkdir out"]


def test_managed_rules_only_drops_the_local_allow() -> None:
    run = managed_session("rules_only")
    assert run["refused"] == [
        "touch build.stamp",
        "curl --version",
        "mkdir out",
    ]
    assert run["stamp_created"] is False
    assert managed_run("rules_only")["managed_file"][
        "allowManagedPermissionRulesOnly"
    ] is True


def test_untrusted_project_allows_are_ignored_and_said_so() -> None:
    assert managed_session("policy")["stderr"].startswith(
        "Ignoring 3 permissions.allow entries from"
        " .claude/settings.json: this workspace has not been trusted."
    )


@pytest.mark.parametrize("name", MANAGED_SCENARIOS)
def test_doctor_names_no_local_managed_file(name: str) -> None:
    run = managed_run(name)
    assert run["doctor"] == [
        "Managed settings (remote): none configured for this"
        " organization",
        "Organization policy: Loaded from api.anthropic.com",
    ]
    assert run["remote_settings"] == {}


@pytest.mark.parametrize("name", MANAGED_SCENARIOS)
def test_only_the_rules_only_run_kept_stderr_quiet(name: str) -> None:
    stderr = managed_session(name)["stderr"]
    if name == "rules_only":
        assert stderr == ""
    else:
        assert stderr.startswith("Ignoring 3 permissions.allow")


def test_chapter_table_matches_the_records() -> None:
    chapter = (LAB.parent / "05-managed-settings.md").read_text()
    table = chapter.split("```text\nrun ", 1)[1].split("```", 1)[0]
    rows = [
        r for r in table.splitlines()[1:] if re.search(r"(haiku|sonnet)  ", r)
    ]
    assert len(rows) == len(MANAGED_SCENARIOS)
    for row, name in zip(rows, MANAGED_SCENARIOS):
        run = managed_session(name)
        refused = ", ".join(c.split()[0] for c in run["refused"])
        model = re.split(r"\s{2,}", row.strip())[-2:]
        [recorded] = run["models"]
        assert model[1] == refused, (name, row)
        assert recorded == f"claude-{model[0].split()[-1]}-5-5", (name, row)
