# Project layout

This is the current layout, not a future migration plan.

```text
backend/src/monitor/       central server
backend/tests/             backend tests
frontend/src/              TypeScript page and view modules
frontend/tests/            frontend and browser tests
node_reporter/python/      standalone node Reporter
node_reporter/tests/       Reporter tests
project_tools/             configuration, release, deploy, and schema CLI
contracts/                 public JSON Schemas
examples/                  local, multi-node, and MCP examples
docs/                      user, protocol, and operations documentation
dist/                      locally generated release artifacts
```

## Backend modules

`api` is the HTTP adapter, `service` contains use cases, `store` is persistence, `schemas` are input and output contracts, `metrics`, `health`, and `history` calculate views, and `mcp` implements the read-only tool protocol.

## Reporter modules

`reporter.py` owns scheduling and error boundaries. `probes/system.py`, `block_io.py`, `nvidia_smi.py`, `nvml.py`, `dcgm.py`, `smart.py`, and `linux_health.py` are independent collectors. `probes/transport.py` handles configuration, signing, and delivery.

## Build output

`dist/server.tar.gz` is the central release bundle, `dist/agent.py` is the standalone node program, and `dist/release.json` is the digest and capability manifest. Release output should not be committed to Git.
