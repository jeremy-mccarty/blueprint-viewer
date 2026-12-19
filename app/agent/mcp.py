"""Stdio MCP server: one tool per registry command. JSON-RPC 2.0, newline-delimited, stdlib only.

Headless (default): owns an offscreen window. Bridge (--connect): forwards to a running app's control channel.
Protocol goes to stdout only; diagnostics go to stderr.
"""
import json
import sys

from app.agent import client, registry

DEFAULT_PROTOCOL = "2025-06-18"


def tool_name(cmd_id) -> str:
    return cmd_id.replace(".", "_")


def tools() -> list:
    out = []
    for c in registry.describe():
        extra = " ".join(x for x in (f"Menu: {c['title']}." if c["title"] else "", f"Shortcut: {c['shortcut']}." if c["shortcut"] else "") if x)
        schema = dict(c["params"], additionalProperties=False)
        out.append({"name": tool_name(c["id"]), "description": f"{c['doc']} {extra}".strip(), "inputSchema": schema})
    return out


class Backend:
    """call(cmd_id, params) -> (ok, result | {"code", "message"})"""

    def __init__(self, connect=False, control_file=None):
        self.connect, self.control_file, self.win = connect, control_file, None

    def call(self, cmd_id, params):
        if self.connect:
            try:
                reply = client.call(cmd_id, params, conn=client.discover(self.control_file))
            except ConnectionError as exc:
                return False, {"code": "no_app", "message": str(exc)}
            return (True, reply["result"]) if reply["ok"] else (False, reply["error"])
        from app.agent import headless
        if self.win is None:
            self.win = headless.open_window()
        try:
            return True, headless.run(self.win, cmd_id, params)
        except registry.CommandError as exc:
            return False, {"code": exc.code, "message": exc.message}


def _tool_result(ok, result) -> dict:
    if not ok:
        return {"content": [{"type": "text", "text": json.dumps(result)}], "isError": True}
    result = dict(result)
    png = result.pop("png_base64", None)
    content = [{"type": "text", "text": json.dumps(result)}]
    if png:
        content.append({"type": "image", "data": png, "mimeType": "image/png"})
    return {"content": content, "isError": False}


def handle(req, backend):
    """-> response dict, or None for notifications."""
    rid, method, params = req.get("id"), req.get("method"), req.get("params") or {}
    if "id" not in req:
        return None  # notifications (e.g. notifications/initialized) get no reply

    def ok(result):
        return {"jsonrpc": "2.0", "id": rid, "result": result}
    if method == "initialize":
        return ok({"protocolVersion": params.get("protocolVersion") or DEFAULT_PROTOCOL, "capabilities": {"tools": {}},
                   "serverInfo": {"name": "blueprint-viewer", "version": "1"}})
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": tools()})
    if method == "tools/call":
        by_name = {tool_name(c["id"]): c["id"] for c in registry.describe()}
        name = params.get("name")
        if name not in by_name:
            return ok(_tool_result(False, {"code": "unknown_command", "message": f"unknown tool {name!r}"}))
        return ok(_tool_result(*backend.call(by_name[name], params.get("arguments") or {})))
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"method not found: {method}"}}


def serve(backend, stdin=None, stdout=None):
    stdin, stdout = stdin or sys.stdin, stdout or sys.stdout
    for line in stdin:
        if not line.strip():
            continue
        try:
            req = json.loads(line)
            if not isinstance(req, dict):
                raise ValueError("not an object")
        except ValueError:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
        else:
            resp = handle(req, backend)
        if resp is not None:
            stdout.write(json.dumps(resp) + "\n")
            stdout.flush()
