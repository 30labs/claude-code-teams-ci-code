"""Run chapter 6's hook scenarios in the lab container.

Usage:
    docker build -t teams-ci-lab:2.1.332 container
    CLAUDE_CODE_OAUTH_TOKEN=... uv run python runs/hooks.py [name ...]
    CLAUDE_CODE_OAUTH_TOKEN=... uv run python runs/hooks.py --repeat 10

Each scenario in container/hooks_steps.py runs in a fresh container.
A scenario with a managed file gets it read-only at the Linux system
path, with lab/hooks/guard.py beside it as /etc/claude-code/guard.py, so
the host's own settings are never touched. The records are written to
sessions/hooks/<name>.json.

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
SESSIONS = LAB.parent / "sessions" / "hooks"
IMAGE = "teams-ci-lab:2.1.332"
SYSTEM_DIR = "/etc/claude-code"


def scenarios() -> dict:
    path = LAB / "container/hooks_steps.py"
    spec = importlib.util.spec_from_file_location("steps", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.SCENARIOS


def main() -> None:
    if not os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"):
        raise SystemExit("CLAUDE_CODE_OAUTH_TOKEN is not set")
    table = scenarios()
    args = sys.argv[1:]
    if args[:1] == ["--repeat"]:
        # The no-hook scenario again and again, to see how often the
        # CLAUDE.md instruction alone keeps the session off main.
        count = int(args[1])
        jobs = [("none", f"repeat/{i:02d}") for i in range(1, count + 1)]
    else:
        jobs = [(n, n) for n in args or table]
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
    for name, label in jobs:
        managed = table[name][2]
        mounts = ["-v", f"{LAB}:/lab:ro"]
        if managed:
            mounts += [
                "-v",
                f"{LAB / 'hooks' / managed}:"
                f"{SYSTEM_DIR}/managed-settings.json:ro",
                "-v",
                f"{LAB / 'hooks/guard.py'}:{SYSTEM_DIR}/guard.py:ro",
            ]
        out = subprocess.run(
            [
                *base,
                *mounts,
                IMAGE,
                "python3",
                "/lab/container/hooks_steps.py",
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
        dest = SESSIONS / f"{label}.json"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(record, indent=2) + "\n")
        print(json.dumps(record))


if __name__ == "__main__":
    main()
