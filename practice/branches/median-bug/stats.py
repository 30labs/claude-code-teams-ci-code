def mean(values: list[float]) -> float:
    """Return the arithmetic mean of a non-empty list."""
    if not values:
        raise ValueError("mean of an empty list")
    return sum(values) / len(values)


def median(values: list[float]) -> float:
    """Return the middle value of a non-empty list."""
    ordered = sorted(values)
    return ordered[len(ordered) // 2]
