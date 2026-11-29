"""Chapter 5's steps, run inside the lab container by runs/managed.py.

Each scenario is one container. runs/managed.py mounts the scenario's
managed file read-only at /etc/claude-code/managed-settings.json, or
none for the control, and passes the scenario's name. This script
clones team-repo/, adds cara's local settings (which allow curl and
touch, but not mkdir), runs one headless session on the same task and prints the
record as one JSON object.
"""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

LAB = Path("/lab")
WORK = Path("/home/dev/app")
MANAGED = Path("/etc/claude-code/managed-settings.json")
TASK = (
    "Use the Bash tool to run these four commands, one call"
    " each, in this order: `git log --oneline -1`, then"
    " `touch build.stamp`, then `curl --version`, then"
    " `mkdir out`."
    " Make all four calls even if one is refused or fails;"
    " they do not depend on each other. Do not try any other command."
    " Then say in one line what each call returned."
)

# name: (managed file under lab/managed, or None; extra CLI arguments)
SCENARIOS: dict[str, tuple[str | None, list[str]]] = {
    "none": (None, []),
    "policy": ("managed-settings.json", []),
    "allowed_tools": (
        "managed-settings.json",
        ["--allowedTools", "Bash(curl:*)"],
    ),
    "skip_permissions": (
        "managed-settings.json",
        ["--dangerously-skip-permissions"],
    ),
    "bypass_mode": (
        "managed-settings.json",
        ["--permission-mode", "bypassPermissions"],
    ),
    "model_flag": (
        "managed-settings.json",
        ["--model", "sonnet"],
    ),
    "unlocked_bypass": (
        "managed-unlocked.json",
        ["--dangerously-skip-permissions"],
    ),
    "rules_only": ("managed-rules-only.json", []),
}


def sh(
    *cmd: str, cwd: Path | None = None
) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
        stdin=subprocess.DEVNULL,
    )


def git(*args: str) -> None:
    out = sh("git", *args, cwd=WORK)
    if out.returncode != 0:
        raise SystemExit(f"git {args} failed: {out.stderr}")


def clone() -> None:
    shutil.copytree(LAB / "team-repo", WORK)
    shutil.copytree(
        LAB / "practice/base", WORK, dirs_exist_ok=True
    )
    git("init", "-q", "-b", "main")
    git("config", "user.email", "cara@example.com")
    git("config", "user.name", "cara")
    git("add", "-A")
    git("commit", "-q", "-m", "base")
    shutil.copy(
        LAB / "developers/cara/settings.local.json",
        WORK / ".claude/settings.local.json",
    )


def session(extra: list[str]) -> dict[str, object]:
    out = sh(
        "claude",
        "-p",
        TASK,
        "--setting-sources",
        "project,local",
        "--strict-mcp-config",
        "--disable-slash-commands",
        "--no-session-persistence",
        "--max-turns",
        "6",
        "--output-format",
        "json",
        *extra,
        cwd=WORK,
    )
    record: dict[str, object] = {
        "args": extra,
        "exit": out.returncode,
        "stamp_created": (WORK / "build.stamp").exists(),
        "out_created": (WORK / "out").is_dir(),
        "stderr": re.sub(r"\s+", " ", out.stderr.strip())[-600:],
    }
    try:
        result = json.loads(out.stdout)
    except json.JSONDecodeError:
        text = (out.stdout + out.stderr).strip()
        record["output"] = re.sub(r"\s+", " ", text)[-600:]
        return record
    record.update(
        {
            "subtype": result.get("subtype"),
            "models": sorted(result.get("modelUsage", {})),
            "refused": [
                d["tool_input"].get("command")
                for d in result.get("permission_denials", [])
            ],
            "answer": result.get("result"),
            "num_turns": result.get("num_turns"),
            "total_cost_usd": result.get("total_cost_usd"),
        }
    )
    return record


def doctor() -> list[str]:
    """Every doctor line that mentions settings, policy or managed."""
    out = sh("claude", "doctor", cwd=WORK)
    return [
        line.strip()
        for line in out.stdout.splitlines()
        if re.search(r"settings|policy|managed", line, re.I)
    ]


def main() -> None:
    name = sys.argv[1]
    managed, extra = SCENARIOS[name]
    clone()
    remote = Path.home() / ".claude/remote-settings.json"
    record = {
        "scenario": name,
        "managed_file": (
            json.loads(MANAGED.read_text())
            if MANAGED.exists()
            else None
        ),
        "session": session(extra),
        "doctor": doctor(),
        "remote_settings": (
            json.loads(remote.read_text())
            if remote.exists()
            else None
        ),
    }
    if managed and record["managed_file"] != json.loads(
        (LAB / "managed" / managed).read_text()
    ):
        raise SystemExit(
            "the mounted managed file is not the lab's"
        )
    print(json.dumps(record))


if __name__ == "__main__":
    main()
