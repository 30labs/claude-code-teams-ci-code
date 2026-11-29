"""Record where the cost of a review run goes, for chapter 13.

Usage: uv run python runs/cost.py [--repeat N] [variant ...]

Runs the review workflow's Claude step the way runs/review_step.py
does, on the report service's practice branches, and keeps what that
script leaves out: the run's token usage by kind and its cost per
model. Each variant changes one thing against the workflow:

    haiku     the workflow as committed, on paging-bug
    sonnet    the same with --model sonnet
    large     the workflow on store-refactor, the largest diff
    floor     the workflow's arguments with a prompt that asks for
              no review at all, to show the cost of starting a run

Records go to sessions/cost/<variant>/<n>.json, replacing the
variant's earlier records. A run that ends without findings stops the
script with nothing recorded for it, as in runs/review_step.py. It
uses the signed-in subscription, never ANTHROPIC_API_KEY.
"""

import argparse
import datetime
import importlib.util
import json
import shlex
import subprocess
import tempfile
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
SESSIONS = LAB.parent / "sessions" / "cost"
PRACTICE = LAB / "practice" / "reports"
FLOOR = "Return an empty findings list. Do not read any file."

# variant: (branch, extra arguments, replace the prompt with FLOOR)
VARIANTS: dict[str, tuple[str, list[str], bool]] = {
    "haiku": ("paging-bug", [], False),
    "sonnet": ("paging-bug", ["--model", "sonnet"], False),
    "large": ("store-refactor", [], False),
    "floor": ("paging-bug", [], True),
}


def review_step():
    path = LAB / "runs/review_step.py"
    spec = importlib.util.spec_from_file_location("review_step", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def with_model(args: list[str], extra: list[str]) -> list[str]:
    """The workflow's arguments, with extra's --model replacing its own."""
    if "--model" not in extra:
        return args + extra
    out, skip = [], False
    for arg in args:
        if skip:
            skip = False
        elif arg == "--model":
            skip = True
        elif not arg.startswith("--model="):
            out.append(arg)
    return out + extra


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__.splitlines()[0]
    )
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("variants", nargs="*", choices=VARIANTS)
    opts = parser.parse_args()
    if opts.repeat < 1:
        parser.error("--repeat must be at least 1")
    repeat, names = opts.repeat, opts.variants or list(VARIANTS)
    rs = review_step()
    step = rs.claude_step(rs.WORKFLOW)
    workflow_args = shlex.split(step["claude_args"])
    version = subprocess.run(
        ["claude", "--version"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()[0]
    for name in names:
        branch, extra, floor = VARIANTS[name]
        args = with_model(workflow_args, extra)
        dest = SESSIONS / name
        dest.mkdir(parents=True, exist_ok=True)
        for old in dest.glob("*.json"):
            old.unlink()
        for n in range(1, repeat + 1):
            with tempfile.TemporaryDirectory() as tmp:
                work = rs.practice_repo(PRACTICE, branch, Path(tmp))
                outputs = rs.prepare(work)
                context = {"github.base_ref": "main"}
                for key, value in outputs.items():
                    context[f"steps.prepare.outputs.{key}"] = value
                prompt = rs.expand(step["prompt"], context)
                if floor:
                    prompt = FLOOR
                result = rs.run_claude(work, prompt, args)
            record = {
                "date": datetime.date.today().isoformat(),
                "claude_code": version,
                "variant": name,
                "branch": branch,
                "args": args,
                "prompt_chars": len(prompt),
                "diff_lines": outputs.get("lines"),
                "subtype": result.get("subtype"),
                "num_turns": result.get("num_turns"),
                "total_cost_usd": result.get("total_cost_usd"),
                "usage": result.get("usage"),
                "modelUsage": result.get("modelUsage"),
                "findings": len(
                    result["structured_output"].get("findings", [])
                ),
            }
            path = dest / f"{n}.json"
            path.write_text(json.dumps(record, indent=2) + "\n")
            print(
                f"recorded {path.relative_to(LAB.parent)}"
                f" US${record['total_cost_usd']:.4f}"
            )


if __name__ == "__main__":
    main()
