"""Hold chapter 8's recorded headless runs to its claims."""

import json
import sys
from pathlib import Path

import pytest
from budget import without_mode

LAB = Path(__file__).resolve().parents[1]
RUNS = LAB.parent / "sessions/headless"
CHAPTER = LAB.parent / "08-headless-mode-for-a-pipeline.md"
BRANCH = LAB / "practice/branches/median-bug/stats.py"

sys.path.insert(0, str(LAB / "runs"))
import headless  # noqa: E402


def rec(name: str) -> dict:
    return json.loads((RUNS / f"{name}.json").read_text())


def repeats(name: str) -> list[dict]:
    found = sorted((RUNS / name).glob("*.json"))
    assert len(found) == 5, found
    return [json.loads(p.read_text()) for p in found]


def every_record() -> list[dict]:
    return [
        json.loads(p.read_text())
        for p in sorted(RUNS.rglob("*.json"))
    ]


def test_each_record_ran_its_scenarios_arguments() -> None:
    table = headless.scenarios()
    for r in every_record():
        prompt, args = table[r["scenario"]]
        # Chapter 8's runs passed no mode: Claude Code's default.
        assert "--permission-mode" not in r["args"]
        assert r["args"] == without_mode(args)
        assert r["prompt"] == prompt
        assert r["claude_code"] == "2.1.332"
        assert "--setting-sources" in r["args"]


def test_no_record_names_this_machines_paths() -> None:
    for p in RUNS.rglob("*.json"):
        text = p.read_text()
        assert "/tmp" not in text and "/home" not in text, p


def test_a_clean_review_exits_zero_with_findings() -> None:
    for r in repeats("file-lines"):
        assert r["exit_status"] == 0
        assert r["subtype"] == "success"
        assert r["is_error"] is False
        assert r["structured_output"]["findings"]


def test_without_a_schema_there_is_only_prose() -> None:
    r = rec("no-schema")
    assert r["exit_status"] == 0
    assert "structured_output" not in r["result_keys"]
    assert "`stats.py:11`" in r["result"]


def test_the_turn_limit_ends_the_run_as_an_error() -> None:
    r = rec("max-turns")
    assert r["exit_status"] == 1
    assert r["subtype"] == "error_max_turns"
    assert r["is_error"] is True
    assert "structured_output" not in r
    assert r["errors"] == [
        "Reached maximum number of turns (1)"
    ]


def test_the_budget_is_checked_after_the_call_that_passes_it() -> (
    None
):
    r = rec("budget")
    assert r["exit_status"] == 1
    assert r["subtype"] == "error_max_budget_usd"
    assert r["errors"] == ["Reached maximum budget ($0.001)"]
    assert r["total_cost_usd"] > 0.001
    assert "structured_output" not in r


def test_bare_ignores_the_login_and_fails_with_success() -> (
    None
):
    r = rec("bare")
    assert r["exit_status"] == 1
    assert r["is_error"] is True
    assert r["subtype"] == "success"
    assert r["result"] == "Not logged in · Please run /login"
    assert r["total_cost_usd"] == 0
    assert r["duration_ms"] == 53


def test_an_unallowed_command_is_refused_not_asked() -> None:
    r = rec("denied")
    assert r["exit_status"] == 0
    assert r["subtype"] == "success"
    assert r["is_error"] is False
    assert len(r["permission_denials"]) == 2
    for d in r["permission_denials"]:
        assert d["tool_name"] == "Bash"
        assert (
            "from stats import median"
            in d["tool_input"]["command"]
        )
    assert "requires approval" in r["result"]


def branch_line(n: int) -> str:
    return BRANCH.read_text().splitlines()[n - 1].strip()


@pytest.mark.parametrize("name", ["file-lines", "diff-lines"])
def test_every_line_was_a_line_of_the_file(name: str) -> None:
    for r in repeats(name):
        assert r["subtype"] == "success"
        findings = r["structured_output"]["findings"]
        assert {f["file"] for f in findings} == {"stats.py"}
        assert any(
            branch_line(f["line"])
            == "return ordered[len(ordered) // 2]"
            for f in findings
        )
        for f in findings:
            assert f["line"] in (10, 11)


def test_diff_lines_prompt_drops_only_the_file_line_sentence() -> (
    None
):
    table = headless.scenarios()
    file_prompt, file_args = table["file-lines"]
    diff_prompt, diff_args = table["diff-lines"]
    assert diff_args == file_args
    assert headless.FILE_LINE in file_prompt
    assert diff_prompt == file_prompt.replace(
        headless.FILE_LINE, "the line,"
    )


def test_chapter_prints_the_recorded_numbers() -> None:
    text = CHAPTER.read_text()
    budget = rec("budget")["total_cost_usd"]
    assert f"US${budget:.4f}" in text
    assert "error_max_turns" in text
    assert "error_max_budget_usd" in text
    assert "Not logged in · Please run /login" in text
    costs = [
        r["total_cost_usd"]
        for r in repeats("file-lines") + repeats("diff-lines")
    ]
    assert f"US${min(costs):.4f}" in text
    assert f"US${max(costs):.4f}" in text


def is_empty_finding(f: dict) -> bool:
    return "IndexError" in f["problem"] or "empty" in f[
        "problem"
    ].lower()


def test_the_second_defect_came_and_went() -> None:
    counts = {}
    lines = []
    for name in ("file-lines", "diff-lines"):
        empty = [
            [f for f in r["structured_output"]["findings"]
             if is_empty_finding(f)]
            for r in repeats(name)
        ]
        counts[name] = sum(1 for e in empty if e)
        lines += [f["line"] for e in empty for f in e]
        for r in repeats(name):
            even = [
                f for f in r["structured_output"]["findings"]
                if not is_empty_finding(f)
            ]
            assert [f["line"] for f in even] == [11]
    assert counts == {"file-lines": 1, "diff-lines": 4}
    assert sorted(lines) == [10, 10, 11, 11, 11]


def test_complete_reviews_fit_well_inside_the_limits() -> None:
    runs = repeats("file-lines") + repeats("diff-lines")
    turns = [r["num_turns"] for r in runs]
    secs = [r["duration_ms"] / 1000 for r in runs]
    assert (min(turns), max(turns)) == (3, 7)
    assert max(turns) < 8
    assert (round(min(secs), 1), round(max(secs), 1)) == (
        7.2,
        13.0,
    )


def test_a_turn_limit_is_not_a_cost_limit() -> None:
    complete = [
        r["total_cost_usd"]
        for r in repeats("file-lines") + repeats("diff-lines")
    ]
    stopped = rec("max-turns")["total_cost_usd"]
    assert stopped > max(complete)
    assert f"US${stopped:.4f}" in CHAPTER.read_text()
