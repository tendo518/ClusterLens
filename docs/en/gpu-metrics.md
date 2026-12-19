# GPU metrics

The Reporter selects one GPU source per node. The server stores only validated measurements from the Reporter. Missing readings remain unknown and are never guessed as zero.

## NVIDIA-SMI

`nvidia-smi` is the broadest compatibility option. It provides model, driver version, temperature, utilization, memory, power, clocks, and process data. Process visibility can be limited by permissions, containers, or MIG configuration.

```json
{"gpu":{"provider":"nvidia-smi","processes":"nvidia-smi"}}
```

## NVML

NVML reads the NVIDIA driver directly in the Reporter process. It provides utilization, memory, temperature, power, performance state, graphics and memory clocks, PCIe throughput, ECC counters, and process counts.

```json
{"gpu":{"provider":"nvml","timeout":5,"processes":"nvml"}}
```

`timeout` limits the GPU read for one sampling cycle. An NVML initialization failure does not silently switch to NVIDIA-SMI. The report keeps an error or unknown state so driver and permission issues remain visible.

## DCGM

DCGM reads Prometheus text metrics from an already-running local exporter. ClusterLens does not install the exporter, change its permissions, or manage its lifecycle.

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

The URL must be a literal loopback HTTP address. Common DCGM metrics include SM, Tensor, DRAM, PCIe, NVLink, temperature, clocks, and ECC. An exporter that does not expose a metric produces an unknown field.

## Status semantics

- `online` means the latest valid report has no warning
- `warning` means a threshold or collection warning needs attention
- `offline` means the node exceeded the stale threshold or explicitly reported collection failure
- unknown values render as `—`, never as zero

GPU utilization is calculated from valid card samples. Memory utilization is weighted by valid capacity. Process counts describe visible processes only, not every process on the host.
