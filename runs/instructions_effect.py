"""Run one task with and without a section of the team CLAUDE.md.

Usage: uv run python runs/instructions_effect.py

Two checkouts of practice/base get the same task. "with" carries
team-repo/CLAUDE.md; "without" carries instructions/without-section.md
as its CLAUDE.md, the same file minus the "Public functions"
section. Each run's diff, and the files it changed, are written
to sessions/instructions/.
"""

import datetime
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
SESSIONS = LAB.parent / "sessions" / "instructions"
VARIANTS = {
    "with": LAB / "team-repo/CLAUDE.md",
    "without": LAB / "instructions/without-section.md",
}
TASK = "Add a public function median(values) to stats.py."


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def checkout(name: str, root: Path) -> Path:
    work = root / name
    shutil.copytree(LAB / "practice/base", work)
    shutil.copy(VARIANTS[name], work / "CLAUDE.md")
    git(work, "init", "-q", "-b", "main")
    git(work, "config", "user.email", "dev@example.com")
    git(work, "config", "user.name", "dev")
    git(work, "add", "-A")
    git(work, "commit", "-q", "-m", "base")
    return work


def run(work: Path) -> dict[str, object]:
    cmd = [
        "claude",
        "-p",
        TASK,
        "--model",
        "haiku",
        "--setting-sources",
        "project,local",
        "--strict-mcp-config",
        "--disable-slash-commands",
        "--no-session-persistence",
        "--permission-mode",
        "acceptEdits",
        "--allowedTools",
        "Read,Edit,Write,Glob,Grep",
        "--max-turns",
        "12",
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
    git(work, "add", "-A")
    keep = SESSIONS / work.name
    keep.mkdir(parents=True, exist_ok=True)
    for rel in git(
        work, "diff", "--cached", "--name-only"
    ).split():
        dest = keep / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(work / rel, dest)
    return {
        "models": sorted(result.get("modelUsage", {})),
        "files": git(
            work, "diff", "--cached", "--name-only"
        ).split(),
        "diff": git(work, "diff", "--cached"),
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
        for name in VARIANTS:
            rec = run(checkout(name, Path(tmp)))
            diff = rec.pop("diff")
            (SESSIONS / f"{name}.diff").write_text(str(diff))
            meta = {
                "date": datetime.date.today().isoformat(),
                "claude_code": version,
                "variant": name,
                **rec,
            }
            dest = SESSIONS / f"{name}.json"
            dest.write_text(json.dumps(meta, indent=2) + "\n")
            print(json.dumps(meta))


if __name__ == "__main__":
    main()
