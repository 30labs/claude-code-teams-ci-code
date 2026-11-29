import pytest

from reports.paging import page, page_count


def test_page_count() -> None:
    assert page_count(10, 5) == 2
    assert page_count(0, 5) == 1
    with pytest.raises(ValueError):
        page_count(3, 0)


def test_page() -> None:
    assert page(list(range(7)), 2, 5) == [5, 6]
    with pytest.raises(ValueError):
        page(list(range(7)), 3, 5)
