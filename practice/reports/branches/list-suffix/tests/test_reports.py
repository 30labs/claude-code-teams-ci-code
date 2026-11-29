from pathlib import Path

import pytest

from reports.paging import page, page_count
from reports.stats import mean, percentile
from reports.store import list_reports, read_report


def test_mean_and_percentile() -> None:
    assert mean([1.0, 2.0, 6.0]) == 3.0
    assert percentile([5.0, 1.0, 3.0], 50) == 3.0
    assert percentile([5.0, 1.0, 3.0], 100) == 5.0
    with pytest.raises(ValueError):
        percentile([], 50)


def test_pages() -> None:
    assert page_count(10, 5) == 2
    assert page_count(0, 5) == 1
    assert page(list(range(7)), 2, 5) == [5, 6]
    with pytest.raises(ValueError):
        page(list(range(7)), 3, 5)


def test_store_refuses_a_name_outside_it(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("1\n2\n")
    assert read_report("a.txt", tmp_path) == [1.0, 2.0]
    assert list_reports(tmp_path) == ["a.txt"]
    for name in ("../a.txt", "/etc/hostname"):
        with pytest.raises(ValueError):
            read_report(name, tmp_path)


def test_list_reports_by_suffix(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("1\n")
    (tmp_path / "b.csv").write_text("2\n")
    (tmp_path / "c.txt").mkdir()
    assert list_reports(tmp_path) == ["a.txt"]
    assert list_reports(tmp_path, ".csv") == ["b.csv"]
    assert list_reports(tmp_path, ".json") == []
