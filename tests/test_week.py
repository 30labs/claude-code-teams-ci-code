"""Hold chapter 14's week of pull requests to what the chapter says."""

import importlib.util
import json
import shlex
from pathlib import Path

import pytest
from budget import mode, without_mode
from test_cost import PRICES, parts

LAB = Path(__file__).resolve().parents[1]
SESSIONS = LAB.parent / "sessions/week"
CONFIGS = ["before", "after"]


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


week = load("week", LAB / "runs/week.py")
rs = week.review_step()


def records(config: str) -> list[dict]:
    paths = sorted((SESSIONS / config).glob("*.json"))
    return [json.loads(p.read_text()) for p in paths]


def ran(config: str) -> list[dict]:
    return [r for r in records(config) if r["ran"]]


def total(config: str) -> float:
    return sum(r["total_cost_usd"] for r in ran(config))


def workflow_args() -> list[str]:
    return shlex.split(
        rs.claude_step(rs.WORKFLOW)["claude_args"]
    )


@pytest.mark.parametrize("config", CONFIGS)
def test_each_config_played_the_whole_week(config: str) -> None:
    got = [
        (r["pr"], r["branch"], r["event"], r["draft"])
        for r in records(config)
    ]
    assert got == week.WEEK
    assert {r["claude_code"] for r in records(config)} == {
        "2.1.332"
    }
    for r in ran(config):
        assert r["subtype"] == "success"


def test_after_used_the_committed_workflow() -> None:
    full = workflow_args()
    assert mode(full) == "dontAsk"
    args = without_mode(full)
    assert {tuple(r["args"]) for r in records("after")} == {
        tuple(args)
    }
    assert args[args.index("--model") + 1] == "haiku"
    assert args[args.index("--max-budget-usd") + 1] == "0.05"
    assert week.committed(rs.WORKFLOW) == (
        [
            "opened",
            "synchronize",
            "reopened",
            "ready_for_review",
        ],
        True,
    )


def test_before_took_the_limits_out() -> None:
    args = week.unlimited(without_mode(workflow_args()))
    assert {tuple(r["args"]) for r in records("before")} == {
        tuple(args)
    }
    assert args[:2] == ["--model", "sonnet"]
    assert args.count("--model") == 1
    assert "--max-turns" not in args
    assert "--max-budget-usd" not in args
    for r in ran("before"):
        assert r["prepare"] == {
            "diff": week.PLAIN_DIFF,
            "focus": "",
        }


def test_which_events_ran() -> None:
    before = [(r["pr"], r["event"]) for r in ran("before")]
    assert len(before) == 11
    assert (103, "ready_for_review") not in before
    why = {
        (r["pr"], r["event"], r.get("why"))
        for r in records("after")
    }
    assert {w for w in why if w[2] == "draft"} == {
        (103, "opened", "draft"),
        (103, "synchronize", "draft"),
    }
    skipped = {
        r["branch"]
        for r in records("after")
        if r.get("why") == "prepare skipped it"
    }
    assert skipped == {"docs-guide", "lock-bump"}
    after = [(r["pr"], r["event"]) for r in ran("after")]
    assert after == [
        (101, "opened"),
        (102, "opened"),
        (102, "synchronize"),
        (103, "ready_for_review"),
        (105, "opened"),
        (105, "synchronize"),
    ]


def test_the_skipped_changes_had_nothing_to_review() -> None:
    for r in records("after"):
        if r.get("why") == "prepare skipped it":
            p = r["prepare"]
            assert int(p["lines"]) <= int(p["limit"])
    lock = next(r for r in records("after") if r["pr"] == 106)
    assert lock["prepare"]["lines"] == "0"


def test_the_published_prices_reproduce_every_cost() -> None:
    for config in CONFIGS:
        for r in ran(config):
            cost = 0.0
            for model, usage in r["modelUsage"].items():
                assert model in PRICES
                cost += sum(parts(usage, model))
            assert cost == pytest.approx(
                r["total_cost_usd"], rel=1e-6
            )


def test_every_after_run_stayed_far_inside_its_budget() -> None:
    assert max(r["total_cost_usd"] for r in ran("after")) < 0.05


def test_no_record_names_this_machines_paths() -> None:
    for p in SESSIONS.rglob("*.json"):
        assert "/home/" not in p.read_text()


def by_pr(config: str) -> dict[int, float]:
    out: dict[int, float] = {}
    for r in records(config):
        out.setdefault(r["pr"], 0.0)
        if r["ran"]:
            out[r["pr"]] += r["total_cost_usd"]
    return out


def test_the_chapters_table_matches_the_records() -> None:
    table = {
        101: ("0.0422", "0.0035"),
        102: ("0.1740", "0.0103"),
        103: ("0.1047", "0.0033"),
        104: ("0.0949", "0"),
        105: ("0.0609", "0.0063"),
        106: ("0.0279", "0"),
    }
    before, after = by_pr("before"), by_pr("after")
    for pr, (b, a) in table.items():
        assert f"{before[pr]:.4f}" == b
        assert (f"{after[pr]:.4f}" if after[pr] else "0") == a
    assert f"{total('before'):.4f}" == "0.5047"
    assert f"{total('after'):.4f}" == "0.0235"
    assert 21 < total("before") / total("after") < 22


def test_the_chapters_split_of_the_saving() -> None:
    both = {
        (r["pr"], r["event"])
        for r in ran("before")
        if (r["pr"], r["event"])
        in {(a["pr"], a["event"]) for a in ran("after")}
    }
    assert len(both) == 5

    def cost(config: str, keep) -> float:
        return sum(
            r["total_cost_usd"] for r in ran(config) if keep(r)
        )

    shared = lambda r: (r["pr"], r["event"]) in both  # noqa: E731
    assert f"{cost('before', shared):.4f}" == "0.2772"
    assert f"{cost('after', shared):.4f}" == "0.0201"
    drafts = cost("before", lambda r: r["draft"])
    no_code = cost("before", lambda r: r["pr"] in (104, 106))
    assert f"{drafts:.4f}" == "0.1047"
    assert f"{no_code:.4f}" == "0.1228"
    turns = [r["num_turns"] for r in ran("before")]
    assert (min(turns), max(turns)) == (3, 7)
    turns = [r["num_turns"] for r in ran("after")]
    assert (min(turns), max(turns)) == (5, 6)


def test_both_configs_found_the_same_defects() -> None:
    def files(config: str, pr: int) -> set[str]:
        return {
            f["file"]
            for r in ran(config)
            if r["pr"] == pr
            for f in r["findings"]
        }

    for pr, path in [
        (101, "reports/paging.py"),
        (102, "reports/storage/paths.py"),
        (103, "reports/store.py"),
    ]:
        assert path in files("before", pr)
        assert path in files("after", pr)
    assert "tests/test_reports.py" in files("after", 101)
    assert "tests/test_reports.py" not in files("before", 101)
    assert files("before", 104) == {"README.md"}
    assert files("before", 105) == files("after", 105) == set()


def test_the_budget_is_seven_times_the_dearest_haiku_review() -> (
    None
):
    costs = []
    for p in (LAB.parent / "sessions").rglob("*.json"):
        r = json.loads(p.read_text())
        if not isinstance(r, dict) or "total_cost_usd" not in r:
            continue
        args = r.get("args") or r.get("workflow_args") or []
        if "haiku" in args and r.get("total_cost_usd"):
            costs.append(r["total_cost_usd"])
    assert f"{max(costs):.4f}" == "0.0069"
    assert int(0.05 / max(costs)) == 7


def test_the_prepare_step_still_skips_both_no_code_branches(
    tmp_path: Path,
) -> None:
    # The records keep the line count the step gave when they were
    # made; the step now reports 0 for a change with no code.
    for branch in ("docs-guide", "lock-bump"):
        (tmp_path / branch).mkdir()
        work = rs.practice_repo(
            week.PRACTICE, branch, tmp_path / branch
        )
        out = rs.prepare(work)
        assert (out["skip"], out["lines"]) == ("true", "0")


def test_only_sonnet_reported_the_two_dot_suffix() -> None:
    def suffix(config: str) -> list[bool]:
        return [
            any(
                ".tar.gz" in f["problem"]
                for f in r["findings"]
                if f["file"] == "reports/store.py"
            )
            for r in ran(config)
            if r["pr"] == 103
        ]

    assert suffix("before") == [False, True, True]
    assert suffix("after") == [False]
