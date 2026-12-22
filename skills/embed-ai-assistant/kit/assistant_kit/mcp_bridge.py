"""
The app's tools as an MCP server over stdio, for AIs that take tools no other way.

It has no logic: it lists and calls what `ASSISTANT_BRIDGE_URL` (the running app)
offers. Standard library only, so any Python can run it as a plain file. stdout is
the protocol: nothing else may print there.
"""

import json
import os
import sys
import threading
import urllib.request

URL = os.environ.get("ASSISTANT_BRIDGE_URL", "")
_lock = threading.Lock()
# The app is on this computer: never through a proxy.
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _app(body=None):
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(URL, data, {"Content-Type": "application/json"})

    with _opener.open(request) as response:  # no timeout: the user may take their time to answer
        return json.load(response)


def _handle(method, params):
    if method == "initialize":
        return {"protocolVersion": params.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}},
                "serverInfo": {"name": "app-assistant", "version": "1.0"}}

    if method == "tools/list":
        return {"tools": [{"name": t["name"], "description": t["description"], "inputSchema": t["schema"]}
                          for t in _app()]}

    if method == "tools/call":
        try:
            result = _app({"name": params["name"], "arguments": params.get("arguments") or {}})
        except OSError as error:
            result = {"text": f"The app did not answer ({error}).", "error": True}

        return {"content": [{"type": "text", "text": result["text"]}], "isError": result["error"]}

    if method == "ping":
        return {}

    raise NotImplementedError(method)


def _answer(message):
    reply = {"jsonrpc": "2.0", "id": message["id"]}

    try:
        reply["result"] = _handle(message["method"], message.get("params") or {})
    except NotImplementedError:
        reply["error"] = {"code": -32601, "message": "Method not found"}
    except Exception as error:
        reply["error"] = {"code": -32603, "message": str(error)}

    with _lock:
        sys.stdout.buffer.write(json.dumps(reply).encode() + b"\n")
        sys.stdout.buffer.flush()


def main():
    for line in sys.stdin.buffer:
        try:
            message = json.loads(line)
        except ValueError:
            continue

        if "id" in message and "method" in message:  # a thread each: a question must not block the rest
            threading.Thread(target=_answer, args=(message,), daemon=True).start()


if __name__ == "__main__":
    main()
