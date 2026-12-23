import concurrent.futures as cf
import json
import os
import queue
import subprocess as sp
import sys
import tempfile
import threading
import time
from pathlib import Path

SELF = Path(__file__).resolve()
EXE = (
    Path(sys.argv[1]).resolve()
    if len(sys.argv) > 1
    else SELF.parents[1] / "EngGate.exe"
)


if len(sys.argv) == 1 and not EXE.exists():
    EXE = SELF.parents[1] / ".build" / "EngGate.exe"


def rpc(**kw):
    return dict(jsonrpc="2.0", **kw)


def backend():
    assert sys.argv[2:] == ['space \\" quote "', "", "tail\\", "模拟"]
    journal = Path("journal.jsonl")

    def log(evt):
        with journal.open("a", encoding="utf8") as f:
            f.write(json.dumps([evt, os.getpid()]) + "\n")

    def emit(**kwargs):
        print(json.dumps(rpc(**kwargs)), flush=True)

    def reply(rid, data):
        emit(id=rid, result={"structuredContent": data, "content": []})

    pid = os.getpid()
    log("start")
    ready = False
    pinned = False
    pending = None
    for line in sys.stdin:
        packet = json.loads(line)
        method = packet.get("method")
        rid = packet.get("id")
        params = packet.get("params", {})
        if method == "initialize":
            emit(
                id=rid,
                result={
                    "serverInfo": {
                        "name": "fake",
                        "version": os.getenv("TEST_VERSION", "1"),
                    },
                    "capabilities": {"tools": {}},
                    "protocolVersion": "2025-11-25",
                },
            )
        elif method == "notifications/initialized":
            ready = True
        elif not ready:
            raise RuntimeError("missing init")
        elif method == "tools/list":
            assert ready
            result = {"tools": [{"name": "read", "inputSchema": {"type": "object"}}]}
            if os.getenv("TEST_PAGE"):
                result["nextCursor"] = "p2"
            emit(id=rid, result=result)
        elif method == "ping":
            emit(id=rid, result={})
        elif method == "notifications/mock_echo":
            emit(method="notifications/mock_ack", params=params)
        elif not method and rid == "cb":
            assert packet["result"] == {"accepted": True}
            log("cb-returned")
            emit(method="notifications/progress", params={"progress": 2})
            if pending is not None:
                reply(pending, {"pid": pid})
                pending = None
        elif method == "tools/call":
            tool = params["name"]
            args = params["arguments"]
            log(tool)
            if tool == "changed":
                emit(method="notifications/tools/list_changed")
            if tool == "task":
                emit(id=rid, result={"task": {"taskId": "a"}})
                continue
            if tool == "long":
                time.sleep(2.1)
            if tool in ("callback", "detached"):
                emit(method="notifications/progress", params={"progress": 1})
                emit(id="cb", method="sim/request", params={"pid": pid})
                if tool == "callback":
                    pending = rid
                    continue
            if tool == "sim_write":
                log("written")
                os._exit(42)
            if tool in ("bind", "release"):
                if args.get("malformed"):
                    emit(id=rid, result={})
                    continue
                if args.get("fail"):
                    emit(
                        id=rid,
                        result={
                            "isError": True,
                            "structuredContent": {"target_mode": "legacy"},
                        },
                    )
                    continue
                pinned = tool == "bind"
            reply(rid, {"pid": pid, "target_mode": "manual" if pinned else "legacy"})
    log("eof")
    if os.getenv("TEST_LINGER"):
        time.sleep(5.8)


class Test:
    def __init__(self, folder, use_cache=True, **options):
        env = dict(os.environ, **options)
        self.journal = folder / "journal.jsonl"
        self.p = sp.Popen(
            [
                str(EXE),
                "--idle",
                "1",
                "--pin",
                "bind",
                "--release",
                "release",
                "--watch",
                "stamp",
                *(["--catalog", "tools.enggate.json"] if use_cache else []),
                "--",
                sys.executable,
                "-I",
                "-B",
                "-u",
                str(SELF),
                "backend",
                'space \\" quote "',
                "",
                "tail\\",
                "模拟",
            ],
            cwd=folder,
            env=env,
            stdin=sp.PIPE,
            stdout=sp.PIPE,
            creationflags=sp.CREATE_NO_WINDOW,
        )
        self.q = queue.Queue()

        def reader():
            for line in self.p.stdout:
                self.q.put(json.loads(line))
            self.q.put(None)

        threading.Thread(target=reader, daemon=True).start()
        self.n = 0

    def log(self):
        if not self.journal.exists():
            return []
        return [
            json.loads(line)
            for line in self.journal.read_text(encoding="utf8").splitlines()
        ]

    def events(self):
        return [event for event, pid in self.log()]

    def send(self, **kw):
        self.p.stdin.write(json.dumps(rpc(**kw)).encode() + b"\n")
        self.p.stdin.flush()

    def recv(self):
        result = self.q.get(timeout=7)
        assert result is not None, ("unexpected EOF", self.p.poll())
        return result

    def request(self, method, **params):
        self.n += 1
        self.send(id=self.n, method=method, params=params)
        r = self.recv()
        assert r.get("id") == self.n, r
        return r

    def tool(self, tool, **args):
        return self.request("tools/call", name=tool, arguments=args)

    def run(self, case, expected_start=False):
        try:
            assert "result" in self.request(
                "initialize", protocolVersion="2025-11-25", capabilities={}
            )
            self.send(method="notifications/initialized")
            assert "result" in self.request("tools/list")
            self.ping()
            assert self.events() == (["start"] if expected_start else []), self.log()
            case(self)
        finally:
            self.p.stdin.close()
            code = self.p.wait(timeout=9)
            assert code == 0, code
            assert self.events().count("start") == self.events().count(
                "eof"
            ) + self.events().count("written"), self.log()
        return self.log()

    def ping(self):
        assert self.request("ping").get("result") == {}

    def idle(self):
        time.sleep(1.75)
        assert self.events()[-1] == "eof", self.log()


def long_request(t):
    start = time.monotonic()
    assert t.tool("long")["result"]["structuredContent"]["pid"] > 0
    assert time.monotonic() - start >= 2
    assert t.events() == ["start", "long"]
    for _ in range(6):
        time.sleep(0.32)
        t.ping()
    assert t.events() == ["start", "long", "eof"], t.log()
    assert t.tool("again")["result"]["structuredContent"]["pid"] > 0
    assert t.events().count("start") == 2


def callback(t, tool="callback"):
    t.send(id=101, method="tools/call", params={"name": tool, "arguments": {}})
    assert t.recv() == rpc(method="notifications/progress", params={"progress": 1})
    cb = t.recv()
    assert cb["id"] == "cb" and cb["method"] == "sim/request"
    if tool == "detached":
        assert t.recv()["id"] == 101
    time.sleep(1.5)
    assert "eof" not in t.events()
    t.send(method="notifications/mock_echo", params={"token": "echo"})
    assert t.recv() == rpc(method="notifications/mock_ack", params={"token": "echo"})
    t.send(id="cb", result={"accepted": True})
    assert t.recv() == rpc(method="notifications/progress", params={"progress": 2})
    if tool == "callback":
        assert t.recv()["id"] == 101
    t.idle()
    assert t.events().count("cb-returned") == 1


def pin(t):
    data = t.tool("bind", pid=123)["result"]["structuredContent"]
    assert data["target_mode"] == "manual"
    time.sleep(1.6)
    assert t.tool("read")["result"]["structuredContent"] == data
    assert t.tool("release", fail=True)["result"]["isError"]
    time.sleep(1.6)
    assert t.tool("read")["result"]["structuredContent"] == data
    assert t.tool("release")["result"]["structuredContent"]["target_mode"] == "legacy"
    t.idle()
    assert t.events().count("start") == 1


def drop(t, pinned=False):
    if pinned:
        t.tool("bind", pid=123)
    assert t.tool("sim_write")["error"]["code"] == -32603
    if not pinned:
        t.ping()
    time.sleep(0.5)
    assert t.events().count("start") == 1
    result = t.tool("read")
    if pinned:
        assert result["error"]["code"] == -32603 and t.events().count("start") == 1
    else:
        assert "result" in result and t.events().count("start") == 2
    assert t.events().count("written") == 1


def task(t):
    assert t.tool("task")["result"]["task"]
    time.sleep(1.65)
    assert t.events() == ["start", "task"]


def changed(t):
    t.send(id=50, method="tools/call", params={"name": "changed", "arguments": {}})
    assert t.recv()["method"] == "notifications/tools/list_changed"
    assert t.recv()["id"] == 50
    time.sleep(1.65)
    assert t.events() == ["start", "changed"]


def pipeline(t):
    for i in range(5):
        t.send(
            id=f"id-{i}", method="tools/call", params={"name": "read", "arguments": {}}
        )
    for i in range(5):
        assert t.recv()["id"] == f"id-{i}"
    assert t.events().count("read") == 5


def linger(t):
    assert "result" in t.tool("read")
    time.sleep(6.3)
    assert t.tool("read")["error"]["code"] == -32603
    assert t.events() == ["start", "read", "eof"]
    time.sleep(1.0)


def mismatch(t):
    assert t.tool("sim_write")["error"]["code"] == -32603
    assert "written" not in t.events()


def changed_while_idle(t):
    (t.journal.parent / "stamp").write_text("updated while asleep")
    assert t.tool("sim_write")["error"]["code"] == -32603
    assert t.events() == []


def paginated(t):
    time.sleep(1.5)
    assert t.events() == ["start"]


def malformed(t):
    assert "result" in t.tool("bind")
    assert t.tool("release", malformed=True)["result"] == {}
    time.sleep(1.5)
    assert t.events() == ["start", "bind", "release"]


def no_cache(t):
    t.idle()
    assert "result" in t.tool("read")
    assert t.events().count("start") == 2


def watch(t):
    assert t.events() == ["start"]


def check(case):
    with tempfile.TemporaryDirectory(prefix="EngGate demo ") as directory:
        folder = Path(directory)
        stamp = folder / "stamp"
        stamp.write_text("1")
        Test(folder).run(lambda t: None, expected_start=True)
        catalog = folder / "tools.enggate.json"
        assert catalog.exists()
        assert "模拟" not in catalog.read_text(encoding="utf8")
        (folder / "journal.jsonl").unlink()
        if case in (watch, paginated):
            stamp.write_text("new")
        env = {}
        if case is linger:
            env["TEST_LINGER"] = "1"
        if case is mismatch:
            env["TEST_VERSION"] = "2"
        if case is paginated:
            env["TEST_PAGE"] = "1"
        Test(folder, use_cache=case is not no_cache, **env).run(
            case, expected_start=case in (watch, paginated, no_cache)
        )
        if case in (changed, mismatch, changed_while_idle, paginated):
            assert json.loads(catalog.read_text(encoding="utf8")) == {
                "format": "enggate-1"
            }


def main():
    cases = {
        "active call + idle ping": long_request,
        "callback": callback,
        "detached callback": lambda t: callback(t, "detached"),
        "pin + failed release": pin,
        "drop after write": drop,
        "pinned drop": lambda t: drop(t, True),
        "task": task,
        "catalog invalidation": changed,
        "pipeline": pipeline,
        "watched input": watch,
        "handshake mismatch": mismatch,
        "delayed EOF": linger,
        "watch during idle": changed_while_idle,
        "cursor retention": paginated,
        "malformed release": malformed,
        "without disk catalog": no_cache,
    }
    with cf.ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(check, c): k for k, c in cases.items()}
        for f in cf.as_completed(futures):
            f.result()
            print("PASS", futures[f], flush=True)
    print(len(cases), "scenarios passed")


if __name__ == "__main__":
    if sys.argv[1:2] == ["backend"]:
        backend()
    else:
        main()
