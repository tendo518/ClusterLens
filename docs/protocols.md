# HTTP 协议

## 认证接口

| 方法 | 路径 | 认证 | 用途 |
| --- | --- | --- | --- |
| `GET` | `/healthz` | 无 | 进程存活检查 |
| `GET` | `/api/overview` | viewer | 当前节点概况 |
| `GET` | `/api/runtime` | viewer | 版本、PID 和发布摘要 |
| `GET` | `/api/history` | viewer | 历史聚合 |
| `GET` | `/api/export.csv` | viewer | CSV 导出 |
| `POST` | `/api/node/report` | node | 节点上报 |
| `POST` | `/api/agent/report` | node | 兼容上报路径 |
| `POST` | `/mcp` | MCP | Streamable HTTP MCP |

JSON API 使用 `application/json`。报告正文上限 1 MiB，拒绝压缩和 chunked body。GET 资源返回 `Cache-Control: no-store`、nosniff、CSP 和禁止嵌入头。

## 节点认证

中心按报告中的 `host` 选择节点密钥，不接受报告自行声明的身份。HMAC 模式的签名计算如下

```python
message = b"ClusterLens/1\nPOST\n" + path.encode("ascii") + b"\n" + body
signature = hmac.new(token.encode("ascii"), message, "sha256").hexdigest()
header = "ClusterLens-HMAC-SHA256 " + signature
```

Bearer 模式使用 `Authorization: Bearer <token>`。令牌只属于一个节点。HMAC 保护身份和完整性，但不提供加密。

## 报告

Reporter 发送 version 1 JSON。必需字段包括 `version`、`host`、`report_id`、`collected_at`、`interval`、`system` 和 `gpus`。`report_id` 是 UUID。`collected_at` 必须接近中心时间，`interval` 必须与中心配置一致。

中心拒绝重复字段、NaN、Infinity、超限数组、无效 GPU index、无效 PID、乱序采样和重复上报。重复的同一报告返回确认但不会增加历史。采集错误会使节点进入 offline，不会伪造零指标。

## 历史

`/api/history` 的时间区间为 `[start, end)`，默认最近一小时，最长 31 天。缺失值保持 `null`。`metrics=storage` 导出磁盘读写、IOPS、忙碌率和盘温字段。

## 错误

- `400` 请求参数或 JSON 无效
- `401` 缺少或错误的令牌
- `403` 来源不满足 MCP loopback 策略
- `404` 路径不存在
- `405` 方法不支持
- `413` 请求超过大小限制
- `415` 内容类型或编码不支持
- `500` 服务内部错误
