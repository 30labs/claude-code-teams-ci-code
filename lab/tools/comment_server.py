"""A stand-in for the action's github_comment MCP server.

It offers the one tool tag mode gives Claude for talking to the
pull request, update_claude_comment, and appends each body it is
sent to the JSON Lines file named by COMMENT_LOG instead of
editing a GitHub comment. It speaks MCP over stdio, one JSON-RPC
message per line, with no dependency beyond the standard library.
"""

import json
import os
import sys

TOOL = {
    "name": "update_claude_comment",
    "description": (
        "Update the Claude comment with progress and results"
        " (automatically handles both issue and PR comments)"
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "body": {
                "type": "string",
                "description": "The updated comment content",
            }
        },
        "required": ["body"],
    },
}


def reply(msg_id: object, result: dict) -> None:
    out = {"jsonrpc": "2.0", "id": msg_id, "result": result}
    sys.stdout.write(json.dumps(out) + "\n")
    sys.stdout.flush()


def handle(msg: dict) -> None:
    method, msg_id = msg.get("method"), msg.get("id")
    if msg_id is None:
        return  # a notification, such as initialized
    if method == "initialize":
        reply(
            msg_id,
            {
                "protocolVersion": msg["params"][
                    "protocolVersion"
                ],
                "capabilities": {"tools": {}},
                "serverInfo": {
                    "name": "github_comment",
                    "version": "0.0.0",
                },
            },
        )
    elif method == "tools/list":
        reply(msg_id, {"tools": [TOOL]})
    elif method == "tools/call":
        body = msg["params"]["arguments"]["body"]
        with open(os.environ["COMMENT_LOG"], "a") as log:
            log.write(json.dumps({"body": body}) + "\n")
        text = json.dumps({"id": 2, "updated": True})
        reply(
            msg_id,
            {"content": [{"type": "text", "text": text}]},
        )
    else:
        error = {"code": -32601, "message": f"no {method}"}
        out = {"jsonrpc": "2.0", "id": msg_id, "error": error}
        sys.stdout.write(json.dumps(out) + "\n")
        sys.stdout.flush()


def main() -> None:
    for line in sys.stdin:
        if line.strip():
            handle(json.loads(line))


if __name__ == "__main__":
    main()
