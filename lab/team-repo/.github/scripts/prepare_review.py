"""Size the change and choose the focus before Claude runs.

Reads .github/review-focus.toml from the checkout, if there is
one, and the change as `git diff origin/$BASE...HEAD` shows it.
Writes five step outputs: `diff`, the command the prompt gives
Claude, without the ignored paths; `focus`, the focus texts
whose paths match a changed file; `lines`, the changed lines
outside the ignored paths, or 0 when every changed path is
ignored or listed in skip_if_only; `limit`, max_lines; and
`skip`, "true" when lines pass the limit or are 0.
"""

import fnmatch
import os
import secrets
import subprocess
import sys
import tomllib
from pathlib import Path

CONFIG = Path(".github/review-focus.toml")
MAX_LINES = 400


def load(path: Path) -> dict:
    if not path.is_file():
        return {}
    return tomllib.loads(path.read_text())


def changes(base: str) -> dict[str, int]:
    """Map each changed path to its added plus removed lines."""
    out = subprocess.run(
        [
            "git",
            "diff",
            "--numstat",
            "-z",
            f"origin/{base}...HEAD",
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    fields = out.split("\0")
    sizes: dict[str, int] = {}
    i = 0
    while i < len(fields) and fields[i]:
        added, removed, path = fields[i].split("\t", 2)
        i += 1
        if not path:
            # A rename: the old path, then the new one.
            path = fields[i + 1]
            i += 2
        # A binary file shows "-" for both counts.
        count = sum(
            int(n) for n in (added, removed) if n != "-"
        )
        sizes[path] = count
    return sizes


def matches(path: str, patterns: list[str]) -> bool:
    """Match as git's plain pathspec does: * and ? cross /,
    and a pattern covers everything under a directory it names.
    """
    return any(
        fnmatch.fnmatchcase(path, p)
        or path.startswith(p.rstrip("/") + "/")
        for p in patterns
    )


def plan(
    config: dict, sizes: dict[str, int], base: str
) -> dict:
    ignore = config.get("ignore", [])
    if any("'" in p for p in ignore):
        # Each pattern goes inside single quotes in `diff`.
        sys.exit("review-focus.toml: no ' in an ignore path")
    kept = {
        p: n for p, n in sizes.items() if not matches(p, ignore)
    }
    alone = config.get("skip_if_only", [])
    # Nothing left for the review to read: no code changed.
    empty = all(matches(p, alone) for p in kept)
    lines = 0 if empty else sum(kept.values())
    limit = config.get("max_lines", MAX_LINES)
    diff = f"git diff origin/{base}...HEAD"
    if ignore:
        diff += " -- ." + "".join(
            f" ':(exclude){p}'" for p in ignore
        )
    focus = [
        f["text"].strip()
        for f in config.get("focus", [])
        if any(matches(p, f["paths"]) for p in kept)
    ]
    return {
        "diff": diff,
        "focus": "\n\n".join(focus),
        "lines": str(lines),
        "skip": "true" if lines > limit or empty else "false",
        "limit": str(limit),
    }


def write(outputs: dict[str, str]) -> None:
    target = os.environ.get("GITHUB_OUTPUT")
    lines = []
    for key, value in outputs.items():
        # A delimiter no line of the value can equal.
        end = f"EOF_{secrets.token_hex(8)}"
        lines += [f"{key}<<{end}", value, end]
    text = "\n".join(lines) + "\n"
    if target:
        with open(target, "a") as f:
            f.write(text)
    else:
        sys.stdout.write(text)


def main() -> None:
    base = os.environ["BASE"]
    write(plan(load(CONFIG), changes(base), base))


if __name__ == "__main__":
    main()
