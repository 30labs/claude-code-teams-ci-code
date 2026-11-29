"""Run chapter 5's managed-settings scenarios in the lab container.

Usage:
    docker build -t teams-ci-lab:2.1.332 container
    CLAUDE_CODE_OAUTH_TOKEN=... uv run python runs/managed.py [name ...]

Each scenario in container/managed_steps.py runs in a fresh container
with its managed file mounted read-only at the Linux system path, so
the host's own settings are never touched. The records are written to
sessions/managed/<name>.json.

The token comes from `claude setup-token` and reaches the container
only as an environment variable; it is never written to a file.
"""

import datetime
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
SESSIONS = LAB.parent / "sessions" / "managed"
IMAGE = "teams-ci-lab:2.1.332"
SYSTEM_PATH = "/etc/claude-code/managed-settings.json"


def scenarios() -> dict[str, tuple[str | None, list[str]]]:
    path = LAB / "container/managed_steps.py"
    spec = importlib.util.spec_from_file_location("steps", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.SCENARIOS


def main() -> None:
    if not os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"):
        raise SystemExit("CLAUDE_CODE_OAUTH_TOKEN is not set")
    table = scenarios()
    names = sys.argv[1:] or list(table)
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
    SESSIONS.mkdir(parents=True, exist_ok=True)
    for name in names:
        managed, _ = table[name]
        mounts = ["-v", f"{LAB}:/lab:ro"]
        if managed:
            mounts += [
                "-v",
                f"{LAB / 'managed' / managed}:{SYSTEM_PATH}:ro",
            ]
        out = subprocess.run(
            [
                *base,
                *mounts,
                IMAGE,
                "python3",
                "/lab/container/managed_steps.py",
                name,
            ],
            capture_output=True,
            text=True,
            timeout=900,
            check=False,
        )
        if out.returncode != 0:
            raise SystemExit(
                f"{name}: steps exited {out.returncode}: {out.stderr}"
            )
        record = {
            "date": datetime.date.today().isoformat(),
            "claude_code": version,
            **json.loads(out.stdout),
        }
        dest = SESSIONS / f"{name}.json"
        dest.write_text(json.dumps(record, indent=2) + "\n")
        print(json.dumps(record))


if __name__ == "__main__":
    main()
