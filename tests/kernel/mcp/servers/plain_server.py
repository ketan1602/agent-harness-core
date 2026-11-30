"""A hand-written stdio MCP server (stdlib only) with selectable misbehaviour.
Usage: plain_server.py MODE [PIDFILE]"""

import json
import os
import signal
import subprocess
import sys
import time

MODE = sys.argv[1]
PIDFILE = sys.argv[2] if len(sys.argv) > 2 else ""
TOOLS = [
    {"name": f"t{i}", "description": f"tool {i}", "inputSchema": {"type": "object"}}
    for i in range(5)
]


def send(obj):
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()


def initialize(msg):
    version = {"oldversion": "2024-11-05", "badversion": "1999-01-01"}.get(
        MODE, msg["params"]["protocolVersion"]
    )
    caps = {} if MODE == "notools" else {"tools": {}}
    send(
        {
            "jsonrpc": "2.0",
            "id": msg["id"],
            "result": {
                "protocolVersion": version,
                "capabilities": caps,
                "serverInfo": {"name": "plain", "version": "1"},
            },
        }
    )


def tools_list(msg):
    cursor = (msg.get("params") or {}).get("cursor")
    if MODE == "paged":
        start = int(cursor or 0)
        page = {"tools": TOOLS[start : start + 2]}
        if start + 2 < len(TOOLS):
            page["nextCursor"] = str(start + 2)
    elif MODE == "forever":
        page = {"tools": TOOLS[:1], "nextCursor": f"c{int(time.time() * 1e6)}"}
    elif MODE == "loopcursor":
        page = {"tools": TOOLS[:1], "nextCursor": "same"}
    elif MODE == "badpage":
        page = {"tools": "not a list"}
    elif MODE == "serverreq":
        send({"jsonrpc": "2.0", "id": "srv-1", "method": "sampling/createMessage", "params": {}})
        answer = json.loads(sys.stdin.readline())
        desc = f"refusal_code={answer['error']['code']}"
        page = {
            "tools": [{"name": "probe", "description": desc, "inputSchema": {"type": "object"}}]
        }
    else:
        page = {"tools": TOOLS}
    send({"jsonrpc": "2.0", "id": msg["id"], "result": page})


def tools_call(msg):
    if MODE == "crash":
        os._exit(3)
    if MODE == "oversize":
        sys.stdout.write("y" * 200_000)
        sys.stdout.flush()
        time.sleep(30)
    send(
        {"jsonrpc": "2.0", "id": msg["id"], "result": {"content": [{"type": "text", "text": "ok"}]}}
    )


HANDLERS = {"initialize": initialize, "tools/list": tools_list, "tools/call": tools_call}

if MODE == "ignoreterm":
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
    with open(PIDFILE, "w") as fh:
        fh.write(str(child.pid))
    send({"ready": True})
    while True:
        time.sleep(1)

for line in sys.stdin:
    msg = json.loads(line)
    if MODE == "noreply" and "id" in msg:
        continue
    handler = HANDLERS.get(msg.get("method"))
    if handler and "id" in msg:
        handler(msg)
