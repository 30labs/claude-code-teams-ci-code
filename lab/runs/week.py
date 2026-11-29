"""Run one week of pull requests with and without the limits.

Usage: uv run python runs/week.py [before|after ...]

Plays the events in WEEK, in order, against the review workflow
twice. `after` is the workflow as committed: the event types it
lists, its skip on drafts, its prepare step, and its claude_args.
`before` is the same review with those limits taken out: GitHub's
default pull request types, no draft condition, no prepare step
(the plain diff and no focus), and the claude_args without
--max-turns or --max-budget-usd, on Sonnet.

Each event the workflow would act on runs the Claude step the way
runs/review_step.py does, on that branch of the report service.
Every event is recorded, run or not, to
sessions/week/<config>/<nn>.json, replacing the config's earlier
records. It uses the signed-in subscription, never
ANTHROPIC_API_KEY.
"""

import datetime
import importlib.util
import json
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

LAB = Path(__file__).resolve().parents[1]
SESSIONS = LAB.parent / "sessions" / "week"
PRACTICE = LAB / "practice" / "reports"
DEFAULT_TYPES = ["opened", "synchronize", "reopened"]
NOT_DRAFT = "${{ !github.event.pull_request.draft }}"
PLAIN_DIFF = "git diff origin/main...HEAD"

# (pull request, branch, event, draft): a week on one repository.
WEEK: list[tuple[int, str, str, bool]] = [
    (101, "paging-bug", "opened", False),
    (102, "store-refactor", "opened", False),
    (103, "list-suffix", "opened", True),
    (103, "list-suffix", "synchronize", True),
    (102, "store-refactor", "synchronize", False),
    (103, "list-suffix", "synchronize", True),
    (104, "docs-guide", "opened", False),
    (103, "list-suffix", "ready_for_review", False),
    (105, "summary-range", "opened", False),
    (104, "docs-guide", "synchronize", False),
    (106, "lock-bump", "opened", False),
    (105, "summary-range", "synchronize", False),
]


def review_step():
    path = LAB / "runs/review_step.py"
    spec = importlib.util.spec_from_file_location(
        "review_step", path
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def unlimited(args: list[str]) -> list[str]:
    """The arguments without the turn and dollar limits, on Sonnet."""
    out, it = [], iter(args)
    for arg in it:
        if arg in (
            "--max-turns",
            "--max-budget-usd",
            "--model",
        ):
            next(it)
        else:
            out.append(arg)
    return ["--model", "sonnet", *out]


def committed(workflow: Path) -> tuple[list[str], bool]:
    """The workflow's event types, and whether it skips drafts."""
    data = yaml.safe_load(workflow.read_text())
    # PyYAML reads the bare key `on` as True.
    types = data[True]["pull_request"]["types"]
    job = data["jobs"]["review"]
    return types, job.get("if") == NOT_DRAFT


def main() -> None:
    names = sys.argv[1:] or ["before", "after"]
    if any(n not in ("before", "after") for n in names):
        sys.exit(__doc__)
    rs = review_step()
    step = rs.claude_step(rs.WORKFLOW)
    workflow_args = shlex.split(step["claude_args"])
    types, skips_drafts = committed(rs.WORKFLOW)
    version = subprocess.run(
        ["claude", "--version"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()[0]
    for name in names:
        after = name == "after"
        args = (
            workflow_args if after else unlimited(workflow_args)
        )
        dest = SESSIONS / name
        dest.mkdir(parents=True, exist_ok=True)
        for old in dest.glob("*.json"):
            old.unlink()
        for n, (pr, branch, event, draft) in enumerate(WEEK, 1):
            record = {
                "date": datetime.date.today().isoformat(),
                "claude_code": version,
                "config": name,
                "pr": pr,
                "branch": branch,
                "event": event,
                "draft": draft,
                "args": args,
                "ran": False,
            }
            if event not in (types if after else DEFAULT_TYPES):
                record["why"] = "event not listed"
            elif after and skips_drafts and draft:
                record["why"] = "draft"
            else:
                with tempfile.TemporaryDirectory() as tmp:
                    work = rs.practice_repo(
                        PRACTICE, branch, Path(tmp)
                    )
                    if after:
                        outputs = rs.prepare(work)
                    else:
                        outputs = {
                            "diff": PLAIN_DIFF,
                            "focus": "",
                        }
                    record["prepare"] = outputs
                    if outputs.get("skip") == "true":
                        record["why"] = "prepare skipped it"
                    else:
                        context = {"github.base_ref": "main"}
                        for key, value in outputs.items():
                            context[
                                f"steps.prepare.outputs.{key}"
                            ] = value
                        prompt = rs.expand(
                            step["prompt"], context
                        )
                        result = rs.run_claude(
                            work, prompt, args
                        )
                        record.update(
                            ran=True,
                            subtype=result.get("subtype"),
                            num_turns=result.get("num_turns"),
                            total_cost_usd=result.get(
                                "total_cost_usd"
                            ),
                            modelUsage=result.get("modelUsage"),
                            findings=result[
                                "structured_output"
                            ].get("findings", []),
                        )
            path = dest / f"{n:02}.json"
            path.write_text(json.dumps(record, indent=2) + "\n")
            cost = record.get("total_cost_usd")
            shown = f" US${cost:.4f}" if record["ran"] else ""
            print(
                f"{path.relative_to(LAB.parent)} #{pr} {event}"
                f" {record.get('why', 'ran')}{shown}"
            )


if __name__ == "__main__":
    main()
