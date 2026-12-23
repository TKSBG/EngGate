# EngGate

**让 MCP 工具随时可见，让 Windows 后端按需启动。** 第一次连接时，EngGate 启动后端并记录工具目录。下次连接命中缓存后，客户端可以直接列出工具，等到第一次实际调用才启动后端。

[English](README.md) · [下载 Windows x64 版](https://github.com/TKSBG/EngGate/releases/latest) · [配置和运行边界](docs/behavior.md) · [16 项回归测试](tests/regression.py)

![合成演示中，列出三个工具无需启动后端，绑定后保留原进程，释放并空闲后下次调用启动新进程。](docs/demo.svg)

## 先跑一次离线演示

解压[发行包](https://github.com/TKSBG/EngGate/releases/latest)，在解压目录打开 PowerShell，使用 Python 3.10 或更高版本运行下方命令。演示只用标准库，在临时目录创建真实的子进程。

```powershell
python examples/demo.py
```

看到 **0 new worker starts**，说明第二次列出工具时没有启动后端。第一次调用会绑定一个进程，演示把空闲时限设为 1 秒，等待 1.5 秒后检查进程号和绑定状态。释放绑定并空闲后，进程读到输入结束信号并退出。下一次调用会启动新的进程。

EngGate 本身只依赖 Windows x64。演示和测试使用 Python，实际接入的后端沿用原有的运行环境。

## 接入自己的 MCP

把客户端原先的程序和参数整体放在 `--` 后面，启动程序换成 `EngGate.exe`。下例在解压目录运行。桌面客户端建议使用绝对路径。

```powershell
.\EngGate.exe --idle 180 --catalog demo.enggate.json --watch examples/server.py --pin bind --release release -- python.exe -u examples/server.py
```

这条命令启动 stdio 服务，会等待客户端发来 JSON-RPC 消息。用[完整配置示例](docs/behavior.md#client-configuration)可以接入演示的三个工具。

| 参数 | 作用 |
| --- | --- |
| `--idle 180` | 默认空闲 180 秒后关闭后端的标准输入。填 `0` 可禁用空闲退出。 |
| `--catalog FILE.enggate.json` | 首次成功握手并取得完整、未分页的工具列表后自动写入。省略时每次连接都向后端获取目录。 |
| `--watch FILE` | 把脚本或配置文件的大小和修改时间纳入缓存校验，可重复。 |
| `--pin bind` | 调用指定工具时立即保护当前进程。请换成你实际使用的绑定工具名。 |
| `--release release` | 指定的释放工具成功返回后才解除保护。省略时，绑定后一直保护到客户端断开。 |

**有状态的 CAD 会话建议先用 `--idle 0`。** 确认哪个工具负责绑定文档后，再启用空闲回收。如果绑定和释放共用同一条工具命令，只指定 `--pin`，保持到断开。目录会明文保存后端提供的说明和工具定义。涉及敏感信息、动态工具或多账号权限时，请关闭磁盘缓存。

有请求尚未完成或回调尚未答复时，EngGate 会保留后端。工具调用断线后不会自动重放。写操作没有收到回执时，请先核对实际结果。绑定会话丢失后需要重新连接。后端忽略输入结束信号时，EngGate 会阻止本次会话启动替代进程。[了解运行边界](docs/behavior.md#session-rules)。

## 从源码编译和验证

使用支持 POSIX 线程的 MinGW-w64 GCC 和 Boost.JSON 头文件。本地验证环境为 GCC 13.2、Boost 1.82。`-BoostInclude` 指向包含 `boost/json/src.hpp` 的目录。

```powershell
.\build.ps1 -BoostInclude C:\deps\boost_1_82_0
python examples/demo.py
python tests/regression.py
```

输出文件为 `.build/EngGate.exe`。测试包含模拟写入后崩溃的场景，使用合成 stdio 服务，无需安装 CAD 或连接网络。

[Apache-2.0](LICENSE) · [依赖许可](third-party/README.md) · [工程图审查工具 DimSift](https://github.com/TKSBG/DimSift)
