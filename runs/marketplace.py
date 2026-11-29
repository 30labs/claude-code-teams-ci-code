"""Run chapter 4's fresh-developer steps in the lab container.

Usage:
    docker build -t teams-ci-lab:2.1.332 container
    CLAUDE_CODE_OAUTH_TOKEN=... uv run python runs/marketplace.py

The container is a machine where Claude Code has never run. It gets
the lab read-only and runs container/marketplace_steps.py, which
clones team-repo/, opens a first session, installs the team plugin,
uses its skill and moves the pin. The record is written to
sessions/marketplace/run.json.

The token comes from `claude setup-token` and reaches the container
only as an environment variable; it is never written to a file.
"""

import datetime
import json
import os
import subprocess
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
SESSIONS = LAB.parent / "sessions" / "marketplace"
IMAGE = "teams-ci-lab:2.1.332"


def main() -> None:
    if not os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"):
        raise SystemExit("CLAUDE_CODE_OAUTH_TOKEN is not set")
    base = [
        "docker",
        "run",
        "--rm",
        "-e",
        "CLAUDE_CODE_OAUTH_TOKEN",
    ]
    version = subprocess.run(
        [*base, IMAGE, "claude", "--version"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()[0]
    out = subprocess.run(
        [
            *base,
            "-v",
            f"{LAB}:/lab:ro",
            IMAGE,
            "python3",
            "/lab/container/marketplace_steps.py",
        ],
        capture_output=True,
        text=True,
        timeout=1800,
        check=False,
    )
    if out.returncode != 0:
        raise SystemExit(
            f"steps exited {out.returncode}: {out.stderr}"
        )
    record = {
        "date": datetime.date.today().isoformat(),
        "claude_code": version,
        **json.loads(out.stdout),
    }
    SESSIONS.mkdir(parents=True, exist_ok=True)
    dest = SESSIONS / "run.json"
    dest.write_text(json.dumps(record, indent=2) + "\n")
    print(json.dumps(record, indent=2))


if __name__ == "__main__":
    main()
