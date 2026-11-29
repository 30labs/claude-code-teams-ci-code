"""Pages of a list, for the report index."""

from typing import TypeVar

T = TypeVar("T")


def page_count(total: int, size: int) -> int:
    """Return how many pages of `size` hold `total` rows."""
    if size < 1:
        raise ValueError(f"page size must be positive: {size}")
    return max(1, -(-total // size))


def page(rows: list[T], number: int, size: int) -> list[T]:
    """Return page `number` (from 1) of `rows`."""
    if not 1 <= number <= page_count(len(rows), size):
        raise ValueError(f"no page {number}")
    start = (number - 1) * size
    return rows[start : start + size]
