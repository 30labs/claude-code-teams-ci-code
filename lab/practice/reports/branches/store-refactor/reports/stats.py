"""Summary statistics for a report's samples."""

import math

from reports.types import Samples


def _require(samples: Samples, name: str) -> None:
    """Raise ValueError naming `name` when samples is empty."""
    if not samples:
        raise ValueError(f"{name} of an empty list")


def mean(samples: Samples) -> float:
    """Return the arithmetic mean of a non-empty list."""
    _require(samples, "mean")
    return sum(samples) / len(samples)


def percentile(samples: Samples, p: float) -> float:
    """Return the nearest-rank p-th percentile, p in [0, 100]."""
    _require(samples, "percentile")
    if not 0 <= p <= 100:
        raise ValueError(f"percentile out of range: {p}")
    ordered = sorted(samples)
    rank = max(1, math.ceil(p / 100 * len(ordered)))
    return ordered[rank - 1]
