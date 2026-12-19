# 配置

配置文件分为部署配置、中心运行配置、节点配置和 UI 配置。部署配置是公开策略输入，令牌只由配置工具生成，不应提交到 Git。

## 部署配置

```json
{
  "listen": "127.0.0.1:8080",
  "report_url": "http://127.0.0.1:8080/api/node/report",
  "interval": 30,
  "stale_after": 100,
  "retention_days": 30,
  "mcp": false,
  "defaults": {
    "auth": "hmac-sha256",
    "gpu": {"provider": "nvml", "processes": "nvml"}
  },
  "nodes": []
}
```

| 字段 | 说明 |
| --- | --- |
| `listen` | 中心监听地址和端口 |
| `report_url` | 节点上报地址，只允许 `http` 或 `https` |
| `interval` | 采样周期，5 到 3600 秒 |
| `stale_after` | 超过该时间没有有效报告后标记离线 |
| `retention_days` | 历史保留天数 |
| `mcp` | `false`、`true` 或 `loopback` |
| `defaults` | 节点认证、GPU 和存储的默认值 |
| `nodes` | 节点对象数组 |

`mcp: "loopback"` 会启用 MCP，并只接受中心看到的回环连接。`mcp: true` 允许监听地址上的连接，但仍要求独立 MCP Bearer 令牌。

## 节点策略

```json
{
  "name": "gpu-01",
  "address": "10.0.0.21",
  "auth": "hmac-sha256",
  "gpu": {"provider": "nvml", "timeout": 5, "processes": "nvml"},
  "storage": {
    "smart": true,
    "source": "system",
    "devices": ["/dev/sda", "/dev/nvme0n1"],
    "timeout": 5
  }
}
```

`auth` 可以是 `hmac-sha256` 或 `bearer`。节点配置中的 `token` 由工具生成，不能复用 viewer 或 MCP 令牌。

GPU `provider` 支持 `nvidia-smi`、`nvml` 和 `dcgm`。`processes` 支持 `none`、`nvidia-smi` 和 `nvml`，具体可用值取决于 GPU provider。

存储 `source` 支持 `smartctl` 和 `system`。`devices` 只允许整盘设备路径，最多 32 个。`system` 使用已有 smartd 日志和 NVMe hwmon，不执行 smartctl。

## 运行文件

| 文件 | 用途 |
| --- | --- |
| `server.json` | 中心全部节点策略、viewer 令牌和可选 MCP 令牌 |
| `agents/<name>.json` | 单个节点自己的令牌和采集策略 |
| `viewer-token` | 网页和 viewer API 令牌 |
| `mcp-token` | MCP 独立令牌 |
| `deployment.json` | 部署清单和发布摘要 |
| `monitor.sqlite3` | 历史数据和最新快照 |

运行文件应为普通用户私有权限。节点只接收自己的 JSON 和 `agent.py`。

## UI 配置

UI 文件可以设置站点名称、品牌图标、工作区、页脚和默认主题。图标只接受受限 PNG。UI 配置不包含任何令牌或 SSH 信息。

## 配置命令

```bash
python -m project_tools configure \
  --nodes examples/nodes.json \
  --url https://monitor.example.test/api/node/report \
  --output config/deploy/private

python -m project_tools describe
python -m project_tools schemas
```

配置工具会在写入前检查字段、能力契约、令牌唯一性和发布摘要。未知字段直接失败，不会静默回退。
