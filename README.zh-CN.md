[English](README.md) | 简体中文

# ClusterLens

ClusterLens 是一个面向 Linux GPU 节点的只读监控系统。节点上的轻量 Reporter 采集主机、GPU、块设备和存储健康信息，通过带认证的 HTTP 上报到中心。中心保存 SQLite 历史，提供网页、CSV 和只读 MCP 查询。

## 界面截图

以下截图来自构建后的演示界面和浏览器回归测试，数据为模拟数据。

![集群运行总览](docs/images/dashboard.png)

![节点详情](docs/images/node-inspector.png)

![存储历史](docs/images/storage-history.png)

![存储和 SMART 详情](docs/images/storage-inspector.png)

![移动端服务器列表](docs/images/mobile-servers.png)

![克制的石板灰配色](docs/images/palette-slate.png)

## 快速开始

需要 Linux、CPython 3.13、uv、just、Node.js 24 和 npm。

```bash
uv sync --frozen --group build
npm --prefix frontend ci
just deploy examples/deploy.json
```

打开 `http://127.0.0.1:8080`，使用 `config/deploy/private/viewer-token` 登录。MCP 令牌位于 `config/deploy/private/mcp-token`。只查看演示数据可以运行 `just demo`。

需要自动打开网页时，可以使用 `https://monitor.example.test/?token=<viewer-token>`。页面会先通过 viewer API 验证令牌，成功后立即从地址栏移除 `token` 参数。这个方式只适合受控环境，不要把带令牌的 URL 放进共享链接、书签同步、聊天记录或日志。

## 主要能力

- 节点认证支持 HMAC-SHA256 和 Bearer
- GPU 支持 NVIDIA-SMI、原生 NVML 和 DCGM exporter
- NVML 支持温度、利用率、显存、时钟、PCIe、ECC 和进程数量
- 存储支持文件系统容量、inode、块设备吞吐量、IOPS、延迟和忙碌率
- SMART 支持 `smartctl` 直读，也支持复用 smartd ATA 日志和 Linux NVMe hwmon 温度
- 网页支持节点状态、详情、历史趋势、CSV 导出、进程列表和八种配色
- 前端采用 Svelte 5 + Vite，组件、状态、语言目录和浏览器冒烟测试分层维护
- MCP 提供集群概况、节点指标和历史查询三个只读工具
- 发布包内置后端、前端资源、依赖 wheel 和独立 `agent.py`，部署节点无需安装应用依赖

## 运行结构

```text
Node Reporter ──认证 HTTP(S)──> Monitor Server ──> SQLite WAL
     │                              │
     └─ GPU / Linux / SMART          ├─ Web UI
                                    ├─ CSV
                                    └─ MCP
```

Reporter 只读取本机数据和自己的节点配置。中心不通过 SSH 轮询节点。SSH 仅用于部署，或者在中心无法直达外部节点时运行显式 relay。

## 组件和要求

| 组件 | 位置 | 要求 |
| --- | --- | --- |
| 中心服务 | `backend/src/monitor` | CPython 3.13，SQLite 3.25+ |
| 前端 | `frontend/src` | 构建使用 Node.js 24+ |
| 节点 Reporter | `node_reporter/python/reporter.py` | Linux，Python 3.6+，标准库 |
| 项目工具 | `project_tools` | Python 3.13 独立虚拟环境 |

生产发布目标为 Linux x86_64 和 glibc 2.17+。安装包不需要 Node.js、npm、uv 或源码目录。

## 常用命令

```bash
just setup                         # 准备开发环境
just test                          # 后端、Reporter、工具和前端测试
just check                         # 类型、格式和脚本检查
just build                         # 构建前端并装配 dist
just schemas                       # 导出 contracts 下的 JSON Schema
just deploy examples/deploy.json   # 校验、生成配置并启动本机服务
```

构建发布包时使用 `just build`。结果包括 `dist/server.tar.gz`、`dist/agent.py` 和 `dist/release.json`。部署器会校验发布清单和文件摘要。

## 文档导航

- [部署](docs/deployment.md)
- [配置](docs/configuration.md)
- [GPU 指标](docs/gpu-metrics.md)
- [存储指标](docs/storage.md)
- [MCP 接入](docs/mcp.md)
- [HTTP 协议](docs/protocols.md)
- [架构](docs/architecture.md)
- [集成和发布](docs/integration.md)
- [网页使用](docs/user-guide.md)
- [项目布局](docs/project-layout-plan.md)
- [契约文件](contracts/README.md)

## 安全边界

网页令牌、节点令牌和 MCP 令牌相互独立。节点上报可以使用 HMAC-SHA256，签名覆盖请求路径和完整 JSON 正文。HTTP 不提供机密性，跨主机网络应使用 HTTPS 或受控 SSH 隧道。MCP 默认关闭，启用后建议限制为回环来源。网页支持 `?token=` 快速登录，但 URL 令牌可能进入浏览器历史、代理日志和 Referer，因此不适合共享或长期保存。系统不安装 sudo、系统服务、驱动或 smartd，也不执行远程命令。
