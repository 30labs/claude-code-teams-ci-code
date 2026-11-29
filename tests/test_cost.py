"""Hold chapter 13's cost records to what the chapter says of them."""

import importlib.util
import json
import shlex
from pathlib import Path

import pytest
from budget import mode, without_budget, without_mode

LAB = Path(__file__).resolve().parents[1]
SESSIONS = LAB.parent / "sessions/cost"
VARIANTS = ["haiku", "sonnet", "large", "floor"]
# US$ per million tokens: input, 1-hour cache write, cache read,
# output (platform.claude.com pricing, read 2026-11-29).
PRICES = {
    "claude-haiku-5-5": (0.10, 0.20, 0.01, 0.50),
    "claude-sonnet-5-5": (2.00, 4.00, 0.10, 10.00),
}


def runs(variant: str) -> list[dict]:
    paths = sorted((SESSIONS / variant).glob("*.json"))
    return [json.loads(p.read_text()) for p in paths]


def every_run() -> list[dict]:
    return [r for v in VARIANTS for r in runs(v)]


def parts(usage: dict, model: str) -> list[float]:
    tokens = (
        usage["inputTokens"],
        usage["cacheCreationInputTokens"],
        usage["cacheReadInputTokens"],
        usage["outputTokens"],
    )
    return [t * p / 1e6 for t, p in zip(tokens, PRICES[model])]


def workflow_args() -> list[str]:
    path = LAB / "runs/review_step.py"
    spec = importlib.util.spec_from_file_location("rs", path)
    assert spec and spec.loader
    rs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rs)
    args = shlex.split(rs.claude_step(rs.WORKFLOW)["claude_args"])
    assert mode(args) == "dontAsk"
    return without_mode(without_budget(args))


@pytest.mark.parametrize("variant", VARIANTS)
def test_each_variant_ran_three_times(variant: str) -> None:
    records = runs(variant)
    assert len(records) == 3
    assert {r["claude_code"] for r in records} == {"2.1.332"}


def test_the_runs_used_the_workflows_arguments() -> None:
    args = workflow_args()
    for variant in ("haiku", "large", "floor"):
        assert {tuple(r["args"]) for r in runs(variant)} == {
            tuple(args)
        }
    assert args.count("--model") == 1
    assert args[args.index("--model") + 1] == "haiku"
    sonnet = [a for a in args if a != "haiku"]
    sonnet.remove("--model")
    assert {tuple(r["args"]) for r in runs("sonnet")} == {
        (*sonnet, "--model", "sonnet")
    }


def test_the_published_prices_reproduce_every_cost() -> None:
    for record in every_run():
        total = 0.0
        for model, usage in record["modelUsage"].items():
            total += sum(parts(usage, model))
            assert sum(parts(usage, model)) == pytest.approx(
                usage["costUSD"], rel=1e-6
            )
        assert total == pytest.approx(
            record["total_cost_usd"], rel=1e-6
        )


def test_every_cache_write_was_a_one_hour_write() -> None:
    for record in every_run():
        split = record["usage"]["cache_creation"]
        assert split["ephemeral_5m_input_tokens"] == 0
        assert split["ephemeral_1h_input_tokens"] > 0


def test_cache_writes_are_the_largest_share_of_every_run() -> None:
    for record in every_run():
        for model, usage in record["modelUsage"].items():
            cost = parts(usage, model)
            assert max(cost) == cost[1]


def test_the_first_sonnet_run_paid_for_the_cache() -> None:
    first, *later = runs("sonnet")
    cost = [r["total_cost_usd"] for r in later]
    assert first["total_cost_usd"] > 2 * max(cost)
    write = "cache_creation_input_tokens"
    assert first["usage"][write] > 4 * max(
        r["usage"][write] for r in later
    )


def test_sonnet_costs_ten_times_haiku_for_the_same_findings() -> None:
    haiku, sonnet = runs("haiku"), runs("sonnet")
    ratios = [
        s["total_cost_usd"] / h["total_cost_usd"]
        for s in sonnet
        for h in haiku
    ]
    assert round(min(ratios)) == 9 and round(max(ratios)) == 35
    assert sorted(r["findings"] for r in haiku) == sorted(
        r["findings"] for r in sonnet
    )


def test_the_floor_is_two_fifths_of_a_review() -> None:
    floor = [r["total_cost_usd"] for r in runs("floor")]
    review = [r["total_cost_usd"] for r in runs("haiku")]
    assert max(floor) < min(review) / 1.9
    assert {r["findings"] for r in runs("floor")} == {0}
    assert {r["prompt_chars"] for r in runs("floor")} == {52}


def test_a_diff_twenty_times_larger_cost_under_twice_as_much() -> None:
    large = [r["total_cost_usd"] for r in runs("large")]
    haiku = [r["total_cost_usd"] for r in runs("haiku")]
    assert {r["diff_lines"] for r in runs("large")} == {"227"}
    assert {r["diff_lines"] for r in runs("haiku")} == {"12"}
    ratio = (sum(large) / 3) / (sum(haiku) / 3)
    assert 1.2 < ratio < 2


def average(variant: str) -> float:
    return sum(r["total_cost_usd"] for r in runs(variant)) / 3


@pytest.mark.parametrize(
    ("variant", "costs", "mean", "turns"),
    [
        ("haiku", [0.0035, 0.0038, 0.0039], 0.0037, [5, 5, 5]),
        ("sonnet", [0.1204, 0.0469, 0.0336], 0.0670, [6, 6, 4]),
        ("large", [0.0068, 0.0063, 0.0042], 0.0058, [8, 7, 4]),
        ("floor", [0.0018, 0.0013, 0.0013], 0.0015, [4, 2, 2]),
    ],
)
def test_the_table_matches_the_records(
    variant: str, costs: list[float], mean: float, turns: list[int]
) -> None:
    records = runs(variant)
    assert [round(r["total_cost_usd"], 4) for r in records] == costs
    assert round(average(variant), 4) == mean
    assert [r["num_turns"] for r in records] == turns


def shares(record: dict) -> list[float]:
    ((model, usage),) = record["modelUsage"].items()
    cost = parts(usage, model)
    return [100 * c / sum(cost) for c in cost]


def test_the_shares_the_chapter_gives() -> None:
    reviews = runs("haiku") + runs("large")
    writes = [round(shares(r)[1]) for r in reviews]
    assert min(writes) == 44 and max(writes) == 58
    assert max(round(shares(r)[1]) for r in runs("sonnet")) == 84
    reads = [round(shares(r)[2]) for r in every_run()]
    assert min(reads) == 8 and max(reads) == 37
    out = [round(shares(r)[3]) for r in runs("sonnet")]
    assert min(out) == 8 and max(out) == 22
    out = [round(shares(r)[3]) for r in reviews]
    assert min(out) == 24 and max(out) == 34


def test_the_ratios_the_chapter_gives() -> None:
    assert round(average("sonnet") / average("haiku")) == 18
    assert 0.35 < average("floor") / average("haiku") < 0.45
    assert round(average("large") / average("haiku"), 1) == 1.6
    first = runs("sonnet")[0]["usage"]["cache_creation_input_tokens"]
    assert first == 25153
