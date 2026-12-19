# MCP integration

MCP is the read-only metrics interface for ClusterLens. It is disabled by default and uses an independent Bearer token. Web and node tokens cannot authenticate to MCP.

## Enable MCP

Set this in the deployment configuration:

```json
{"mcp":"loopback"}
```

`loopback` accepts connections that the server sees as loopback and is suitable for an SSH tunnel. `true` accepts connections on the server bind address, but production deployments should still use HTTPS and network controls.

The configuration tool writes the MCP token to the private `mcp-token` file.

## Connect

A local server can be reached at:

```text
http://127.0.0.1:8080/mcp
```

For a remote management workstation, create a tunnel:

```bash
ssh -NT -S none \
  -o ControlMaster=no \
  -o ExitOnForwardFailure=yes \
  -o StrictHostKeyChecking=yes \
  -L 127.0.0.1:18081:127.0.0.1:8080 monitor-user@monitor.example.test
```

Configure the client with `http://127.0.0.1:18081/mcp`. Closing the tunnel immediately releases the local port.

## Tools

| Tool | Input | Returns |
| --- | --- | --- |
| `cluster_overview` | status, offset, limit | node status and aggregate metrics |
| `node_metrics` | exact node name | system, storage, GPU, and process counts |
| `metrics_history` | node, time range, include points | aggregate history and optional time series |

MCP responses exclude SSH addresses, PIDs, usernames, process details, tokens, serial numbers, raw errors, and arbitrary warning text. Every tool is read-only, idempotent, and non-destructive.

## Client example

```toml
[mcp_servers.cluster_lens]
url = "http://127.0.0.1:18081/mcp"
bearer_token_env_var = "CLUSTERLENS_MCP_TOKEN"
enabled_tools = ["cluster_overview", "node_metrics", "metrics_history"]
```

```bash
export CLUSTERLENS_MCP_TOKEN="$(cat .monitor-deploy/mcp-token)"
python examples/mcp_client.py \
  --url http://127.0.0.1:18081/mcp \
  --token-file .monitor-deploy/mcp-token
```

Never put the token in a URL, source file, chat message, or shared log.
