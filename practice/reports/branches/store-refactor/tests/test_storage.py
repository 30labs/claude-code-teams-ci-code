from pathlib import Path

import pytest

from reports.storage import list_reports, read_report


def test_read_and_list(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("1\n2\n")
    assert read_report("a.txt", tmp_path) == [1.0, 2.0]
    assert list_reports(tmp_path) == ["a.txt"]


def test_storage_refuses_a_name_outside_it(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        read_report("../a.txt", tmp_path)
