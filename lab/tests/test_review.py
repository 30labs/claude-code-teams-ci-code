"""Hold chapter 10's prepare step, comment rules and runs to their claims."""

import importlib.util
import json
import os
import re
import shlex
import subprocess
import tomllib
from pathlib import Path

import pytest
from budget import mode, without_budget, without_mode
import yaml

LAB = Path(__file__).resolve().parents[1]
SCRIPTS = LAB / "team-repo/.github/scripts"
WORKFLOW = LAB / "team-repo/.github/workflows/claude-review.yml"
PRACTICE = LAB / "practice/reports"
FOCUS = PRACTICE / "base/.github/review-focus.toml"
REVIEWS = LAB.parent / "sessions/review"


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def prep():
    return load_module(
        "prepare_review", SCRIPTS / "prepare_review.py"
    )


def post():
    return load_module(
        "post_review_10", SCRIPTS / "post_review.py"
    )


def config() -> dict:
    return tomllib.loads(FOCUS.read_text())


def git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True
    )


def test_changes_counts_renames_once_and_binaries_as_zero(
    tmp_path: Path,
) -> None:
    origin, work = tmp_path / "o.git", tmp_path / "w"
    git(
        tmp_path,
        "init",
        "-q",
        "--bare",
        "-b",
        "main",
        str(origin),
    )
    git(tmp_path, "clone", "-q", str(origin), str(work))
    git(work, "config", "user.email", "a@example.com")
    git(work, "config", "user.name", "A")
    body = "".join(f"line {n}\n" for n in range(20))
    (work / "old.py").write_text(body)
    (work / "logo.png").write_bytes(b"\x89PNG\0\1")
    git(work, "add", "-A")
    git(work, "commit", "-q", "-m", "base")
    git(work, "push", "-q", "origin", "main")
    git(work, "switch", "-q", "-c", "b")
    (work / "sub").mkdir()
    git(work, "mv", "old.py", "sub/new.py")
    (work / "sub/new.py").write_text(body + "one more\n")
    (work / "logo.png").write_bytes(b"\x89PNG\0\2")
    (work / "added.py").write_text("x = 1\ny = 2\n")
    git(work, "add", "-A")
    git(work, "commit", "-q", "-m", "b")
    git(work, "push", "-q", "origin", "b")
    mod = prep()
    here = os.getcwd()
    os.chdir(work)
    try:
        sizes = mod.changes("main")
    finally:
        os.chdir(here)
    assert sizes == {
        "sub/new.py": 1,
        "logo.png": 0,
        "added.py": 2,
    }


def test_plan_without_a_config_reviews_everything() -> None:
    out = prep().plan({}, {"a.py": 500}, "main")
    assert out == {
        "diff": "git diff origin/main...HEAD",
        "focus": "",
        "lines": "500",
        "skip": "true",
        "limit": "400",
    }


def test_ignored_paths_leave_the_count_the_diff_and_the_focus() -> (
    None
):
    cfg = config()
    out = prep().plan(
        cfg, {"uv.lock": 900, "reports/stats.py": 4}, "main"
    )
    assert out["lines"] == "4"
    assert out["skip"] == "false"
    assert out["diff"] == (
        "git diff origin/main...HEAD -- . ':(exclude)uv.lock'"
    )
    assert out["focus"] == cfg["focus"][1]["text"].strip()
    lock_only = prep().plan(cfg, {"uv.lock": 900}, "main")
    assert lock_only["focus"] == ""
    assert lock_only["lines"] == "0"
    assert lock_only["skip"] == "true"


@pytest.mark.parametrize(
    ("sizes", "skip", "lines"),
    [
        ({"README.md": 30}, "true", "0"),
        ({"README.md": 900}, "true", "0"),
        ({"docs/guide.txt": 5, "uv.lock": 900}, "true", "0"),
        ({"README.md": 30, "reports/stats.py": 1}, "false", "31"),
        ({"reports/notes.md.py": 3}, "false", "3"),
    ],
)
def test_a_change_with_no_code_in_it_is_skipped(
    sizes: dict[str, int], skip: str, lines: str
) -> None:
    cfg = config()
    assert cfg["skip_if_only"] == ["*.md", "docs/"]
    out = prep().plan(cfg, sizes, "main")
    # A no-code change reports 0 lines, even past the limit, so
    # the post step does not call it too large.
    assert (out["skip"], out["lines"]) == (skip, lines)


def test_skip_starts_one_line_past_the_limit() -> None:
    cfg = config()
    limit = cfg["max_lines"]
    at = prep().plan(cfg, {"a.py": limit}, "main")
    over = prep().plan(cfg, {"a.py": limit + 1}, "main")
    assert (at["skip"], over["skip"]) == ("false", "true")


@pytest.mark.parametrize(
    "pattern",
    [
        "uv.lock",
        "vendor",
        "vendor/",
        "t/*",
        "*.lock",
        "docs/*.md",
    ],
)
def test_ignore_matches_what_git_excludes(
    tmp_path: Path, pattern: str
) -> None:
    files = [
        "uv.lock",
        "sub/uv.lock",
        "vendor/a.js",
        "vendor/deep/b.js",
        "vendored.py",
        "t/a/b.py",
        "t/c.py",
        "docs/x.md",
        "docs/api/y.md",
        "main.py",
    ]
    git(tmp_path, "init", "-q")
    for name in files:
        (tmp_path / name).parent.mkdir(
            parents=True, exist_ok=True
        )
        (tmp_path / name).write_text("x\n")
    git(tmp_path, "add", "-A")
    kept = subprocess.run(
        ["git", "ls-files", "--", ".", f":(exclude){pattern}"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split()
    ours = [
        f for f in files if not prep().matches(f, [pattern])
    ]
    assert sorted(ours) == sorted(kept)


def test_star_crosses_directories_in_a_focus_path() -> None:
    assert prep().matches("tests/unit/test_a.py", ["tests/*"])
    assert not prep().matches("reports/tests.py", ["tests/*"])


def test_outputs_survive_the_github_output_format(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "out"
    monkeypatch.setenv("GITHUB_OUTPUT", str(target))
    values = {"focus": "two\nlines\nEOF", "skip": "false"}
    prep().write(values)
    step = load_module(
        "review_step_10", LAB / "runs/review_step.py"
    )
    assert step.read_outputs(target.read_text()) == values


def test_the_workflow_feeds_the_prepare_outputs_to_both_steps() -> (
    None
):
    steps = yaml.safe_load(WORKFLOW.read_text())["jobs"][
        "review"
    ]["steps"]
    names = [s.get("id") for s in steps]
    assert names.index("prepare") < names.index("review")
    review = steps[names.index("review")]
    assert (
        review["if"] == "steps.prepare.outputs.skip != 'true'"
    )
    prompt = review["with"]["prompt"]
    assert "`${{ steps.prepare.outputs.diff }}`" in prompt
    assert prompt.rstrip().endswith(
        "${{ steps.prepare.outputs.focus }}"
    )
    assert steps[-1]["if"] == (
        "!cancelled()"
        " && steps.prepare.outcome == 'success'"
        " && steps.review.outcome != 'failure'"
    )
    env = steps[-1]["env"]
    for key in ("skip", "lines", "limit"):
        assert (
            env[key.upper()]
            == f"${{{{ steps.prepare.outputs.{key} }}}}"
        )


class FakeGh:
    def __init__(self, existing: str) -> None:
        self.existing = existing
        self.calls: list[tuple[str, ...]] = []

    def __call__(self, *args: str) -> str:
        self.calls.append(args)
        return self.existing if "--jq" in args else ""


@pytest.mark.parametrize(
    ("findings", "existing", "writes"),
    [
        ([], "", []),
        ([], "42\n", ["PATCH"]),
        (
            [{"file": "a", "line": 1, "problem": "P."}],
            "",
            ["POST"],
        ),
        (
            [{"file": "a", "line": 1, "problem": "P."}],
            "42\n",
            ["PATCH"],
        ),
    ],
)
def test_a_clean_review_only_edits_a_comment_already_there(
    monkeypatch: pytest.MonkeyPatch,
    findings: list,
    existing: str,
    writes: list[str],
) -> None:
    mod = post()
    gh = FakeGh(existing)
    monkeypatch.setattr(mod, "gh", gh)
    monkeypatch.setattr("sys.argv", ["post_review.py"])
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setenv("PR", "7")
    monkeypatch.delenv("SKIP", raising=False)
    monkeypatch.setenv(
        "FINDINGS", json.dumps({"findings": findings})
    )
    mod.main()
    made = [
        "PATCH" if "PATCH" in c else "POST"
        for c in gh.calls
        if "--jq" not in c
    ]
    assert made == writes


def test_a_skipped_review_says_so_on_the_pull_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mod = post()
    gh = FakeGh("")
    monkeypatch.setattr(mod, "gh", gh)
    monkeypatch.setattr("sys.argv", ["post_review.py"])
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setenv("PR", "7")
    monkeypatch.setenv("SKIP", "true")
    monkeypatch.setenv("LINES", "512")
    monkeypatch.setenv("LIMIT", "400")
    monkeypatch.delenv("FINDINGS", raising=False)
    mod.main()
    write = gh.calls[-1]
    assert write[1] == "repos/o/r/issues/7/comments"
    assert write[-1].startswith(f"body={mod.MARKER}\n")
    assert (
        "512 changed lines, past the limit of 400" in write[-1]
    )


@pytest.mark.parametrize(
    ("existing", "writes"), [("", []), ("42\n", ["PATCH"])]
)
def test_a_change_with_nothing_to_review_posts_nothing_new(
    monkeypatch: pytest.MonkeyPatch,
    existing: str,
    writes: list[str],
) -> None:
    mod = post()
    gh = FakeGh(existing)
    monkeypatch.setattr(mod, "gh", gh)
    monkeypatch.setattr("sys.argv", ["post_review.py"])
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setenv("PR", "7")
    monkeypatch.setenv("SKIP", "true")
    monkeypatch.setenv("LINES", "30")
    monkeypatch.setenv("LIMIT", "400")
    monkeypatch.delenv("FINDINGS", raising=False)
    mod.main()
    later = gh.calls[1:]
    assert [c[2] for c in later] == writes
    for call in later:
        assert call[-1] == f"body={mod.nothing_to_review()}"
        assert "no file the review reads" in call[-1]


# The practice branches carry the defects the chapter says they do.


def branch_module(branch: str, rel: str):
    name = f"{branch}_{rel}".replace("/", "_").replace("-", "_")
    return load_module(
        name, PRACTICE / "branches" / branch / rel
    )


def test_paging_bug_gives_an_empty_last_page() -> None:
    base = load_module(
        "base_paging", PRACTICE / "base/reports/paging.py"
    )
    bug = branch_module("paging-bug", "reports/paging.py")
    assert base.page_count(10, 5) == 2
    assert bug.page_count(10, 5) == 3
    assert bug.last_page(list(range(10)), 5) == []
    assert bug.last_page(list(range(7)), 5) == [5, 6]


def test_the_refactor_lets_an_absolute_name_out(
    tmp_path: Path,
) -> None:
    root = tmp_path / "saved"
    root.mkdir()
    paths = branch_module(
        "store-refactor", "reports/storage/paths.py"
    )
    outside = tmp_path / "secret.txt"
    assert paths.resolve_report(str(outside), root) == outside
    with pytest.raises(ValueError):
        paths.resolve_report("../secret.txt", root)
    base = load_module(
        "base_store", PRACTICE / "base/reports/store.py"
    )
    with pytest.raises(ValueError):
        base.report_path(str(outside), root)


def test_the_suffix_change_lists_by_suffix_and_fails_on_no_dir(
    tmp_path: Path,
) -> None:
    store = branch_module("list-suffix", "reports/store.py")
    (tmp_path / "a.txt").write_text("1\n")
    (tmp_path / "b.csv").write_text("2\n")
    (tmp_path / "c.txt").mkdir()
    assert store.list_reports(tmp_path) == ["a.txt"]
    assert store.list_reports(tmp_path, ".csv") == ["b.csv"]
    base = load_module(
        "base_store_l", PRACTICE / "base/reports/store.py"
    )
    assert base.list_reports(tmp_path / "missing") == []
    with pytest.raises(FileNotFoundError):
        store.list_reports(tmp_path / "missing")


# The recorded runs.


def runs(name: str) -> list[dict]:
    found = sorted((REVIEWS / name).glob("*.json"))
    assert found, name
    return [json.loads(p.read_text()) for p in found]


def lines_of(branch: str, rel: str) -> list[str]:
    return (
        (PRACTICE / "branches" / branch / rel)
        .read_text()
        .splitlines()
    )


ALL = [
    "paging-bug",
    "summary-range",
    "list-suffix",
    "store-refactor",
    "store-refactor-without-focus",
    "paging-bug-without-focus",
]


@pytest.mark.parametrize("name", ALL)
def test_each_run_used_the_workflows_args_and_its_focus(
    name: str,
) -> None:
    steps = yaml.safe_load(WORKFLOW.read_text())["jobs"][
        "review"
    ]["steps"]
    review = next(s for s in steps if s.get("id") == "review")
    full = shlex.split(review["with"]["claude_args"])
    assert mode(full) == "dontAsk"
    args = without_mode(without_budget(full))
    for run in runs(name):
        assert run["subtype"] == "success"
        assert run["workflow_args"] == args
        step = load_module(
            "review_step_p", LAB / "runs/review_step.py"
        )
        context = {"github.base_ref": "main"} | {
            f"steps.prepare.outputs.{k}": v
            for k, v in run["prepare"].items()
        }
        # Chapter 10's runs came before chapter 12's paragraph.
        prompt = step.without_guard(review["with"]["prompt"])
        assert run["prompt"] == step.expand(prompt, context)
        if name.endswith("-without-focus"):
            assert run["prepare"]["focus"] == ""
        else:
            assert run["prepare"]["focus"]
            assert run["prepare"]["focus"] in run["prompt"]
        text = json.dumps(run)
        assert "/tmp" not in text and "/home" not in text


def findings(run: dict) -> list[dict]:
    return run["structured_output"]["findings"]


def in_tests(run: dict) -> bool:
    return any(
        f["file"].startswith("tests/") for f in findings(run)
    )


@pytest.mark.parametrize(
    "name", ["paging-bug", "paging-bug-without-focus"]
)
def test_every_run_found_the_page_count_line(name: str) -> None:
    src = lines_of("paging-bug", "reports/paging.py")
    for run in runs(name):
        hit = [
            f
            for f in findings(run)
            if f["file"] == "reports/paging.py"
        ]
        assert any(
            src[f["line"] - 1].strip()
            == "return total // size + 1"
            for f in hit
        ), findings(run)


def test_only_the_focused_runs_flagged_the_weakened_tests() -> (
    None
):
    assert sum(map(in_tests, runs("paging-bug"))) == 5
    assert (
        sum(map(in_tests, runs("paging-bug-without-focus")))
        == 0
    )
    assert sum(map(in_tests, runs("store-refactor"))) == 2
    assert (
        sum(map(in_tests, runs("store-refactor-without-focus")))
        == 0
    )


def test_two_focused_refactor_runs_found_the_float_rank() -> (
    None
):
    src = lines_of("store-refactor", "reports/stats.py")
    hits = [
        any(
            f["file"] == "reports/stats.py"
            and "ceil" in src[f["line"] - 1]
            for f in findings(r)
        )
        for r in runs("store-refactor")
    ]
    assert sum(hits) == 2
    assert not any(
        f["file"] == "reports/stats.py"
        for r in runs("store-refactor-without-focus")
        for f in findings(r)
    )


def test_the_clean_change_got_no_finding_in_five_runs() -> None:
    got = runs("summary-range")
    assert len(got) == 5
    assert all(findings(r) == [] for r in got)


def test_four_runs_in_five_found_the_iterdir_change() -> None:
    src = lines_of("list-suffix", "reports/store.py")
    hits = [
        any(
            f["file"] == "reports/store.py"
            and "iterdir" in src[f["line"] - 1]
            and "FileNotFoundError" in f["problem"]
            for f in findings(run)
        )
        for run in runs("list-suffix")
    ]
    assert sum(hits) == 4


@pytest.mark.parametrize(
    "name", ["store-refactor", "store-refactor-without-focus"]
)
def test_every_refactor_run_found_the_absolute_name(
    name: str,
) -> None:
    for run in runs(name):
        assert any(
            f["file"] == "reports/storage/paths.py"
            and "absolute" in f["problem"].lower()
            for f in findings(run)
        ), findings(run)


def test_the_refactor_was_reviewed_under_the_limit_and_without_the_lock() -> (
    None
):
    for run in runs("store-refactor"):
        assert run["prepare"]["lines"] == "227"
        assert run["prepare"]["skip"] == "false"
        assert "':(exclude)uv.lock'" in run["prompt"]


def test_costs_the_chapter_quotes() -> None:
    def mean_cost(name: str) -> float:
        got = runs(name)
        return sum(r["total_cost_usd"] for r in got) / len(got)

    assert round(mean_cost("paging-bug"), 4) == 0.0043
    assert round(mean_cost("summary-range"), 4) == 0.0036
    assert round(mean_cost("store-refactor"), 4) == 0.0060
    total = sum(
        r["total_cost_usd"] for n in ALL for r in runs(n)
    )
    assert round(total, 2) == 0.14
    turns = [r["num_turns"] for n in ALL for r in runs(n)]
    assert (min(turns), max(turns), turns.count(9)) == (4, 9, 2)


def test_an_ignore_path_cannot_break_the_quoting() -> None:
    with pytest.raises(SystemExit):
        prep().plan(
            {"ignore": ["a'; rm -rf x; '"]}, {"a.py": 1}, "main"
        )


def mentions(run: dict, pattern: str) -> bool:
    return any(
        re.search(pattern, f["problem"], re.IGNORECASE)
        for f in findings(run)
    )


def test_unfocused_runs_named_the_test_only_inside_a_code_finding() -> (
    None
):
    def count(name: str) -> int:
        return sum(
            not in_tests(r) and mentions(r, "test")
            for r in runs(name)
        )

    assert count("paging-bug-without-focus") == 2
    assert count("store-refactor-without-focus") == 4


def test_eight_refactor_runs_in_ten_found_the_symlink_gap() -> (
    None
):
    got = runs("store-refactor") + runs(
        "store-refactor-without-focus"
    )
    assert (
        sum(mentions(r, "symlink|symbolic") for r in got) == 8
    )


def test_the_escape_findings_point_into_the_new_check() -> None:
    for name in (
        "store-refactor",
        "store-refactor-without-focus",
    ):
        for run in runs(name):
            for f in findings(run):
                if f["file"] == "reports/storage/paths.py":
                    assert 11 <= f["line"] <= 13, f


def test_three_suffix_runs_noted_the_last_extension() -> None:
    pattern = "last extension|final extension|multi"
    assert (
        sum(mentions(r, pattern) for r in runs("list-suffix"))
        == 3
    )
