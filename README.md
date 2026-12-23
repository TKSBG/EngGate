# EngGate

**Keep MCP tools discoverable while their Windows workers sleep.** Wrap one local stdio server with a single executable. The first session learns its tools. Later sessions can browse the same catalog without starting the worker.

[简体中文](README.zh-CN.md) · [Download for Windows x64](https://github.com/TKSBG/EngGate/releases/latest) · [How it works](docs/behavior.md) · [16 lifecycle tests](tests/regression.py)

![A synthetic run discovers three cached tools, starts on bind, keeps the same worker past the idle limit and starts a fresh one after release.](docs/demo.svg)

## Try it in one command

Extract the [release ZIP](https://github.com/TKSBG/EngGate/releases/latest). Run this from the extracted folder with Python 3.10+ installed. The demo uses the standard library, a temporary directory and real child processes.

```powershell
python examples/demo.py
```

Watch for **0 new worker starts** during discovery. The first call binds a worker. After 1.5 seconds with a 1-second idle limit, the demo checks that the same PID still holds its state. Releasing the binding lets the worker read EOF. The next call starts another worker.

EngGate itself needs only Windows x64. Python runs the included demo and tests. Your own backend keeps its original dependencies.

## Wrap a server

In your MCP client, set the command to `EngGate.exe`. Put the original executable and arguments after `--`. This example assumes the extracted directory is the working directory. Use absolute paths in a desktop client.

```powershell
.\EngGate.exe --idle 180 --catalog demo.enggate.json --watch examples/server.py --pin bind --release release -- python.exe -u examples/server.py
```

This starts a stdio endpoint. It waits for JSON-RPC on stdin. See [a complete client configuration](docs/behavior.md#client-configuration) to try the three synthetic tools.

| Option | Behavior |
| --- | --- |
| `--idle 180` | Close worker stdin after 180 idle seconds. Use `0` to keep the worker for the session. |
| `--catalog FILE.enggate.json` | Save discovery results locally after a successful handshake and a complete, unpaginated `tools/list`. Omit for live discovery at every connection. |
| `--watch FILE` | Add a script or config file to cache invalidation. Repeat for more files. |
| `--pin bind` | Protect the worker as soon as this tool is called. Use your backend's actual tool name. |
| `--release release` | Drop that protection only on a successful release result. Omit to stay pinned until disconnect. |

**Start conservatively.** For a CAD session with hidden state, use `--idle 0` until you know which tool binds the document. Keep the disk catalog off for dynamic tools, sensitive metadata or account-dependent schemas. The catalog contains server-provided text in plain JSON.

EngGate waits for outstanding requests and callbacks. It never retries a tool call. If a write loses its reply, inspect the application before repeating it. A lost pinned session requires a new connection. An idle worker that ignores EOF blocks replacement in this session. [Read the boundaries](docs/behavior.md#session-rules).

## Build and verify

Use MinGW-w64 GCC with POSIX threads and Boost.JSON headers. The local build used GCC 13.2 and Boost 1.82. Point `-BoostInclude` to the directory containing `boost/json/src.hpp`.

```powershell
.\build.ps1 -BoostInclude C:\deps\boost_1_82_0
python examples/demo.py
python tests/regression.py
```

The executable lands in `.build/EngGate.exe`. The tests use a synthetic stdio server, including a simulated write followed by a crash. They require no CAD software or network connection.

[Apache-2.0](LICENSE) · [Dependency notices](third-party/README.md) · [DimSift for CAD drawing review](https://github.com/TKSBG/DimSift)
