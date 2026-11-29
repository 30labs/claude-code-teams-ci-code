"""Hold chapter 15's telemetry record to what the chapter says of it."""

import json
from collections import Counter
from pathlib import Path

import pytest

LAB = Path(__file__).resolve().parents[1]
RECORD = LAB.parent / "sessions/telemetry/review.json"
IDENTITY = {
    "user.email",
    "user.account_uuid",
    "user.account_id",
    "user.id",
    "organization.id",
}
TOKEN_KEYS = {
    "input": "inputTokens",
    "output": "outputTokens",
    "cacheRead": "cacheReadInputTokens",
    "cacheCreation": "cacheCreationInputTokens",
}


@pytest.fixture(scope="module")
def record() -> dict:
    return json.loads(RECORD.read_text())


def points(record: dict, name: str) -> list[dict]:
    return [m for m in record["metrics"] if m["name"] == name]


def test_the_collector_received_four_metrics(record):
    names = {m["name"]: m["unit"] for m in record["metrics"]}
    assert names == {
        "claude_code.session.count": "",
        "claude_code.cost.usage": "USD",
        "claude_code.token.usage": "tokens",
        "claude_code.active_time.total": "s",
    }
    assert [p["value"] for p in points(
        record, "claude_code.session.count"
    )] == [1]


def test_one_cost_point_per_request_adds_up_to_the_run(record):
    costs = points(record, "claude_code.cost.usage")
    requests = [
        e for e in record["events"]
        if e["event.name"] == "api_request"
    ]
    assert len(costs) == len(requests) == 5
    assert [c["value"] for c in costs] == pytest.approx(
        [e["cost_usd"] for e in requests]
    )
    assert sum(c["value"] for c in costs) == pytest.approx(
        record["total_cost_usd"]
    )


def test_tokens_by_type_match_the_runs_usage(record):
    (usage,) = record["modelUsage"].values()
    totals = Counter()
    for p in points(record, "claude_code.token.usage"):
        totals[p["attributes"]["type"]] += p["value"]
    assert set(totals) == set(TOKEN_KEYS)
    for kind, key in TOKEN_KEYS.items():
        assert totals[kind] == usage[key]


def test_every_point_carries_the_team_and_model(record):
    for m in record["metrics"]:
        assert m["attributes"]["team.id"] == "platform"
        if m["name"] in ("claude_code.cost.usage",
                         "claude_code.token.usage"):
            assert m["attributes"]["model"] == "claude-haiku-5-5"
            assert m["attributes"]["query_source"] == "main"
    assert record["resource"]["team.id"] == "platform"
    assert record["resource"]["service.name"] == "claude-code"


def test_the_events_the_run_sent(record):
    names = Counter(e["event.name"] for e in record["events"])
    assert names == {
        "api_request": 5,
        "tool_decision": 4,
        "tool_result": 4,
        "plugin_loaded": 5,
        "user_prompt": 1,
        "assistant_response": 1,
        "managed_settings_resolved": 1,
    }
    for e in record["events"]:
        if e["event.name"] == "api_request":
            assert e["query_source"] == "sdk"


def test_prompt_and_response_stay_redacted(record):
    for e in record["events"]:
        if e["event.name"] == "user_prompt":
            assert e["prompt"] == e["prompt_text"] == "<REDACTED>"
            assert int(e["prompt_length"]) > 0
        if e["event.name"] == "assistant_response":
            assert e["response"] == "<REDACTED>"


def test_the_collector_dropped_who_ran_it(record):
    found = set()
    for m in record["metrics"]:
        found |= IDENTITY & set(m["attributes"])
    for e in record["events"]:
        found |= IDENTITY & set(e)
    found |= IDENTITY & set(record["resource"])
    assert not found
    assert "@" not in RECORD.read_text()


def test_the_run_used_the_managed_env():
    managed = json.loads(
        (LAB / "telemetry/managed-settings.json").read_text()
    )["env"]
    sent = json.loads(RECORD.read_text())["env"]
    for key, val in managed.items():
        if key == "OTEL_EXPORTER_OTLP_ENDPOINT":
            assert sent[key] == "http://127.0.0.1:4318"
        else:
            assert sent[key] == val


def telemetry_run():
    import importlib.util

    path = LAB / "runs/telemetry.py"
    spec = importlib.util.spec_from_file_location("telemetry", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_read_export_parses_otlp_json(tmp_path):
    def kv(key, kind, val):
        return {"key": key, "value": {kind: val}}

    metrics = {"resourceMetrics": [{
        "resource": {"attributes": [
            kv("service.name", "stringValue", "claude-code")
        ]},
        "scopeMetrics": [{"metrics": [{
            "name": "claude_code.session.count",
            "sum": {"dataPoints": [{
                "asInt": "1",
                "attributes": [
                    kv("anthropic.custom_base_url", "boolValue", False)
                ],
            }]},
        }, {
            "name": "claude_code.cost.usage",
            "unit": "USD",
            "sum": {"dataPoints": [{"asDouble": 0.5}]},
        }]}],
    }]}
    logs = {"resourceLogs": [{
        "resource": {"attributes": []},
        "scopeLogs": [{"logRecords": [{"attributes": [
            kv("event.name", "stringValue", "api_request"),
            kv("event.sequence", "intValue", "8"),
            kv("prompt_length", "stringValue", "677"),
        ]}]}],
    }]}
    path = tmp_path / "telemetry.jsonl"
    path.write_text(json.dumps(metrics) + "\n" + json.dumps(logs))
    got = telemetry_run().read_export(path)
    assert got["resource"] == {"service.name": "claude-code"}
    assert got["metrics"] == [
        {
            "name": "claude_code.session.count",
            "unit": "",
            "value": 1,
            "attributes": {"anthropic.custom_base_url": False},
        },
        {
            "name": "claude_code.cost.usage",
            "unit": "USD",
            "value": 0.5,
            "attributes": {},
        },
    ]
    assert got["events"] == [{
        "event.name": "api_request",
        "event.sequence": 8,
        "prompt_length": "677",
    }]


def test_the_collector_config_deletes_every_identity_key():
    text = (LAB / "telemetry/collector.yaml").read_text()
    deleted = set()
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.strip().startswith("- key:"):
            if lines[i + 1].strip() == "action: delete":
                deleted.add(line.split(":", 1)[1].strip())
    assert deleted == IDENTITY


def test_the_chapters_counts(record):
    assert len(record["metrics"]) == 27
    assert len(record["events"]) == 21
    assert len(points(record, "claude_code.token.usage")) == 20
    (active,) = points(record, "claude_code.active_time.total")
    assert round(active["value"], 1) == 17.4
    (prompt,) = [
        e for e in record["events"]
        if e["event.name"] == "user_prompt"
    ]
    assert prompt["prompt_length"] == "677"
    assert round(record["total_cost_usd"], 7) == 0.0043275
