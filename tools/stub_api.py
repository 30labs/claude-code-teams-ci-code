"""A stand-in for the Messages API that records what it is sent.

Usage:
    python3 tools/stub_api.py <port> <log file>

Each POST is appended to the log as one JSON line: the path, the
credential headers, and the model the request named. Every request
gets the same short reply, streamed or not as it asked, so a
headless session finishes without a real key or any spend.

When STUB_SLEEP is set and the request carries a tool definition
named Bash, the reply is a single Bash call instead, `sleep` for that
many seconds, until the conversation holds STUB_ROUNDS tool results
(default 1). One session then makes several requests far apart. Each
log line carries the time it arrived, in seconds since the epoch.
"""

import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LOG = sys.argv[2] if len(sys.argv) > 2 else "/dev/null"
SLEEP = int(os.environ.get("STUB_SLEEP", "0"))
ROUNDS = int(os.environ.get("STUB_ROUNDS", "1"))
HEADERS = ("x-api-key", "authorization", "anthropic-version")


def wants_tool(body: dict) -> bool:
    if not SLEEP:
        return False
    tools = [t.get("name") for t in body.get("tools") or []]
    if "Bash" not in tools:
        return False
    results = 0
    for message in body.get("messages", []):
        content = message.get("content")
        if isinstance(content, list):
            results += sum(
                isinstance(c, dict) and c.get("type") == "tool_result"
                for c in content
            )
    return results < ROUNDS


def blocks(body: dict) -> list[dict]:
    if wants_tool(body):
        return [
            {
                "type": "tool_use",
                "id": f"toolu_lab_{time.time_ns()}",
                "name": "Bash",
                "input": {"command": f"sleep {SLEEP}"},
            }
        ]
    return [{"type": "text", "text": "stub reply"}]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args: object) -> None:
        pass

    def do_GET(self) -> None:
        self.send_response(404)
        self.end_headers()

    def do_HEAD(self) -> None:
        self.send_response(200)
        self.end_headers()

    def do_POST(self) -> None:
        size = int(self.headers.get("content-length") or 0)
        raw = self.rfile.read(size)
        try:
            body = json.loads(raw or b"{}")
        except json.JSONDecodeError:
            body = {}
        entry = {
            "time": time.time(),
            "path": self.path.split("?")[0],
            "model": body.get("model"),
            **{h: self.headers.get(h) for h in HEADERS},
        }
        with open(LOG, "a") as log:
            log.write(json.dumps(entry) + "\n")
        if not self.path.startswith("/v1/messages"):
            self.send_response(404)
            self.end_headers()
            return
        if self.path.startswith("/v1/messages/count_tokens"):
            self.reply({"input_tokens": 10})
            return
        content = blocks(body)
        stop = "tool_use" if content[0]["type"] == "tool_use" else (
            "end_turn"
        )
        message = {
            "id": "msg_lab",
            "type": "message",
            "role": "assistant",
            "model": body.get("model"),
            "content": content,
            "stop_reason": stop,
            "stop_sequence": None,
            "usage": {"input_tokens": 10, "output_tokens": 2},
        }
        if body.get("stream"):
            self.stream(message)
        else:
            self.reply(message)

    def reply(self, payload: dict) -> None:
        data = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def stream(self, message: dict) -> None:
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.end_headers()
        start = {**message, "content": [], "stop_reason": None}
        events = [("message_start", {"message": start})]
        for i, block in enumerate(message["content"]):
            if block["type"] == "text":
                empty = {"type": "text", "text": ""}
                delta = {"type": "text_delta", "text": block["text"]}
            else:
                empty = {**block, "input": {}}
                delta = {
                    "type": "input_json_delta",
                    "partial_json": json.dumps(block["input"]),
                }
            events += [
                (
                    "content_block_start",
                    {"index": i, "content_block": empty},
                ),
                ("content_block_delta", {"index": i, "delta": delta}),
                ("content_block_stop", {"index": i}),
            ]
        events += [
            (
                "message_delta",
                {
                    "delta": {
                        "stop_reason": message["stop_reason"],
                        "stop_sequence": None,
                    },
                    "usage": {"output_tokens": 2},
                },
            ),
            ("message_stop", {}),
        ]
        for name, data in events:
            payload = json.dumps({"type": name, **data})
            self.wfile.write(
                f"event: {name}\ndata: {payload}\n\n".encode()
            )
            self.wfile.flush()


def main() -> None:
    port = int(sys.argv[1])
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
