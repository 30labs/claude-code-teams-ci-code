"""One line of figures for a report."""

from reports.stats import mean, percentile


def summarise(values: list[float]) -> dict[str, float]:
    """Return the count, mean, range, p50 and p95."""
    return {
        "count": len(values),
        "mean": mean(values),
        "min": min(values),
        "max": max(values),
        "p50": percentile(values, 50),
        "p95": percentile(values, 95),
    }
