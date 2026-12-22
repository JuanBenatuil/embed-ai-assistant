"""An ACP agent with one trick: it tries the terminal (refused), then calls `add_note` over MCP."""

import json
import os
import subprocess
import sys

if sys.argv[1] == "models":
    print("Available models:\ngemini-test\tGemini Test")
    sys.exit()

servers = {}


def send(**message):
    print(json.dumps({"jsonrpc": "2.0", **message}), flush=True)


def permission(server, tool):
    send(id="p", method="session/request_permission", params={
        "sessionId": "s1", "toolCall": {"rawInput": {"ServerName": server, "ToolName": tool}},
        "options": [{"optionId": "yes", "kind": "allow_once"}, {"optionId": "no", "kind": "reject_once"}]})
    return json.loads(sys.stdin.readline())["result"]["outcome"]["optionId"]


def say(text):
    send(method="session/update", params={"sessionId": "s1", "update": {
        "sessionUpdate": "agent_message_chunk", "content": {"type": "text", "text": text}}})


for line in sys.stdin:
    message = json.loads(line)
    method, params, result = message["method"], message["params"], {}

    if method == "session/resume":
        send(id=message["id"], error={"code": -32000, "message": "Session not found"})
        continue

    if method == "session/new":
        servers["s1"] = params["mcpServers"][0]
        result = {"sessionId": "s1"}
    elif method == "session/prompt":
        text = params["prompt"][0]["text"]

        if "Add tea" in text and "previous-conversation" in text:
            say("It remembers through the history.")
        else:
            say(f"terminal: {permission('builtin', 'run_command')}. ")
            server = servers["s1"]
            assert permission(server["name"], "add_note") == "yes"
            child = subprocess.Popen(
                [server["command"], *server["args"]], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                env={**os.environ, **{e["name"]: e["value"] for e in server["env"]}})
            child.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
                "name": "add_note", "arguments": {"text": "Tea"}}}) + "\n")
            child.stdin.flush()
            say(json.loads(child.stdout.readline())["result"]["content"][0]["text"])
            child.kill()

        result = {"stopReason": "end_turn"}

    send(id=message["id"], result=result)
