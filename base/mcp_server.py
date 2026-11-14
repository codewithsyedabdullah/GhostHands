"""Local stdio JSON-RPC 2.0 MCP server (port of GhostHands app/mcp-server.js).

Exposes GhostHands desktop actions as MCP tools with per-call approval gating.
Run via: `python main.py --mcp`
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from typing import Any

from ai.gemini_live import DESKTOP_TOOL_DECLARATIONS, execute_tool_call
from ai.orchestrator import AgentOrchestrator
from settings_store import UserSettings

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "ghosthands", "version": "1.0.0"}


def _mcp_tool_list() -> list[dict[str, Any]]:
    tools: list[dict[str, Any]] = []
    for decl in DESKTOP_TOOL_DECLARATIONS:
        schema = json.loads(json.dumps(decl.get("parameters") or {"type": "OBJECT", "properties": {}}))
        # Normalize JSON Schema types to lowercase for MCP clients
        schema["type"] = str(schema.get("type", "object")).lower()
        for prop in (schema.get("properties") or {}).values():
            if isinstance(prop, dict) and "type" in prop:
                prop["type"] = str(prop["type"]).lower()
        tools.append({
            "name": decl["name"],
            "description": decl.get("description", ""),
            "inputSchema": schema,
        })
    return tools


def handle_mcp_request(
    request: dict[str, Any],
    orchestrator: AgentOrchestrator,
    on_confirm: Callable[[str], bool] | None = None,
) -> dict[str, Any] | None:
    """Handle one JSON-RPC 2.0 MCP request; return None for notifications."""
    req_id = request.get("id")
    method = str(request.get("method") or "")
    params = request.get("params") if isinstance(request.get("params"), dict) else {}

    if method == "notifications/initialized":
        return None

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            },
        }

    if method == "tools/list":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {"tools": _mcp_tool_list()},
        }

    if method == "tools/call":
        name = str(params.get("name") or "")
        args = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        res = execute_tool_call(
            name=name,
            args=args,
            orchestrator=orchestrator,
            confirmations=bool(getattr(orchestrator.settings, "confirmations", True)),
            on_confirm=on_confirm,
        )
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "content": [{"type": "text", "text": json.dumps(res)}],
                "isError": not bool(res.get("ok")),
            },
        }

    if req_id is None:
        return None
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def serve_stdio(settings: UserSettings) -> int:
    """Run the MCP server loop over stdin/stdout (one JSON-RPC message per line)."""
    orch = AgentOrchestrator(settings)
    for line in sys.stdin:
        raw = line.strip()
        if not raw:
            continue
        try:
            req = json.loads(raw)
        except json.JSONDecodeError as exc:
            err = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}}
            sys.stdout.write(json.dumps(err) + "\n")
            sys.stdout.flush()
            continue
        resp = handle_mcp_request(req, orch)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
    return 0
