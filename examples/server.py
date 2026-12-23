"""A local stdio fixture. Run directly as a server or via demo.py."""

import json
import os
import sys

PID = os.getpid()


def trace(event):
    # demo.py supplies a temporary working directory. A normal stdio run writes no files.
    if sys.argv[1:] == ["--trace"]:
        with open("events.log", "a", encoding="ascii") as stream:
            print(event, PID, file=stream)


def main():
    trace("start")
    ready = False
    bound = False
    for line in sys.stdin:
        request = json.loads(line)
        method = request.get("method")
        if method == "notifications/initialized":
            ready = True
        if "id" not in request:
            continue
        reply = {"jsonrpc": "2.0", "id": request["id"]}
        if method == "initialize":
            reply["result"] = {
                "protocolVersion": "2025-11-25",
                "serverInfo": {"name": "synthetic-worker", "version": "1"},
                "capabilities": {"tools": {}},
            }
        elif method == "ping":
            reply["result"] = {}
        elif not ready:
            reply["error"] = {"code": -32600, "message": "Initialize first"}
        elif method == "tools/list":
            reply["result"] = {
                "tools": [
                    {"name": name, "inputSchema": {"type": "object", "properties": {}}}
                    for name in ("identity", "bind", "release")
                ]
            }
        elif method == "tools/call" and request["params"]["name"] in (
            "identity",
            "bind",
            "release",
        ):
            name = request["params"]["name"]
            if name != "identity":
                bound = name == "bind"
            state = {"pid": PID, "bound": bound}
            reply["result"] = {
                "content": [{"type": "text", "text": json.dumps(state)}],
                "structuredContent": state,
            }
        else:
            reply["error"] = {"code": -32601, "message": "Method not found"}
        print(json.dumps(reply), flush=True)
    trace("eof")


if __name__ == "__main__":
    main()
