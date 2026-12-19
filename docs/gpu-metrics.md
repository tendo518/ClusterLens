# GPU 指标

Reporter 逐节点选择 GPU 数据源。中心只保存 Reporter 发送的已验证指标，不猜测 GPU 数量，也不把缺失读数当作零。

## NVIDIA-SMI

`nvidia-smi` 是兼容性最好的来源。它提供型号、驱动版本、温度、利用率、显存使用、功耗、时钟和进程列表。进程列表可能因为权限、容器隔离或 MIG 配置不可用。

```json
{"gpu":{"provider":"nvidia-smi","processes":"nvidia-smi"}}
```

## NVML

NVML 在 Reporter 进程中直接读取 NVIDIA 驱动。它提供卡利用率、显存、温度、功耗、性能状态、核心和显存时钟、PCIe 吞吐、ECC 计数以及进程数量。

```json
{"gpu":{"provider":"nvml","timeout":5,"processes":"nvml"}}
```

`timeout` 是本轮 GPU 读取的上限。NVML 初始化失败不会自动切换到 NVIDIA-SMI，报告会保留错误或缺失状态，便于识别节点权限和驱动问题。

## DCGM

DCGM 通过已运行的本机 exporter 提供 Prometheus 文本指标。ClusterLens 不安装 exporter，不修改其权限，也不负责 exporter 的生命周期。

```json
{
  "gpu": {
    "provider": "dcgm",
    "url": "http://127.0.0.1:9400/metrics",
    "timeout": 3,
    "processes": "nvidia-smi"
  }
}
```

URL 只允许字面回环 HTTP 地址。DCGM 常见指标包括 SM、Tensor、DRAM、PCIe、NVLink、温度、时钟和 ECC。exporter 未提供的指标显示为未知。

## 状态解释

- `online` 表示最近一次有效报告没有告警
- `warning` 表示指标达到告警阈值或 Reporter 产生采集警告
- `offline` 表示超过离线阈值或报告明确表示采集失败
- 未知值显示为 `—`，不会显示为零

GPU 利用率按有效卡样本计算。显存使用率使用有效显存容量加权。进程数量表示可读取到的进程数，不代表整机所有进程。
