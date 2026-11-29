"""Chapter 7's steps, run inside the lab container by runs/keys.py.

Each scenario is one container. runs/keys.py mounts the scenario's
managed file read-only at the system path, or none. This script
starts tools/stub_api.py on a local port, writes the scenario's user
settings, runs one headless session against the stub through
ANTHROPIC_BASE_URL and prints the record as one JSON object: every
request the stub saw, how often the key helper ran, and the
session's own result. No real key is used and nothing is spent.
"""

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

LAB = Path("/lab")
WORK = Path("/home/dev/app")
MANAGED = Path("/etc/claude-code/managed-settings.json")
LOG = Path("/tmp/stub-requests.jsonl")
CALLS = Path("/tmp/key-helper-calls")
PORT = "8787"
HELPER = "/lab/keys/key-helper.sh"
ALLOW_SLEEP = ["--allowedTools", "Bash(sleep:*)"]

# name: (managed file under lab/keys or None, user settings,
#        extra environment, CLI arguments, stub sleep seconds).
# A scenario with a sleep makes three requests, each after the
# previous call's sleep.
SCENARIOS: dict[
    str, tuple[str | None, dict, dict, list[str], int]
] = {
    "helper": (None, {"apiKeyHelper": HELPER}, {}, [], 0),
    "helper_default_ttl": (
        None, {"apiKeyHelper": HELPER}, {}, ALLOW_SLEEP, 3
    ),
    "helper_short_ttl": (
        None,
        {"apiKeyHelper": HELPER},
        {"CLAUDE_CODE_API_KEY_HELPER_TTL_MS": "1000"},
        ALLOW_SLEEP,
        3,
    ),
    "env_key_and_helper": (
        None,
        {"apiKeyHelper": HELPER},
        {"ANTHROPIC_API_KEY": "lab-env-key"},
        [],
        0,
    ),
    "auth_token": (
        None, {}, {"ANTHROPIC_AUTH_TOKEN": "lab-bearer"}, [], 0
    ),
    "noisy_helper": (
        None,
        {"apiKeyHelper": "/lab/keys/noisy-helper.sh"},
        {},
        [],
        0,
    ),
    "model_haiku": (
        None, {"apiKeyHelper": HELPER}, {}, ["--model", "haiku"], 0
    ),
    "model_sonnet": (
        None, {"apiKeyHelper": HELPER}, {}, ["--model", "sonnet"], 0
    ),
    "managed_no_flag": ("managed-models.json", {}, {}, [], 0),
    "managed_opus_flag": (
        "managed-models.json", {}, {}, ["--model", "opus"], 0
    ),
    "managed_haiku_flag": (
        "managed-models.json", {}, {}, ["--model", "haiku"], 0
    ),
    "enforced_no_flag": ("managed-enforced.json", {}, {}, [], 0),
    "enforced_opus_flag": (
        "managed-enforced.json", {}, {}, ["--model", "opus"], 0
    ),
}


def squash(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip())[-600:]


def relative(entry: dict, started: float) -> dict:
    """The request with its time in seconds into the session."""
    return {**entry, "time": offset(entry["time"], started)}


def offset(moment: float, started: float) -> float:
    return round(moment - started, 1)


def main() -> None:
    name = sys.argv[1]
    managed, settings, env, args, sleep = SCENARIOS[name]
    WORK.mkdir()
    subprocess.run(
        ["git", "init", "-q"], cwd=WORK, check=True
    )
    user = Path.home() / ".claude/settings.json"
    user.parent.mkdir(exist_ok=True)
    user.write_text(json.dumps(settings))
    stub = subprocess.Popen(
        ["python3", str(LAB / "tools/stub_api.py"), PORT, str(LOG)],
        env={
            **os.environ,
            "STUB_SLEEP": str(sleep),
            "STUB_ROUNDS": "2",
        },
    )
    time.sleep(1)
    session_env = {
        **os.environ,
        "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{PORT}",
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
        **env,
    }
    started = time.time()
    out = subprocess.run(
        [
            "claude",
            "-p",
            "Say hello.",
            "--output-format",
            "json",
            "--no-session-persistence",
            "--max-turns",
            "5",
            *args,
        ],
        cwd=WORK,
        env=session_env,
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        timeout=300,
        check=False,
    )
    stub.terminate()
    record: dict[str, object] = {
        "scenario": name,
        "managed_file": (
            json.loads(MANAGED.read_text())
            if MANAGED.exists()
            else None
        ),
        "user_settings": settings,
        "env": env,
        "args": args,
        "exit": out.returncode,
        "stderr": squash(out.stderr),
        "requests": [
            relative(json.loads(line), started)
            for line in LOG.read_text().splitlines()
        ]
        if LOG.exists()
        else [],
        "helper_calls": [
            offset(float(t), started)
            for t in CALLS.read_text().split()
        ]
        if CALLS.exists()
        else [],
    }
    try:
        result = json.loads(out.stdout)
    except json.JSONDecodeError:
        record["output"] = squash(out.stdout)
    else:
        record.update(
            {
                "is_error": result.get("is_error"),
                "result": result.get("result"),
                "models": sorted(result.get("modelUsage", {})),
            }
        )
    if managed and record["managed_file"] != json.loads(
        (LAB / "keys" / managed).read_text()
    ):
        raise SystemExit("the mounted managed file is not the lab's")
    print(json.dumps(record))


if __name__ == "__main__":
    main()
