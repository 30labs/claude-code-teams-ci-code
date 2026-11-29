"""Chapter 4's steps, run inside the lab container by runs/marketplace.py.

A fresh developer clones the team repository, whose committed
.claude/settings.json declares the acme-team marketplace and enables
team-conventions from it. Each step records what Claude Code did, and
the whole record is printed to stdout as one JSON object.

The marketplace URL in the settings file is the team's real remote;
git's insteadOf points it at a local repository built from
lab/marketplace, so nothing leaves the container.
"""

import json
import os
import pty
import re
import select
import shutil
import subprocess
import time
from pathlib import Path

LAB = Path("/lab")
REMOTE = "https://git.example.com/acme/plugins.git"
MARKET = Path("/tmp/acme-team")
WORK = Path("/home/dev/app")
SKILL_TASK = (
    "stats.py just gained a mean(values) function. Record that"
    " change in CHANGES.md the way this team does."
)
TRUST_QUOTES = [
    "Is this a project you created or one you trust?",
    "Trusting this folder loads .claude/settings.json.",
]
LIST_TASK = (
    "List the skills you can use whose names contain"
    ' "changelog". Reply with just their names, or NONE.'
)


def sh(
    *cmd: str, cwd: Path | None = None
) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


def git(cwd: Path, *args: str) -> None:
    out = sh("git", *args, cwd=cwd)
    if out.returncode != 0:
        raise SystemExit(f"git {args} failed: {out.stderr}")


def publish(
    version: str, marker_from: str | None = None
) -> None:
    """Commit lab/marketplace at `version` and tag it v<version>."""
    if not MARKET.exists():
        shutil.copytree(LAB / "marketplace", MARKET)
        git(MARKET, "init", "-q", "-b", "main")
    plugin = MARKET / "plugins/team-conventions"
    manifest = plugin / ".claude-plugin/plugin.json"
    data = json.loads(manifest.read_text())
    data["version"] = version
    manifest.write_text(json.dumps(data, indent=2) + "\n")
    skill = plugin / "skills/changelog-entry/SKILL.md"
    if marker_from:
        skill.write_text(
            skill.read_text().replace(marker_from, version)
        )
    git(MARKET, "add", "-A")
    git(
        MARKET,
        "commit",
        "-q",
        "-m",
        f"team-conventions {version}",
    )
    git(MARKET, "tag", f"v{version}")


def clone() -> None:
    shutil.copytree(LAB / "team-repo", WORK)
    shutil.copytree(
        LAB / "practice/base", WORK, dirs_exist_ok=True
    )
    git(WORK, "init", "-q", "-b", "main")
    git(WORK, "add", "-A")
    git(WORK, "commit", "-q", "-m", "base")


def plugins() -> list[str]:
    """Installed, non-built-in plugins, as `name@marketplace version`."""
    out = sh("claude", "plugin", "list", "--json", cwd=WORK)
    rows = json.loads(out.stdout or "[]")
    if isinstance(rows, dict):
        rows = rows.get("plugins", [])
    return sorted(
        f"{r.get('id')} {r.get('version')} {r.get('scope')}"
        + ("" if r.get("enabled") else " disabled")
        for r in rows
        if not str(r.get("id", "")).endswith("@builtin")
    )


def marketplaces() -> list[dict]:
    """The acme-team entries, without paths and timestamps."""
    out = sh(
        "claude", "plugin", "marketplace", "list", "--json", cwd=WORK
    )
    rows = json.loads(out.stdout or "[]")
    if isinstance(rows, dict):
        rows = rows.get("marketplaces", [])
    volatile = ("path", "location", "updated", "at")
    return [
        {
            k: v
            for k, v in r.items()
            if not k.lower().endswith(volatile)
        }
        for r in rows
        if r.get("name") == "acme-team"
    ]


def command(*args: str) -> dict[str, object]:
    out = sh("claude", *args, cwd=WORK)
    text = (out.stdout + out.stderr).strip()
    return {
        "command": "claude " + " ".join(args),
        "exit": out.returncode,
        "output": re.sub(r"\s+", " ", text)[-400:],
    }


def session(task: str, *extra: str) -> dict[str, object]:
    out = sh(
        "claude",
        "-p",
        task,
        "--model",
        "haiku",
        "--setting-sources",
        "project,local",
        "--no-session-persistence",
        "--max-turns",
        "8",
        "--output-format",
        "json",
        *extra,
        cwd=WORK,
    )
    if out.returncode != 0:
        raise SystemExit(
            f"claude exited {out.returncode}: {out.stdout}"
        )
    result = json.loads(out.stdout)
    return {
        "subtype": result.get("subtype"),
        "answer": result.get("result"),
        "models": sorted(result.get("modelUsage", {})),
        "total_cost_usd": result.get("total_cost_usd"),
    }


def screen(raw: bytes) -> str:
    text = raw.decode("utf-8", "replace")
    text = re.sub(r"\x1b\[[0-9;?<>=]*[ -/]*[@-~]", " ", text)
    text = re.sub(
        r"\x1b\][^\x07]*\x07|\x1b[=>()][0-9A-Za-z]?", " ", text
    )
    return re.sub(r"\s+", " ", text)


def first_session() -> dict[str, object]:
    """Open Claude Code in a terminal and answer its first screens.

    Keys: Enter on the theme, Enter on the security notes, then Down
    and Enter on the trust dialog ("Yes, I trust this folder"). The
    screens are kept, so the record shows what the developer saw.
    """
    pid, fd = pty.fork()
    if pid == 0:
        os.chdir(WORK)
        os.environ["TERM"] = "xterm-256color"
        os.execvp(
            "claude",
            ["claude", "--setting-sources", "project,local"],
        )
    seen: list[str] = []

    def read(seconds: float) -> None:
        buf = b""
        end = time.time() + seconds
        while time.time() < end:
            ready, _, _ = select.select([fd], [], [], 0.3)
            if ready:
                try:
                    buf += os.read(fd, 65536)
                except OSError:
                    break
        seen.append(screen(buf))

    for keys in [b"\r", b"\r", b"\x1b[B", b"\r"]:
        read(8)
        os.write(fd, keys)
    read(15)
    os.kill(pid, 9)
    os.waitpid(pid, 0)
    joined = " ".join(seen)
    flat = re.sub(r"\s+", "", joined)
    return {
        "trust_dialog": "Yes, I trust this folder" in joined,
        "quotes_seen": [
            q for q in TRUST_QUOTES if re.sub(r"\s+", "", q) in flat
        ],
        "mentions_plugin": "team-conventions" in joined,
        "session_started": "shift+tabtocycle"
        in re.sub(r"\s+", "", seen[-1]),
    }


def changes() -> str | None:
    path = WORK / "CHANGES.md"
    return path.read_text().strip() if path.exists() else None


def main() -> None:
    global WORK
    git(
        Path.home(),
        "config",
        "--global",
        "user.email",
        "dev@example.com",
    )
    git(Path.home(), "config", "--global", "user.name", "dev")
    git(
        Path.home(),
        "config",
        "--global",
        f"url.file://{MARKET}.insteadOf",
        REMOTE,
    )
    publish("1.0.0")
    clone()
    record: dict[str, object] = {
        "validate": [
            command("plugin", "validate", str(MARKET)),
            command(
                "plugin",
                "validate",
                str(MARKET / "plugins/team-conventions"),
            ),
        ]
    }

    record["untrusted"] = {
        "marketplaces": marketplaces(),
        "plugins": plugins(),
        "install": command(
            "plugin",
            "install",
            "team-conventions@acme-team",
            "--scope",
            "project",
        ),
        "session": session(LIST_TASK),
    }

    record["first_session"] = first_session()
    record["trusted"] = {
        "marketplaces": marketplaces(),
        "plugins": plugins(),
    }

    install = command(
        "plugin",
        "install",
        "team-conventions@acme-team",
        "--scope",
        "project",
    )
    record["installed"] = {
        "install": install,
        "plugins": plugins(),
        "settings_diff": sh(
            "git", "diff", "--", ".claude/settings.json", cwd=WORK
        ).stdout,
        "session": session(
            SKILL_TASK, "--permission-mode", "acceptEdits"
        ),
        "changes": changes(),
    }

    # The platform team publishes 1.1.0 and the team repository moves
    # its pin to it; the developer pulls that commit.
    publish("1.1.0", marker_from="1.0.0")
    # 1.2.0 is published after it but not pinned, so an update that
    # lands on 1.1.0 followed the pin, not the newest commit.
    publish("1.2.0", marker_from="1.1.0")
    settings = WORK / ".claude/settings.json"
    moved = settings.read_text().replace('"v1.0.0"', '"v1.1.0"')
    if '"v1.1.0"' not in moved:
        raise SystemExit("the pin was not found in the settings file")
    settings.write_text(moved)
    (WORK / "CHANGES.md").unlink(missing_ok=True)
    record["pin_moved"] = {
        "settings_ref": json.loads(moved)["extraKnownMarketplaces"][
            "acme-team"
        ]["source"]["ref"],
        "tags": sh("git", "tag", "--list", cwd=MARKET).stdout.split(),
        "plugins": plugins(),
        "session": session(
            SKILL_TASK, "--permission-mode", "acceptEdits"
        ),
        "changes": changes(),
    }

    (WORK / "CHANGES.md").unlink(missing_ok=True)
    record["updated"] = {
        "marketplace_update": command(
            "plugin", "marketplace", "update", "acme-team"
        ),
        "update": command(
            "plugin",
            "update",
            "team-conventions@acme-team",
            "--scope",
            "project",
        ),
        "plugins": plugins(),
        "session": session(
            SKILL_TASK, "--permission-mode", "acceptEdits"
        ),
        "changes": changes(),
    }

    # A second developer's machine, set up by a bootstrap script before
    # anyone opens Claude Code: no trust dialog, so the script registers
    # the marketplace at the pinned tag itself, then installs.
    home = Path("/tmp/second-developer")
    home.mkdir()
    shutil.copy(Path.home() / ".gitconfig", home / ".gitconfig")
    os.environ["HOME"] = str(home)
    WORK = home / "app"
    clone()
    record["scripted"] = {
        "marketplace_add": command(
            "plugin", "marketplace", "add", f"{REMOTE}#v1.0.0"
        ),
        "install": command(
            "plugin", "install", "team-conventions@acme-team",
            "--scope", "project",
        ),
        "plugins": plugins(),
    }
    print(json.dumps(record))


if __name__ == "__main__":
    main()
