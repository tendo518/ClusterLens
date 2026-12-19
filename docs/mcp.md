# MCP 接入

MCP 是 ClusterLens 的只读指标接口。它默认关闭，启用后使用独立 Bearer 令牌。网页令牌和节点令牌不能用于 MCP。

## 启用

部署配置中设置

```json
{"mcp":"loopback"}
```

`loopback` 只接受中心看到的回环连接，适合通过 SSH 隧道接入。`true` 允许监听地址上的连接，生产环境仍应使用 HTTPS 和网络访问控制。

令牌由配置工具写入私有目录的 `mcp-token`。

## 连接

本机中心可以直接使用

```text
http://127.0.0.1:8080/mcp
```

远程管理机推荐建立隧道

```bash
ssh -NT -S none \
  -o ControlMaster=no \
  -o ExitOnForwardFailure=yes \
  -o StrictHostKeyChecking=yes \
  -L 127.0.0.1:18081:127.0.0.1:8080 monitor-user@monitor.example.test
```

然后把客户端 URL 设置为 `http://127.0.0.1:18081/mcp`。隧道关闭后本地端口立即失效。

## 工具

| 工具 | 输入 | 返回 |
| --- | --- | --- |
| `cluster_overview` | 状态、offset、limit | 节点状态和聚合指标 |
| `node_metrics` | 精确节点名 | 系统、存储、GPU 和进程数量 |
| `metrics_history` | 节点、时间范围、是否返回点 | 历史聚合和可选时间序列 |

MCP 响应不包含 SSH 地址、PID、用户名、进程明细、令牌、序列号、原始错误或任意 warning 文本。所有工具声明为只读、幂等和无破坏性。

## 客户端示例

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

不要把令牌放进 URL、代码、聊天记录或共享日志。
