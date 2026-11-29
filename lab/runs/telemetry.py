"""Send one review run's telemetry to a local collector, for chapter 15.

Usage: uv run python runs/telemetry.py

Starts an OpenTelemetry collector in a container with
telemetry/collector.yaml, which writes what it receives to a file.
Then runs the review workflow's Claude step once on the report
service's paging-bug branch, as runs/cost.py does, with the
environment from telemetry/managed-settings.json and the endpoint
pointed at the local collector. Once the session has exited and the
collector has written its file, the collector is stopped and removed.

The record, sessions/telemetry/review.json, keeps each metric data
point and each event as the collector received them, with the run's
own total_cost_usd and usage beside them. It uses the signed-in
subscription, never ANTHROPIC_API_KEY.
"""

import datetime
import importlib.util
import json
import os
import shlex
import subprocess
import sys
import tempfile
import time
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
SESSIONS = LAB.parent / "sessions" / "telemetry"
PRACTICE = LAB / "practice" / "reports"
IMAGE = "otel/opentelemetry-collector-contrib:0.166.0"
NAME = "teams-ci-otel"
PORT = "4318"
# Short intervals, so a run of a few seconds exports before it exits.
INTERVALS = {
    "OTEL_METRIC_EXPORT_INTERVAL": "1000",
    "OTEL_LOGS_EXPORT_INTERVAL": "1000",
}


def review_step():
    path = LAB / "runs/review_step.py"
    spec = importlib.util.spec_from_file_location("review_step", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def session_env() -> dict[str, str]:
    managed = json.loads(
        (LAB / "telemetry/managed-settings.json").read_text()
    )
    env = dict(managed["env"])
    env["OTEL_EXPORTER_OTLP_ENDPOINT"] = f"http://127.0.0.1:{PORT}"
    return env | INTERVALS


def start_collector(out: Path) -> None:
    subprocess.run(
        ["docker", "rm", "-f", NAME],
        capture_output=True,
        check=False,
    )
    subprocess.run(
        [
            "docker", "run", "-d", "--name", NAME,
            "-p", f"127.0.0.1:{PORT}:4318",
            "-v",
            f"{LAB / 'telemetry/collector.yaml'}:/etc/otelcol.yaml:ro",
            "-v", f"{out}:/out",
            IMAGE, "--config", "/etc/otelcol.yaml",
        ],
        capture_output=True,
        check=True,
    )
    for _ in range(60):
        logs = subprocess.run(
            ["docker", "logs", NAME],
            capture_output=True,
            text=True,
            check=False,
        )
        if "Everything is ready" in logs.stdout + logs.stderr:
            return
        time.sleep(0.5)
    sys.exit(f"collector did not start: {logs.stderr[-2000:]}")


def stop_collector() -> None:
    subprocess.run(
        ["docker", "rm", "-f", NAME], capture_output=True, check=False
    )


def value(attr: dict) -> object:
    """An attribute's value. OTLP JSON sends intValue as a string;
    a value Claude Code itself sent as a string stays one."""
    for kind, v in attr.get("value", {}).items():
        return int(v) if kind == "intValue" else v
    return None


def attrs(items: list[dict]) -> dict:
    return {a["key"]: value(a) for a in items or []}


def read_export(path: Path) -> dict:
    metrics, events, resource = [], [], {}
    for line in path.read_text().splitlines():
        batch = json.loads(line)
        for rm in batch.get("resourceMetrics", []):
            resource |= attrs(rm["resource"].get("attributes"))
            for sm in rm.get("scopeMetrics", []):
                for m in sm.get("metrics", []):
                    # Claude Code's metrics are all sums.
                    kind = next(k for k in ("sum", "gauge") if k in m)
                    for dp in m[kind].get("dataPoints", []):
                        metrics.append({
                            "name": m["name"],
                            "unit": m.get("unit", ""),
                            "value": dp.get("asDouble",
                                            int(dp.get("asInt", 0))),
                            "attributes": attrs(dp.get("attributes")),
                        })
        for rl in batch.get("resourceLogs", []):
            resource |= attrs(rl["resource"].get("attributes"))
            for sl in rl.get("scopeLogs", []):
                for rec in sl.get("logRecords", []):
                    events.append(attrs(rec.get("attributes")))
    return {"resource": resource, "metrics": metrics, "events": events}


def main() -> None:
    rs = review_step()
    step = rs.claude_step(rs.WORKFLOW)
    args = shlex.split(step["claude_args"])
    version = subprocess.run(
        ["claude", "--version"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()[0]
    env = session_env()
    with tempfile.TemporaryDirectory() as out:
        os.chmod(out, 0o777)
        export = Path(out) / "telemetry.jsonl"
        saved = dict(os.environ)
        try:
            start_collector(Path(out))
            # run_claude passes on this process's environment.
            os.environ.update(env)
            with tempfile.TemporaryDirectory() as tmp:
                work = rs.practice_repo(
                    PRACTICE, "paging-bug", Path(tmp)
                )
                outputs = rs.prepare(work)
                context = {"github.base_ref": "main"}
                for key, val in outputs.items():
                    context[f"steps.prepare.outputs.{key}"] = val
                prompt = rs.expand(step["prompt"], context)
                result = rs.run_claude(work, prompt, args)
            # The collector's batch processor flushes within a second.
            time.sleep(5)
        finally:
            os.environ.clear()
            os.environ.update(saved)
            stop_collector()
        if not export.exists():
            sys.exit("the collector wrote no file; nothing recorded")
        received = read_export(export)
    record = {
        "date": datetime.date.today().isoformat(),
        "claude_code": version,
        "collector": IMAGE,
        "branch": "paging-bug",
        "args": args,
        "env": env,
        "total_cost_usd": result.get("total_cost_usd"),
        "usage": result.get("usage"),
        "modelUsage": result.get("modelUsage"),
        **received,
    }
    SESSIONS.mkdir(parents=True, exist_ok=True)
    path = SESSIONS / "review.json"
    path.write_text(json.dumps(record, indent=2) + "\n")
    print(
        f"recorded {path.relative_to(LAB.parent)}:"
        f" {len(received['metrics'])} data points,"
        f" {len(received['events'])} events"
    )


if __name__ == "__main__":
    main()
