import pytest

from reports.stats import mean, percentile
from reports.summary import summarise


def test_mean() -> None:
    assert mean([1.0, 2.0, 6.0]) == 3.0
    with pytest.raises(ValueError, match="mean"):
        mean([])


def test_percentile() -> None:
    assert percentile([5.0, 1.0, 3.0], 50) == 3.0
    assert percentile([5.0, 1.0, 3.0], 100) == 5.0
    with pytest.raises(ValueError, match="percentile"):
        percentile([], 50)
    with pytest.raises(ValueError):
        percentile([1.0], 101)


def test_summary() -> None:
    assert summarise([1.0, 2.0, 3.0]) == {
        "count": 3,
        "mean": 2.0,
        "p50": 2.0,
        "p95": 3.0,
    }
