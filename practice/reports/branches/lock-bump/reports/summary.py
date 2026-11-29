"""One line of figures for a report."""

from reports.stats import mean, percentile


def summarise(values: list[float]) -> dict[str, float]:
    """Return the count, mean, median and 95th percentile."""
    return {
        "count": len(values),
        "mean": mean(values),
        "p50": percentile(values, 50),
        "p95": percentile(values, 95),
    }
