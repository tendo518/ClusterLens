# Architecture

## Data flow

```text
Linux node
  └─ Node Reporter
       ├─ system / block I/O
       ├─ NVIDIA-SMI / NVML / DCGM
       └─ smartctl / smartd / hwmon
                    │ authenticated HTTP(S)
                    ▼
Monitor Server
  ├─ FastAPI routes
  ├─ MonitoringService
  ├─ SQLite WAL
  ├─ Web assets
  └─ read-only MCP tools
```

The Reporter and server communicate through public JSON contracts. The Reporter does not import the backend package, and the server does not require third-party Python packages on nodes.

## Frontend boundaries

The browser entry is `frontend/src/main.ts`. Vite compiles the Svelte 5 component tree under `frontend/src/svelte/` into the stable `/app.js` asset. `App.svelte` owns authentication, polling, URL-token consumption, appearance preferences, history export, and section navigation. Feature components receive typed data and callbacks through props. Formatting, API access, and language catalogs live in separate modules so views remain focused on rendering.

The HTML document remains a server-owned template. It contains only the boot script, stylesheets, the `#app` mount point, and branding placeholders. This keeps deployment-time UI configuration and the blocking appearance script independent from the compiled component bundle.

## Backend boundaries

- `api` owns HTTP, authentication dependencies, request limits, and response formats
- `auth` validates viewer, node, and MCP credentials
- `schemas` validates types, ranges, and protocol versions
- `service` handles identity binding, deduplication, time ordering, status classification, and use cases
- `metrics` and `health` build aggregate views and alerts
- `store` owns SQLite WAL, transactions, latest snapshots, and history
- `history`, `storage_history`, and `exports` handle time queries, storage history, and CSV
- `mcp` exposes only explicitly registered read-only tools
- `lifecycle` maintains background sampling, offline detection, and retention cleanup

Synchronous SQLite work runs in a thread pool so the ASGI event loop stays responsive. The server uses one worker because in-memory snapshots, deduplication, and maintenance state belong to one process.

## Reporter boundaries

`node_reporter/python/reporter.py` coordinates probes and scheduling. Modules under `probes/` are split by system, GPU, storage, and transport concerns. `transport.py` reads only the node's private configuration and sends signed reports. `--snapshot` reads public probe options from standard input, does not read a token, and does not send network traffic.

## Release boundaries

`project_tools` exposes the public `configure`, `describe`, `schemas`, `build`, and `deploy` commands. A release bundle contains the backend wheel, dependency wheels, static assets, Reporter, and a release manifest. The deployer validates manifest digests and capabilities without importing backend internals.

## Consistency

Reports are authenticated, validated, and checked for ordering before they enter SQLite. The report, latest snapshot, and storage extensions are committed in one transaction. History queries use one read transaction so separate queries observe the same WAL snapshot. Use the SQLite backup API for backups instead of copying an active database file.
