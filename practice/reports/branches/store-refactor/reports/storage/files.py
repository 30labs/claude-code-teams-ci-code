"""Reading saved reports."""

from pathlib import Path

from reports.storage.paths import REPORTS, resolve_report
from reports.types import Samples


def read_report(name: str, root: Path = REPORTS) -> Samples:
    """Return the samples of a saved report, one per line."""
    text = resolve_report(name, root).read_text()
    return [float(line) for line in text.split() if line]


def list_reports(root: Path = REPORTS) -> list[str]:
    """Return the names of the saved reports, sorted."""
    return sorted(p.name for p in root.glob("*.txt"))
