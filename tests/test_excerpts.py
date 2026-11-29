"""Hold every chapter excerpt to the lab file it names.

A chapter prints lab code in a fence whose info string reads
``no-run reason="from lab/<path>..."``. The fence body must be a
run of consecutive whole lines of that file, so the printed code
is exactly the code this suite tests.
"""

import re
from pathlib import Path

import pytest

LAB = Path(__file__).resolve().parents[1]
BOOK = LAB.parent
FENCE = re.compile(r"^(`{3,})(\S*)(.*)$")
SOURCE = re.compile(r'reason="from lab/([^\s",;]+)')


def excerpts(text: str) -> list[tuple[int, str, list[str]]]:
    """Return (line, lab path, body lines) per lab excerpt."""
    found: list[tuple[int, str, list[str]]] = []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        m = FENCE.match(lines[i])
        if not m:
            i += 1
            continue
        ticks, start = m.group(1), i
        body: list[str] = []
        i += 1
        while i < len(lines) and lines[i].rstrip() != ticks:
            body.append(lines[i])
            i += 1
        i += 1
        src = SOURCE.search(m.group(3))
        if src:
            found.append((start + 1, src.group(1), body))
    return found


def mismatch(
    lab: Path, rel: str, body: list[str]
) -> str | None:
    """Explain why body is not a slice of lab/rel, or None."""
    path = lab / rel
    if not path.is_file():
        return f"lab/{rel} does not exist"
    if not body:
        return "the excerpt is empty"
    source = path.read_text().splitlines()
    n = len(body)
    for k in range(len(source) - n + 1):
        if source[k : k + n] == body:
            return None
    return f"not a run of consecutive lines of lab/{rel}"


def chapters() -> list[Path]:
    return sorted(BOOK.glob("[0-9][0-9]-*.md"))


@pytest.mark.parametrize(
    "chapter", chapters(), ids=lambda p: p.name
)
def test_chapter_excerpts_match_lab(chapter: Path) -> None:
    errors = [
        f"{chapter.name}:{line}: {why}"
        for line, rel, body in excerpts(chapter.read_text())
        if (why := mismatch(LAB, rel, body))
    ]
    assert not errors, "\n".join(errors)


def test_checker_accepts_slice_and_rejects_drift(
    tmp_path: Path,
) -> None:
    (tmp_path / "m.py").write_text("a = 1\nb = 2\nc = 3\n")
    md = (
        '```python no-run reason="from lab/m.py, tested"\n'
        "b = 2\nc = 3\n```\n"
        '```python no-run reason="from lab/m.py"\n'
        "b = 3\n```\n"
        '```python no-run reason="from lab/gone.py"\n'
        "a = 1\n```\n"
        "```python run=x\nprint(1)\n```\n"
    )
    found = excerpts(md)
    assert [rel for _, rel, _ in found] == [
        "m.py",
        "m.py",
        "gone.py",
    ]
    results = [mismatch(tmp_path, r, b) for _, r, b in found]
    assert results[0] is None
    assert results[1] is not None
    assert results[2] is not None
