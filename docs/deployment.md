# 部署

ClusterLens 的部署分为本机部署和多节点部署。两种方式都由 JSON 配置驱动，配置生成阶段不连接节点，部署阶段只使用明确的 SSH 目标。

## 本机部署

```bash
uv sync --frozen --group build
npm --prefix frontend ci
just deploy examples/deploy.json
```

`deploy` 会准备前端资源、生成私密配置、运行配置检查并启动中心。私密文件位于配置文件指定的 `private` 目录。中心默认监听 `127.0.0.1:8080`。

查看状态可以访问 `/healthz`。浏览器登录使用 `viewer-token`，MCP 使用独立的 `mcp-token`。

## 配置驱动的多节点部署

创建部署文件，示例结构如下。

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

先校验并生成私密文件。

```bash
python -m project_tools deploy --config examples/deploy-cluster.json --prepare-only
```

为每个节点安全分发 `private/agents/<name>.json` 和同一份 `agent.py`。节点上运行一次采集可以执行

```bash
python3 -I -S agent.py --config /path/to/node.json
```

常驻上报使用

```bash
python3 -I -S agent.py --config /path/to/node.json --loop
```

推荐使用用户级 systemd timer 或已有进程管理器运行 Reporter。应用不会自动创建系统账户、修改 sudo、安装驱动或改变设备权限。

## 发布包

```bash
just prepare-wheels
just build /absolute/releases/clusterlens
```

发布目录包含

- `server.tar.gz`，后端 wheel、依赖 wheel、安装清单和前端资源
- `agent.py`，独立节点 Reporter
- `release.json`，格式版本、能力和 SHA-256 摘要

安装中心时使用受批准的 CPython 3.13 和离线发布目录。安装器会先检查平台、Python、SQLite、端口、配置和摘要，再激活服务。失败时保留原服务输入并执行恢复。

## 外部节点 relay

当中心无法直接访问某个节点，可以在中心运行 `tools/ssh_relay.py`。relay 通过 SSH 把 Reporter 临时传到节点，节点只执行 `--snapshot` 并返回公开指标。节点不会收到中心令牌，中心在回环地址完成签名上报。

relay 必须单独配置目标、主机指纹、SSH 用户和已有密钥。不要因为使用 relay 而开放中心的明文 HTTP 端口。

## 验收

部署后至少检查

```bash
curl -i http://127.0.0.1:18080/healthz
python3 -I -S agent.py --check-config private/agents/gpu-01.json
```

再确认网页能登录、节点状态在 `stale_after` 内更新、历史曲线有新样本、MCP 未使用网页令牌。升级期间应先备份 `server.json`、节点配置和 SQLite 数据库。
