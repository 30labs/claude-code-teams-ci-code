"""Run chapter 7's key and model scenarios in the lab container.

Usage:
    docker build -t teams-ci-lab:2.1.332 container
    uv run python runs/keys.py [name ...]

Each scenario in container/keys_steps.py runs in a fresh container
against tools/stub_api.py, a local stand-in for the Messages API, so
it needs no token and spends nothing. A scenario's managed file is
mounted read-only at the Linux system path. The records are written
to sessions/keys/<name>.json.
"""

import datetime
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
SESSIONS = LAB.parent / "sessions" / "keys"
IMAGE = "teams-ci-lab:2.1.332"
SYSTEM_PATH = "/etc/claude-code/managed-settings.json"


def scenarios() -> dict:
    path = LAB / "container/keys_steps.py"
    spec = importlib.util.spec_from_file_location("steps", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.SCENARIOS


def main() -> None:
    table = scenarios()
    names = sys.argv[1:] or list(table)
    version = subprocess.run(
        ["docker", "run", "--rm", IMAGE, "claude", "--version"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()[0]
    SESSIONS.mkdir(parents=True, exist_ok=True)
    for name in names:
        managed = table[name][0]
        mounts = ["-v", f"{LAB}:/lab:ro"]
        if managed:
            mounts += [
                "-v",
                f"{LAB / 'keys' / managed}:{SYSTEM_PATH}:ro",
            ]
        out = subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                *mounts,
                IMAGE,
                "python3",
                "/lab/container/keys_steps.py",
                name,
            ],
            capture_output=True,
            text=True,
            timeout=600,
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
