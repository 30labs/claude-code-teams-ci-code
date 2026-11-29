"""Post the review step's findings as one pull request comment.

Reads FINDINGS (the action's structured_output) and PR from the
environment, and SKIP, LINES and LIMIT from the prepare step. A
skip within the limit means nothing reviewable changed: it edits
an earlier comment, if there is one, and posts nothing new. A
finding whose file is not in the checkout, or whose line is past
the file's end, is listed apart: the model can count lines of
the diff instead of the file. The comment carries a marker, so a
later push edits the workflow bot's own comment instead of
adding another. A clean review with no comment to edit posts
nothing. With --dry-run it prints the comment instead of
posting it.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

MARKER = "<!-- claude-review -->"
BOT = "github-actions[bot]"


def placed(finding: dict[str, object], root: Path) -> bool:
    line = finding.get("line")
    # bool is a subclass of int; true is not line 1.
    if type(line) is not int:
        return False
    try:
        path = (root / str(finding.get("file", ""))).resolve()
        if not path.is_relative_to(root.resolve()):
            return False
        if not path.is_file():
            return False
        text = path.read_text(errors="replace")
    except (OSError, ValueError):
        return False
    # Count newlines as an editor does; splitlines() also splits
    # on form feeds and other separators.
    count = text.count("\n")
    if text and not text.endswith("\n"):
        count += 1
    return 1 <= line <= count


def body(
    findings: list[dict[str, object]], root: Path = Path(".")
) -> str:
    if not findings:
        return (
            f"{MARKER}\nClaude review: no defects found"
            " in the latest push."
        )
    at = [f for f in findings if placed(f, root)]
    loose = [f for f in findings if f not in at]
    lines = [MARKER]
    if at:
        lines += ["Claude review found:", ""]
        for f in at:
            lines.append(
                f"- `{f['file']}:{f['line']}` {f['problem']}"
            )
    if loose:
        if at:
            lines.append("")
        lines += ["Found, but not at a line of the file:", ""]
        for f in loose:
            lines.append(
                f"- `{f.get('file')}` (line {f.get('line')})"
                f" {f['problem']}"
            )
    return "\n".join(lines)


def too_large(lines: str, limit: str) -> str:
    return (
        f"{MARKER}\nClaude review skipped: this change has"
        f" {lines} changed lines, past the limit of {limit}."
        " Review it by hand, or split it."
    )


def nothing_to_review() -> str:
    return (
        f"{MARKER}\nClaude review skipped: this change touches"
        " no file the review reads."
    )


def gh(*args: str) -> str:
    return subprocess.run(
        ["gh", *args],
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def post(pr: str, text: str, create: bool = True) -> None:
    repo = os.environ["GITHUB_REPOSITORY"]
    ids = gh(
        "api",
        f"repos/{repo}/issues/{pr}/comments",
        "--paginate",
        "--jq",
        f'.[] | select(.user.login == "{BOT}"'
        f' and (.body | startswith("{MARKER}"))) | .id',
    ).split()
    if ids:
        gh(
            "api",
            "-X",
            "PATCH",
            f"repos/{repo}/issues/comments/{ids[0]}",
            "-f",
            f"body={text}",
        )
    elif create:
        gh(
            "api",
            f"repos/{repo}/issues/{pr}/comments",
            "-f",
            f"body={text}",
        )


def main() -> None:
    dry = "--dry-run" in sys.argv
    if os.environ.get("SKIP") == "true":
        lines, limit = os.environ["LINES"], os.environ["LIMIT"]
        large = int(lines) > int(limit)
        if large:
            text = too_large(lines, limit)
        else:
            text = nothing_to_review()
        if dry:
            print(text)
        else:
            post(os.environ["PR"], text, create=large)
        return
    raw = os.environ.get("FINDINGS", "")
    if not raw:
        sys.exit(
            "The review step returned no structured output."
        )
    payload = json.loads(raw)
    if (
        not isinstance(payload, dict)
        or "findings" not in payload
    ):
        sys.exit(
            "The review step's output has no findings list."
        )
    findings = payload["findings"]
    text = body(findings)
    if dry:
        print(text)
    else:
        # Clean, with no earlier comment: nothing to say.
        post(os.environ["PR"], text, create=bool(findings))


if __name__ == "__main__":
    main()
