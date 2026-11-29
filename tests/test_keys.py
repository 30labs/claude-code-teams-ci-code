"""Hold chapter 7's stub API and its recorded runs to their claims."""

import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

LAB = Path(__file__).resolve().parents[1]
STUB = LAB / "tools/stub_api.py"
SESSIONS = LAB.parent / "sessions/keys"
NAMES = [
    "helper",
    "helper_default_ttl",
    "helper_short_ttl",
    "env_key_and_helper",
    "auth_token",
    "noisy_helper",
    "model_haiku",
    "model_sonnet",
    "managed_no_flag",
    "managed_opus_flag",
    "managed_haiku_flag",
    "enforced_no_flag",
    "enforced_opus_flag",
]
OPUS, SONNET, HAIKU = (
    "claude-opus-5-5",
    "claude-sonnet-5-5",
    "claude-haiku-5-5",
)


def run(name: str) -> dict:
    return json.loads((SESSIONS / f"{name}.json").read_text())


def keys(name: str) -> list[str | None]:
    return [r["x-api-key"] for r in run(name)["requests"]]


def models(name: str) -> list[str]:
    return [r["model"] for r in run(name)["requests"]]


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def stub(tmp_path: Path):
    port, log = free_port(), tmp_path / "log.jsonl"
    proc = subprocess.Popen(
        [sys.executable, str(STUB), str(port), str(log)],
        env={**os.environ, "STUB_SLEEP": "2"},
    )
    for _ in range(50):
        try:
            socket.create_connection(
                ("127.0.0.1", port)
            ).close()
            break
        except OSError:
            time.sleep(0.1)
    else:
        proc.terminate()
        pytest.fail("the stub never opened its port")
    yield f"http://127.0.0.1:{port}", log
    proc.terminate()
    proc.wait()


def send(
    url: str, body: dict, path: str = "/v1/messages"
) -> bytes:
    req = urllib.request.Request(
        url + path,
        data=json.dumps(body).encode(),
        headers={
            "x-api-key": "k",
            "content-type": "application/json",
        },
    )
    with urllib.request.urlopen(req) as resp:
        return resp.read()


def post(url: str, body: dict) -> dict:
    return json.loads(send(url, body))


def test_stub_records_the_key_and_model(stub) -> None:
    url, log = stub
    reply = post(url, {"model": "m", "messages": []})
    assert reply["content"] == [
        {"type": "text", "text": "stub reply"}
    ]
    entry = json.loads(log.read_text())
    assert (entry["model"], entry["x-api-key"]) == ("m", "k")


def test_stub_asks_for_a_sleep_until_a_tool_result(
    stub,
) -> None:
    url, _ = stub
    tools = [{"name": "Bash"}]
    first = post(
        url, {"model": "m", "tools": tools, "messages": []}
    )
    assert first["content"][0]["input"] == {
        "command": "sleep 2"
    }
    done = [
        {"role": "user", "content": [{"type": "tool_result"}]}
    ]
    second = post(
        url, {"model": "m", "tools": tools, "messages": done}
    )
    assert second["stop_reason"] == "end_turn"


def test_stub_streams_the_same_reply(stub) -> None:
    url, _ = stub
    raw = send(
        url, {"model": "m", "stream": True, "messages": []}
    )
    events = [
        json.loads(line[len("data: ") :])
        for line in raw.decode().splitlines()
        if line.startswith("data: ")
    ]
    assert [e["type"] for e in events] == [
        "message_start",
        "content_block_start",
        "content_block_delta",
        "content_block_stop",
        "message_delta",
        "message_stop",
    ]
    assert events[2]["delta"] == {
        "type": "text_delta",
        "text": "stub reply",
    }
    assert events[4]["delta"]["stop_reason"] == "end_turn"


def test_stub_counts_tokens_and_refuses_other_paths(
    stub,
) -> None:
    url, log = stub
    counted = send(url, {}, "/v1/messages/count_tokens")
    assert json.loads(counted) == {"input_tokens": 10}
    with pytest.raises(urllib.error.HTTPError) as err:
        send(url, {}, "/v1/other")
    assert err.value.code == 404
    err.value.close()
    paths = [
        json.loads(x)["path"] for x in log.read_text().splitlines()
    ]
    assert paths == ["/v1/messages/count_tokens", "/v1/other"]


@pytest.mark.parametrize("name", NAMES)
def test_every_run_finished_on_the_pinned_version(
    name: str,
) -> None:
    record = run(name)
    assert record["claude_code"] == "2.1.332"
    assert record["exit"] == 0
    assert record["requests"]
    assert {r["path"] for r in record["requests"]} == {
        "/v1/messages"
    }
    assert {
        r["anthropic-version"] for r in record["requests"]
    } == {"2023-06-01"}
    if name != "noisy_helper":
        assert record["stderr"] == ""


def test_the_helper_key_goes_out_in_both_headers() -> None:
    (request,) = run("helper")["requests"]
    assert request["x-api-key"] == "lab-key-1"
    assert request["authorization"] == "Bearer lab-key-1"
    assert len(run("helper")["helper_calls"]) == 1


def test_the_default_ttl_reuses_one_key() -> None:
    record = run("helper_default_ttl")
    assert keys("helper_default_ttl") == ["lab-key-1"] * 3
    assert len(record["helper_calls"]) == 1
    times = [r["time"] for r in record["requests"]]
    assert times[-1] - times[0] >= 6


def test_a_short_ttl_refreshes_one_request_late() -> None:
    record = run("helper_short_ttl")
    assert record["env"] == {
        "CLAUDE_CODE_API_KEY_HELPER_TTL_MS": "1000"
    }
    assert keys("helper_short_ttl") == [
        "lab-key-1",
        "lab-key-1",
        "lab-key-2",
    ]
    calls = record["helper_calls"]
    times = [r["time"] for r in record["requests"]]
    assert len(calls) == 3
    # The second call starts when the second request goes out, so
    # the key it fetches reaches only the third request.
    assert calls[0] <= times[0] < calls[1] + 1 < times[2]
    assert times[2] - times[1] >= 2.5


def test_an_env_key_and_a_helper_send_different_keys() -> None:
    (request,) = run("env_key_and_helper")["requests"]
    assert request["x-api-key"] == "lab-env-key"
    assert request["authorization"] == "Bearer lab-key-1"


def test_an_auth_token_goes_out_as_bearer_only() -> None:
    (request,) = run("auth_token")["requests"]
    assert request["x-api-key"] is None
    assert request["authorization"] == "Bearer lab-bearer"


def test_a_noisy_helper_sends_an_empty_key() -> None:
    record = run("noisy_helper")
    assert "contains a line break" in record["stderr"]
    assert "print only the key" in record["stderr"]
    assert keys("noisy_helper") == [""]


@pytest.mark.parametrize(
    ("name", "model"),
    [
        ("helper", OPUS),
        ("model_haiku", HAIKU),
        ("model_sonnet", SONNET),
        ("managed_no_flag", OPUS),
        ("managed_opus_flag", OPUS),
        ("managed_haiku_flag", HAIKU),
        ("enforced_no_flag", SONNET),
        ("enforced_opus_flag", SONNET),
    ],
)
def test_each_run_asked_for_its_model(
    name: str, model: str
) -> None:
    assert models(name) == [model]
    assert run(name)["models"] == [model]


@pytest.mark.parametrize(
    ("name", "managed", "args"),
    [
        ("managed_no_flag", "managed-models.json", []),
        (
            "managed_opus_flag",
            "managed-models.json",
            ["--model", "opus"],
        ),
        (
            "managed_haiku_flag",
            "managed-models.json",
            ["--model", "haiku"],
        ),
        ("enforced_no_flag", "managed-enforced.json", []),
        (
            "enforced_opus_flag",
            "managed-enforced.json",
            ["--model", "opus"],
        ),
    ],
)
def test_the_managed_runs_mounted_the_lab_file(
    name: str, managed: str, args: list[str]
) -> None:
    record = run(name)
    assert record["managed_file"] == json.loads(
        (LAB / "keys" / managed).read_text()
    )
    assert record["args"] == args
    assert record["user_settings"] == {}
    assert record["helper_calls"]


@pytest.mark.parametrize(
    "name",
    [
        n
        for n in NAMES
        if "managed" not in n and "enforced" not in n
    ],
)
def test_the_other_runs_had_no_managed_file(name: str) -> None:
    assert run(name)["managed_file"] is None
