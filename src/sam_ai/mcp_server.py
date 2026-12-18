"""MCP stdio server + local brain HTTP server. Same safety gate as overlay:
risky actions are refused unless a human approval callback approves (none here,
so send/delete/pay/password actions never run through MCP/HTTP)."""
from __future__ import annotations
import json, os, sys
from http.server import BaseHTTPRequestHandler, HTTPServer

TOOLS = [{
    "name": "sam_run",
    "description": "Run a Sam AI screen task. mode: dry-run (default), drive, guide, background.",
    "inputSchema": {"type": "object", "properties": {
        "task": {"type": "string"},
        "mode": {"type": "string", "enum": ["dry-run", "drive", "guide", "background"]}},
        "required": ["task"]},
}]

def run_task(task: str, mode: str = "dry-run") -> dict:
    from .agent import build_agent
    from .config import Settings
    settings = Settings.from_env()
    provider = "gemini" if (settings.gemini_key_present or settings.groq_key_present) else "demo"
    agent = build_agent(provider, settings, approval_callback=lambda p, a: False)
    result = agent.run(task, mode=mode if mode in ("dry-run","drive","guide","background") else "dry-run")
    return {"success": result.success, "message": result.message,
            "steps": result.steps, "duration_ms": result.duration_ms}

def handle_mcp(message: dict) -> dict | None:
    method = message.get("method", "")
    mid = message.get("id")
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": mid, "result": {
            "protocolVersion": "2024-11-05",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "sam-ai", "version": "0.6"}}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = message.get("params", {})
        if params.get("name") != "sam_run":
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": "unknown tool"}}
        args = params.get("arguments", {})
        out = run_task(str(args.get("task", "")), str(args.get("mode", "dry-run")))
        return {"jsonrpc": "2.0", "id": mid, "result": {
            "content": [{"type": "text", "text": json.dumps(out)}], "isError": not out["success"]}}
    if mid is None:
        return None
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"unknown method {method}"}}

def serve_mcp() -> int:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            reply = handle_mcp(json.loads(line))
        except Exception as exc:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}}
        if reply is not None:
            sys.stdout.write(json.dumps(reply) + "\n"); sys.stdout.flush()
    return 0

def serve_brain(port: int = 8765) -> int:
    token = os.environ.get("SAM_AI_BRAIN_TOKEN", "")
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def do_POST(self):
            if self.path != "/run":
                self.send_response(404); self.end_headers(); return
            if token and self.headers.get("X-Sam-Token") != token:
                self.send_response(401); self.end_headers()
                self.wfile.write(b'{"error":"bad token"}'); return
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length) or b"{}")
            out = run_task(str(body.get("task", "")), str(body.get("mode", "dry-run")))
            data = json.dumps(out).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data))); self.end_headers()
            self.wfile.write(data)
    print(f"Sam AI brain server on http://127.0.0.1:{port}/run (token {'set' if token else 'not set'})")
    HTTPServer(("127.0.0.1", port), Handler).serve_forever()
    return 0
