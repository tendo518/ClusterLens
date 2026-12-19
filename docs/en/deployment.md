# Deployment

ClusterLens supports local deployment and configuration-driven multi-node deployment. Configuration generation does not connect to nodes. Deployment uses only explicit SSH targets.

## Local deployment

```bash
uv sync --frozen --group build
npm --prefix frontend ci
just deploy examples/deploy.json
```

`deploy` prepares frontend assets, creates private configuration, validates the configuration, and starts the server. Private files are written to the `private` directory selected by the deployment file. The default listener is `127.0.0.1:8080`.

Use `/healthz` for a process check. Web login uses `viewer-token`, while MCP uses the independent `mcp-token`.

## Configuration-driven multi-node deployment

A deployment file can describe the complete site.

```json
{
  "version": 1,
  "state_dir": "config/deploy",
  "listen": "0.0.0.0",
  "port": 18080,
  "report_url": "https://monitor.example.test/api/node/report",
  "interval": 30,
  "stale_after": 100,
  "retention_days": 30,
  "mcp": "loopback",
  "nodes": [
    {
      "name": "gpu-01",
      "address": "10.0.0.21",
      "auth": "hmac-sha256",
      "gpu": {"provider": "nvml", "processes": "nvml"},
      "storage": {"smart": true, "source": "system"}
    }
  ]
}
```

Generate and validate private state first.

```bash
python -m project_tools deploy --config examples/deploy-cluster.json --prepare-only
```

Distribute `private/agents/<name>.json` and the same `agent.py` to each node. A one-shot report is:

```bash
python3 -I -S agent.py --config /path/to/node.json
```

A persistent reporter loop is:

```bash
python3 -I -S agent.py --config /path/to/node.json --loop
```

Use a user-level systemd timer or an existing process manager. ClusterLens does not create system accounts, alter sudo, install drivers, or change device permissions.

## Release bundles

```bash
just prepare-wheels
just build /absolute/releases/clusterlens
```

The release directory contains:

- `server.tar.gz` with the backend wheel, dependency wheels, install manifest, and frontend assets
- `agent.py`, a standalone node Reporter
- `release.json`, with format version, capabilities, and SHA-256 digests

The server should use an approved CPython 3.13 and an offline release directory. The installer validates platform, Python, SQLite, port, configuration, and digests before activation. A failed activation preserves the previous service input and runs recovery.

## External-node relay

When the server cannot reach a node directly, run the explicit SSH relay from the server. The relay transfers the Reporter through SSH, runs `--snapshot`, and sends the signed report from the server loopback interface. The node receives no server credential.

Relay setup must specify the target, host key, SSH user, and existing key. Do not open the server's plaintext HTTP port just to support a relay.

## Acceptance checks

At minimum, verify:

```bash
curl -i http://127.0.0.1:18080/healthz
python3 -I -S agent.py --check-config private/agents/gpu-01.json
```

Then confirm that the web UI logs in, node status updates within `stale_after`, history receives new samples, and MCP uses its own token. Back up `server.json`, node configuration, and SQLite before an upgrade.
