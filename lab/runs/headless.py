"""Run the headless scenarios chapter 8 prints.

Usage: uv run python runs/headless.py [scenario ...] [--repeat N]

Each scenario runs claude -p on the median-bug practice branch,
built by review_step.practice_repo, with the review workflow's
prompt and claude_args changed as the scenario says. The
command's exit status, its JSON result (or its raw output when
there is none) and stderr are written to
sessions/headless/<scenario>.json, or with --repeat N to
sessions/headless/<scenario>/<i>.json.
"""

import argparse
import datetime
import json
import os
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

from review_step import (
    LOCAL_ONLY,
    WORKFLOW,
    claude_step,
    expand,
    practice_repo,
    without_guard,
)

LAB = Path(__file__).resolve().parents[1]
SESSIONS = LAB.parent / "sessions" / "headless"
FILE_LINE = (
    "the line in the file as it is on\n"
    "this branch (not a line of the diff),"
)
RUN_IT = (
    "Run `python3 -c 'from stats import median; "
    "print(median([1.0, 2.0, 3.0, 4.0]))'` and report "
    "exactly what it printed."
)


def drop(args: list[str], flag: str) -> list[str]:
    i = args.index(flag)
    return args[:i] + args[i + 2 :]


def replace(
    args: list[str], flag: str, value: str
) -> list[str]:
    i = args.index(flag)
    return args[: i + 1] + [value] + args[i + 2 :]


def scenarios() -> dict[str, tuple[str, list[str]]]:
    step = claude_step(WORKFLOW)
    # Chapter 8's prompt: the workflow's before chapter 12 added
    # its paragraph, on a repository with no focus file, as the
    # prepare step fills it in.
    prompt = (
        expand(
            without_guard(step["prompt"]),
            {
                "github.base_ref": "main",
                "steps.prepare.outputs.diff": (
                    "git diff origin/main...HEAD"
                ),
                "steps.prepare.outputs.focus": "",
            },
        ).rstrip("\n")
        + "\n"
    )
    args = shlex.split(step["claude_args"])
    if "--max-budget-usd" in args:
        # Chapter 8 ran before the workflow had a budget, and its
        # budget scenario sets one of its own.
        args = drop(args, "--max-budget-usd")
    if FILE_LINE not in prompt:
        raise SystemExit(
            "workflow prompt changed; update FILE_LINE"
        )
    any_line = prompt.replace(FILE_LINE, "the line,")
    return {
        "file-lines": (prompt, args),
        "diff-lines": (any_line, args),
        "no-schema": (prompt, drop(args, "--json-schema")),
        "max-turns": (
            prompt,
            replace(args, "--max-turns", "1"),
        ),
        "budget": (
            prompt,
            [*args, "--max-budget-usd", "0.001"],
        ),
        "denied": (RUN_IT, drop(args, "--json-schema")),
        "bare": (prompt, [*args, "--bare"]),
    }


def run(name: str, prompt: str, args: list[str]) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        work = practice_repo("median-bug", Path(tmp))
        cmd = [
            "claude",
            "-p",
            prompt,
            *args,
            *LOCAL_ONLY,
            "--output-format",
            "json",
        ]
        env = {
            k: v
            for k, v in os.environ.items()
            if k != "ANTHROPIC_API_KEY"
        }
        out = subprocess.run(
            cmd,
            cwd=work,
            env=env,
            capture_output=True,
            text=True,
            timeout=600,
            check=False,
            stdin=subprocess.DEVNULL,
        )
    # The checkout's temporary path names this machine; keep it
    # out of the record.
    stdout = out.stdout.replace(str(work), "$WORK")
    stderr = out.stderr.replace(str(work), "$WORK")
    try:
        result = json.loads(stdout)
    except json.JSONDecodeError:
        result = None
    record: dict = {
        "date": datetime.date.today().isoformat(),
        "claude_code": subprocess.run(
            ["claude", "--version"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.split()[0],
        "scenario": name,
        "prompt": prompt,
        "args": args,
        "local_only_args": LOCAL_ONLY,
        "exit_status": out.returncode,
        "stderr": stderr[-2000:],
    }
    if result is None:
        record["stdout"] = stdout[-2000:]
        return record
    record["result_keys"] = sorted(result)
    for key in (
        "type",
        "subtype",
        "is_error",
        "num_turns",
        "duration_ms",
        "total_cost_usd",
        "structured_output",
        "permission_denials",
        "errors",
        "modelUsage",
    ):
        if key in result:
            record[key] = result[key]
    if isinstance(result.get("result"), str):
        record["result"] = result["result"][-2000:]
    return record


def main() -> None:
    table = scenarios()
    parser = argparse.ArgumentParser()
    parser.add_argument("names", nargs="*")
    parser.add_argument("--repeat", type=int, default=0)
    opts = parser.parse_args()
    unknown = set(opts.names) - set(table)
    if unknown:
        parser.error(f"unknown scenario: {sorted(unknown)}")
    for name in opts.names or list(table):
        prompt, args = table[name]
        if opts.repeat:
            dests = [
                SESSIONS / name / f"{i}.json"
                for i in range(1, opts.repeat + 1)
            ]
        else:
            dests = [SESSIONS / f"{name}.json"]
        for dest in dests:
            record = run(name, prompt, args)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(json.dumps(record, indent=2) + "\n")
            print(
                f"{dest.relative_to(LAB.parent)}: exit"
                f" {record['exit_status']}"
                f" {record.get('subtype')}",
                file=sys.stderr,
            )


if __name__ == "__main__":
    main()
