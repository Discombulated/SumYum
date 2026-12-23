"""MCP-compatible tool server over stdio (JSON-RPC 2.0), from scratch.

Honest scope: this implements the subset of the Model Context Protocol
needed to expose our tools to an MCP client —
  * `initialize` (protocol-version echo + server info + tools capability)
  * `notifications/initialized` (accepted, no response)
  * `ping`
  * `tools/list`  (JSON-Schema input schemas, MCP shape)
  * `tools/call`  (result as MCP text content, isError flag)
It does NOT implement resources, prompts, sampling, roots, elicitation or
the streamable-HTTP transport, so it should be described as
"MCP-compatible (tools subset over stdio)", not fully MCP-compliant.

Run:  python -m sumyum.mcp_server [path-to-sqlite-db]
One JSON-RPC message per line on stdin/stdout, per the stdio transport.
"""

from __future__ import annotations

import json
import sys

from . import db, tools

SUPPORTED_PROTOCOL_VERSIONS = ["2025-03-26", "2024-11-05"]


class MCPServer:
    def __init__(self, conn):
        self.conn = conn

    def handle(self, message: dict) -> dict | None:
        """Handle one JSON-RPC message; returns response dict or None for
        notifications."""
        method = message.get("method", "")
        msg_id = message.get("id")
        params = message.get("params") or {}

        if method.startswith("notifications/"):
            return None
        if method == "initialize":
            requested = params.get("protocolVersion")
            version = requested if requested in SUPPORTED_PROTOCOL_VERSIONS \
                else SUPPORTED_PROTOCOL_VERSIONS[0]
            return self._result(msg_id, {
                "protocolVersion": version,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "sumyum-reservations",
                               "version": "1.0.0"},
            })
        if method == "ping":
            return self._result(msg_id, {})
        if method == "tools/list":
            return self._result(msg_id, {"tools": [
                {"name": t["name"], "description": t["description"],
                 "inputSchema": t["input_schema"]}
                for t in tools.TOOL_DEFINITIONS]})
        if method == "tools/call":
            name = params.get("name", "")
            arguments = params.get("arguments") or {}
            result = tools.dispatch(self.conn, name, arguments)
            return self._result(msg_id, {
                "content": [{"type": "text",
                             "text": json.dumps(result, ensure_ascii=False)}],
                "isError": "error" in result,
            })
        return {"jsonrpc": "2.0", "id": msg_id,
                "error": {"code": -32601,
                          "message": f"Method not found: {method}"}}

    @staticmethod
    def _result(msg_id, result) -> dict:
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def main(argv: list[str] | None = None) -> None:
    argv = argv if argv is not None else sys.argv[1:]
    conn = db.connect(argv[0] if argv else "sumyum.db")
    db.init_db(conn)
    server = MCPServer(conn)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            print(json.dumps({"jsonrpc": "2.0", "id": None,
                              "error": {"code": -32700,
                                        "message": "Parse error"}}),
                  flush=True)
            continue
        response = server.handle(message)
        if response is not None:
            print(json.dumps(response, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
