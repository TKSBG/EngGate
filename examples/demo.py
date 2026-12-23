"""Show real process starts, one protected session and graceful idle EOF."""

import json
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GATE = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "EngGate.exe"
if not GATE.exists() and len(sys.argv) == 1:
    GATE = ROOT / ".build" / "EngGate.exe"
SERVER = ROOT / "examples" / "server.py"


@contextmanager
def connect(directory):
    args = [
        str(GATE),
        "--idle",
        "1",
        "--catalog",
        "demo.enggate.json",
        "--watch",
        str(SERVER),
        "--pin",
        "bind",
        "--release",
        "release",
        "--",
        sys.executable,
        "-I",
        "-u",
        str(SERVER),
        "--trace",
    ]
    process = subprocess.Popen(
        args,
        cwd=directory,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    sequence = 0

    def send(method, **params):
        nonlocal sequence
        packet = {"jsonrpc": "2.0", "method": method, "params": params}
        if not method.startswith("notifications/"):
            sequence += 1
            packet["id"] = sequence
        print(json.dumps(packet), file=process.stdin, flush=True)
        if "id" in packet:
            reply = json.loads(process.stdout.readline())
            assert reply["id"] == sequence and "result" in reply, reply
            return reply["result"]

    try:
        send(
            "initialize",
            protocolVersion="2025-11-25",
            capabilities={},
            clientInfo={"name": "demo", "version": "1"},
        )
        send("notifications/initialized")
        tools = send("tools/list")["tools"]
        assert [item["name"] for item in tools] == ["identity", "bind", "release"]
        yield lambda name: send("tools/call", name=name, arguments={})[
            "structuredContent"
        ]
    finally:
        process.stdin.close()
        assert process.wait(timeout=10) == 0
        process.stdout.close()


def demo(directory):
    def events():
        return (directory / "events.log").read_text(encoding="ascii").splitlines()

    with connect(directory):
        print("01  Learn     | Captured 3 tools from a real stdio worker")
    first = events()
    assert len(first) == 2 and first[1].startswith("eof ")
    with connect(directory) as tool:
        assert events() == first
        print("02  Discover  | 3 cached tools, 0 new worker starts")
        bound = tool("bind")
        assert bound["bound"]
        print(f"03  Bind      | First call started PID {bound['pid']}")
        time.sleep(1.5)
        assert tool("identity") == bound
        print("04  Protect   | Same PID after the 1 s idle timeout")
        assert not tool("release")["bound"]
        deadline = time.monotonic() + 8
        while len(events()) < 4 and time.monotonic() < deadline:
            time.sleep(0.1)
        assert events()[3] == f"eof {bound['pid']}"
        print("05  Release   | Worker observed EOF and exited on its own")
        next_worker = tool("identity")
        assert len(events()) == 5
        print(f"06  Resume    | Started a fresh worker, PID {next_worker['pid']}")
    assert len(events()) == 6
    print("PASS  All three worker lifetimes accounted for.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="EngGate demo ") as work:
        demo(Path(work))
