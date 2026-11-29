"""Where saved reports live, and the path of one by name."""

from pathlib import Path

REPORTS = Path("saved")
"""The directory the service saves reports in."""


def resolve_report(name: str, root: Path = REPORTS) -> Path:
    """Return the file of report `name`, which must be in root."""
    if ".." in Path(name).parts:
        raise ValueError(f"not a saved report: {name}")
    return root / name
