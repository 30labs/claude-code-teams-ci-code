"""One line of figures for a report."""

from reports.stats import mean, percentile
from reports.types import Samples, Summary

PERCENTILES = {"p50": 50, "p95": 95}
"""The percentiles every summary carries, by key."""


def summarise(samples: Samples) -> Summary:
    """Return the count, mean, median and 95th percentile."""
    figures: Summary = {
        "count": len(samples),
        "mean": mean(samples),
    }
    for key, p in PERCENTILES.items():
        figures[key] = percentile(samples, p)
    return figures
