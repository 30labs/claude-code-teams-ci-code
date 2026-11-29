"""Saved reports on disk, read by name."""

from pathlib import Path

REPORTS = Path("saved")


def report_path(name: str, root: Path = REPORTS) -> Path:
    """Return the file of report `name`, which must be in root."""
    path = (root / name).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError(f"not a saved report: {name}")
    return path


def read_report(name: str, root: Path = REPORTS) -> list[float]:
    """Return the values of a saved report, one per line."""
    text = report_path(name, root).read_text()
    return [float(line) for line in text.split() if line]


def list_reports(
    root: Path = REPORTS, suffix: str = ".txt"
) -> list[str]:
    """Return the sorted names of the reports with `suffix`."""
    return sorted(
        p.name
        for p in root.iterdir()
        if p.is_file() and p.suffix == suffix
    )
