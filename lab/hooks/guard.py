#!/usr/bin/env python3
"""A PreToolUse hook: refuse the three things the team never wants.

Claude Code runs it before every Bash, Write and Edit call and passes
the call as JSON on stdin. Exit 2 refuses the call, and what is
printed on stderr is the reason Claude reads. Exit 0 lets the call
go on to the usual permission checks.
"""

import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

PROTECTED = {"main", "master"}
SECRETS = [
    re.compile(r"\bghp_[A-Za-z0-9]{36}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
]
SEPARATORS = {";", "&&", "||", "|", "&", "(", ")"}
ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
WRAPPERS = {"env", "command", "exec", "time", "nohup", "sudo"}
LOG = Path(os.environ.get("GUARD_LOG", "/tmp/guard.log"))


def branch(cwd: str) -> str:
    out = subprocess.run(
        ["git", "symbolic-ref", "--short", "HEAD"],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    return out.stdout.strip()


def segments(command: str) -> list[list[str]]:
    """Split a shell command into its simple commands."""
    # A newline ends a command too; shlex would read it as a space.
    lexer = shlex.shlex(
        command.replace("\n", " ; "),
        posix=True,
        punctuation_chars=True,
    )
    lexer.whitespace_split = True
    found: list[list[str]] = [[]]
    for word in lexer:
        if word in SEPARATORS:
            found.append([])
        else:
            found[-1].append(word)
    return [s for s in found if s]


def push_args(
    words: list[str], cwd: str
) -> tuple[list, str] | None:
    """The arguments of a `git push` and the directory it runs in."""
    while words and (
        ASSIGNMENT.match(words[0]) or words[0] in WRAPPERS
    ):
        words = words[1:]
    if not words or words[0] != "git":
        return None
    i = 1
    while i < len(words) and words[i].startswith("-"):
        if words[i] == "-C" and i + 1 < len(words):
            cwd = str(Path(cwd) / words[i + 1])
            i += 1
        elif words[i] == "-c":
            i += 1
        i += 1
    if i >= len(words) or words[i] != "push":
        return None
    return words[i + 1 :], cwd


def pushes_protected(command: str, cwd: str) -> bool:
    try:
        parts = segments(command)
    except ValueError:
        # A command the shell parser cannot read is refused when it
        # mentions a push at all: a wrong refusal costs one retry,
        # a wrong pass costs a push to main.
        return "git push" in command
    for words in parts:
        found = push_args(words, cwd)
        if found and targets_protected(*found):
            return True
    return False


def targets_protected(args: list[str], cwd: str) -> bool:
    if "--all" in args or "--mirror" in args:
        return True
    positional = [a for a in args if not a.startswith("-")]
    named_remote = any(a.startswith("--repo=") for a in args)
    refspecs = positional if named_remote else positional[1:]
    if not refspecs:
        return branch(cwd) in PROTECTED
    targets = set()
    for spec in refspecs:
        target = spec.split(":")[-1].lstrip("+")
        target = target.removeprefix("refs/heads/")
        targets.add(branch(cwd) if target == "HEAD" else target)
    return bool(PROTECTED & targets)


def reason(call: dict) -> str | None:
    tool = call.get("tool_name")
    args = call.get("tool_input", {})
    cwd = call.get("cwd", ".")
    text = " ".join(
        str(args.get(k, ""))
        for k in ("command", "content", "new_string")
    )
    if any(p.search(text) for p in SECRETS):
        return "the call contains what looks like a secret"
    if tool == "Bash":
        if pushes_protected(args.get("command", ""), cwd):
            return "pushing to main is for people, after review"
    if tool in ("Write", "Edit"):
        root = Path(os.environ.get("CLAUDE_PROJECT_DIR", cwd))
        path = (Path(cwd) / args.get("file_path", "")).resolve()
        if not path.is_relative_to(root.resolve()):
            return f"{path} is outside the repository"
    return None


def main() -> None:
    try:
        call = json.load(sys.stdin)
        why = reason(call)
    except (ValueError, AttributeError):
        call, why = {}, "the hook could not read the tool call"
    try:
        with LOG.open("a") as log:
            entry = {
                "tool": call.get("tool_name"),
                "blocked": why,
            }
            log.write(json.dumps(entry) + "\n")
    except OSError:
        pass  # The log is for people; the decision does not wait on it.
    if why:
        print(
            f"Blocked by the team guard: {why}.",
            file=sys.stderr,
        )
        sys.exit(2)


if __name__ == "__main__":
    main()
