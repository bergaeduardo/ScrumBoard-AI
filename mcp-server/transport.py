"""Minimal JSON-RPC stdio transport for MCP initialize handshake."""
import json
import sys


def _make_response(request_id, result):
    return json.dumps({"jsonrpc": "2.0", "id": request_id, "result": result})


def handle_stdio() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue

        method = req.get("method")
        req_id = req.get("id")

        if method == "initialize":
            result = {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "ScrumBoard-AI", "version": "0.1.0"},
            }
            sys.stdout.write(_make_response(req_id, result) + "\n")
            sys.stdout.flush()
        else:
            error = {"code": -32601, "message": f"Method not found: {method}"}
            resp = json.dumps({"jsonrpc": "2.0", "id": req_id, "error": error})
            sys.stdout.write(resp + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    handle_stdio()
