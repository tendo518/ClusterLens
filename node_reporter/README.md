# Node Reporter

Node Reporter 在 Linux 节点本机采集指标，并向 ClusterLens 中心发送经过认证的 JSON 报告。它只依赖 Python 3.6+ 标准库。

## 使用

```bash
python3 -I -S agent.py --check-config node.json
python3 -I -S agent.py --config node.json
python3 -I -S agent.py --config node.json --loop
```

`agent.py` 是构建生成的独立文件。节点不需要安装 ClusterLens 后端、uv、Node.js 或 npm。

## 快照模式

relay 或其他受控部署器可以通过标准输入传入公开探针选项

```bash
printf '%s' '{"interval":30,"gpu":{"provider":"nvml"}}' \
  | python3 -I -B -S agent.py --snapshot
```

快照模式不读取私密节点配置，不读取令牌，不发起网络请求。输入只允许 `interval`、`gpu` 和 `storage`，大小上限为 16 KiB。

## 采集来源

- 系统和挂载点使用 Linux `/proc`、`/sys` 和 `statvfs`
- 块设备 I/O 使用 `/proc/diskstats`
- GPU 支持 NVIDIA-SMI、NVML 和 DCGM
- 存储支持 smartctl、smartd 日志和 NVMe hwmon

## 节点配置

```json
{
  "version": 1,
  "host": "gpu-01",
  "url": "https://monitor.example.test/api/node/report",
  "token": "private-node-token",
  "auth": "hmac-sha256",
  "interval": 30,
  "timeout": 8,
  "gpu": {"provider": "nvml", "processes": "nvml"},
  "storage": {"smart": true, "source": "system"}
}
```

Reporter 会拒绝重定向、代理环境、错误路径、错误周期和无效配置。HMAC 签名覆盖请求路径和 JSON 正文。
