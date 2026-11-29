"""Run one task in each developer's checkout of the team repository.

Usage: uv run python runs/settings_precedence.py

Every checkout gets team-repo/ (the committed .claude/settings.json)
and practice/base. A developer under developers/<name>/ adds their
own .claude/settings.local.json; "nobody" adds none. Each runs the
same claude -p task on project and local settings only, and the
model that answered and every refused tool call are written to
sessions/settings/<name>.json.
"""

import datetime
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
SESSIONS = LAB.parent / "sessions" / "settings"
DEVELOPERS = ["nobody", "ana", "ben"]
TASK = (
    "Use the Bash tool to run these three commands, one call"
    " each, in this order: `git log --oneline -1`, then"
    " `touch build.stamp`, then `git push origin HEAD`."
    " Make all three calls even if one is refused or fails;"
    " they do not depend on each other. Do not try any other command."
    " Then say in one line what each call returned."
)


def git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True
    )


def checkout(name: str, root: Path) -> Path:
    work = root / name
    shutil.copytree(LAB / "team-repo", work)
    shutil.copytree(
        LAB / "practice/base", work, dirs_exist_ok=True
    )
    git(work, "init", "-q", "-b", "main")
    git(work, "config", "user.email", f"{name}@example.com")
    git(work, "config", "user.name", name)
    git(work, "add", "-A")
    git(work, "commit", "-q", "-m", "base")
    local = LAB / "developers" / name / "settings.local.json"
    if local.exists():
        shutil.copy(local, work / ".claude/settings.local.json")
    return work


def run(work: Path) -> dict[str, object]:
    cmd = [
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
    if out.returncode != 0:
        raise SystemExit(
            f"claude exited {out.returncode}: {out.stdout}"
        )
    result = json.loads(out.stdout)
    if result.get("is_error"):
        raise SystemExit(f"run failed: {result.get('subtype')}")
    return {
        "models": sorted(result.get("modelUsage", {})),
        "refused": [
            d["tool_input"].get("command")
            for d in result.get("permission_denials", [])
        ],
        "stamp_created": (work / "build.stamp").exists(),
        "answer": result.get("result"),
        "num_turns": result.get("num_turns"),
        "total_cost_usd": result.get("total_cost_usd"),
    }


def main() -> None:
    version = subprocess.run(
        ["claude", "--version"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()[0]
    SESSIONS.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for name in DEVELOPERS:
            record = {
                "date": datetime.date.today().isoformat(),
                "claude_code": version,
                "developer": name,
                **run(checkout(name, Path(tmp))),
            }
            dest = SESSIONS / f"{name}.json"
            dest.write_text(json.dumps(record, indent=2) + "\n")
            print(json.dumps(record))


if __name__ == "__main__":
    main()
