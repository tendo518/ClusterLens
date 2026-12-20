# ClusterLens

[English](README.md) | [简体中文](README.zh-CN.md)

ClusterLens is a read-only monitoring system for Linux GPU nodes. A lightweight Node Reporter collects host, GPU, block-device, filesystem, and storage-health data. It sends authenticated reports to a central server, which stores SQLite history and exposes a web UI, CSV exports, and read-only MCP tools.

## Screenshots

The following images come from the built demo UI and the browser regression suite.

![Cluster overview dashboard](docs/images/dashboard.png)

*Cluster overview with health cards, resource trends, and node inventory.*

![Node inspector](docs/images/node-inspector.png)

*Node inspector with system metrics, NVML details, and GPU processes.*

![Storage history](docs/images/storage-history.png)

*Disk read and write history with IOPS, throughput, and temperature summaries.*

![Storage and SMART details](docs/images/storage-inspector.png)

*Filesystem, block-device I/O, and SMART health details in one inspector.*

![Mobile node inventory](docs/images/mobile-servers.png)

*Responsive node inventory on a narrow viewport.*

![Restrained slate palette](docs/images/palette-slate.png)

*The low-saturation slate palette for longer monitoring sessions.*

## Quick start

Requirements are Linux, CPython 3.13, uv, just, Node.js 24, and npm.

```bash
uv sync --frozen --group build
npm --prefix frontend ci
just deploy examples/deploy.json
```

Open `http://127.0.0.1:8080` and sign in with `config/deploy/private/viewer-token`. The MCP token is stored in `config/deploy/private/mcp-token`. Use `just demo` when you only need synthetic data.

For a controlled browser launch, a viewer token can be supplied as a URL parameter.

```text
https://monitor.example.test/?token=<viewer-token>
```

The page validates the token through the viewer API and removes the `token` parameter from the visible address after successful login. Treat this URL as a credential and never put it in shared links, synchronized bookmarks, chat messages, or logs.

## Highlights

- HMAC-SHA256 and Bearer authentication for node reports
- NVIDIA-SMI, native NVML, and DCGM exporter GPU sources
- NVML temperature, utilization, memory, clocks, PCIe, ECC, and process metrics
- Filesystem capacity, inode usage, block-device throughput, IOPS, latency, and busy time
- SMART data from `smartctl`, smartd ATA logs, and Linux NVMe hwmon temperatures
- Web dashboards, node inspectors, history charts, CSV exports, process views, and eight appearance palettes
- Svelte 5 + Vite frontend with typed components, English/Simplified Chinese catalogs, and staged browser smoke coverage
- Three read-only MCP tools for cluster overview, node metrics, and history
- Release bundles with the backend, frontend assets, offline wheels, and standalone `agent.py`

## Architecture

```text
Node Reporter ── authenticated HTTP(S) ──> Monitor Server ──> SQLite WAL
     │                                         │
     └─ GPU / Linux / SMART                    ├─ Web UI
                                               ├─ CSV exports
                                               └─ Read-only MCP
```

The Reporter reads local data and its own node configuration. The server does not poll nodes over SSH. SSH is used for deployment or for an explicit relay when a node cannot reach the server directly.

## Components and requirements

| Component | Source | Requirement |
| --- | --- | --- |
| Monitor Server | `backend/src/monitor` | CPython 3.13, SQLite 3.25+ |
| Frontend | `frontend/src` | Node.js 24+ for builds |
| Node Reporter | `node_reporter/python/reporter.py` | Linux, Python 3.6+, standard library |
| Project tools | `project_tools` | Python 3.13 development environment |

Production release targets are Linux x86_64 with glibc 2.17 or newer. Installed release bundles do not require Node.js, npm, uv, or the source tree.

## Common commands

```bash
just setup                         # prepare development dependencies
just test                          # backend, Reporter, tools, and frontend tests
just check                         # type, format, and script checks
just build                         # build the frontend and assemble dist
just schemas                       # export JSON Schemas under contracts/
just deploy examples/deploy.json   # validate, configure, and start locally
```

A release build creates `dist/server.tar.gz`, `dist/agent.py`, and `dist/release.json`. The deployment tool verifies the manifest and every file digest before installation.

## Documentation

### English

- [Documentation index](docs/en/README.md)
- [Deployment](docs/en/deployment.md)
- [Configuration](docs/en/configuration.md)
- [GPU metrics](docs/en/gpu-metrics.md)
- [Storage monitoring](docs/en/storage.md)
- [MCP integration](docs/en/mcp.md)
- [HTTP protocol](docs/en/protocols.md)
- [Architecture](docs/en/architecture.md)
- [Integration and releases](docs/en/integration.md)
- [Web user guide](docs/en/user-guide.md)
- [Project layout](docs/en/project-layout.md)

### 中文

- [中文文档入口](README.zh-CN.md)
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

## Security boundary

Viewer, node, and MCP credentials are independent. Node HMAC covers the full request path and JSON body. HTTP is not confidential, so use HTTPS or a controlled SSH tunnel across hosts. MCP is disabled by default and should be restricted to loopback or a protected network when enabled. The system does not install sudo rules, system services, drivers, or `smartd`, and it does not execute remote commands.

URL viewer tokens are convenient for controlled launches but can appear in the initial request, proxy logs, Referer headers, or screenshots before the page removes the parameter. Use a short-lived or separately rotated viewer credential when this mode is necessary.
