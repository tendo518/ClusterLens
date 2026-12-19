"""Standalone, read-only Node Reporter; Python 3.6+, standard library only.

With --config: collect once, or repeat serially with --loop. Without arguments: print a local snapshot for diagnostics.
No sudo, command-line inspection, incoming port, or SSH connection is needed.
"""

import argparse
import json
import signal
import subprocess
import sys
import time
import uuid
from http.client import HTTPException
from urllib.error import HTTPError

from probes.dcgm import dcgm_gpu_data
from probes.gpu_config import validate_gpu_config
from probes.nvidia_smi import gpu_data
from probes.nvml import nvml_gpu_data, read_nvml
from probes.smart import smart_data, validate_storage_config
from probes.system import system_data
from probes.transport import load_reporter_config, send_report


def collect(gpu=None, interval=30, storage=None):
    gpu = validate_gpu_config({} if gpu is None else gpu)
    system = system_data()
    if gpu["provider"] == "nvml":
        gpus, warnings = nvml_gpu_data(gpu, __file__)
    elif gpu["provider"] == "dcgm":
        gpus, warnings = dcgm_gpu_data(gpu, interval=interval)
    else:
        gpus, warnings = gpu_data()
    if "block_device_count" in system:
        count = system["block_device_count"]
        if count is None:
            warnings.append("块设备 I/O 数据不可读取")
        elif count > len(system["block_devices"]):
            warnings.append("块设备明细仅展示前 128 个，读写总量和 IOPS 包含所有设备")
    if storage and storage.get("smart"):
        system["smart"], notices = smart_data(storage, system.get("block_devices", []))
        warnings.extend(notices)
    return {
        "system": system,
        "gpus": gpus,
        "warnings": warnings,
        "gpu_provider": gpu["provider"],
    }


def make_report(config):
    gpu = validate_gpu_config(config.get("gpu", {}))
    options = {}
    if "storage" in config:
        options["storage"] = validate_storage_config(config["storage"])
    started = time.monotonic()
    try:
        data = collect(gpu, interval=config["interval"], **options)
        data["error"] = None
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        subprocess.SubprocessError,
    ) as exc:
        # Keep a failed sample visible to the receiver.
        data = {"system": {}, "gpus": [], "warnings": [], "error": str(exc)[:600]}
    return dict(
        data,
        gpu_provider=gpu["provider"],
        version=1,
        host=config["host"],
        report_id=str(uuid.uuid4()),
        collected_at=time.time(),
        interval=config["interval"],
        collection_ms=round((time.monotonic() - started) * 1000),
    )


def report_once(config):
    try:
        send_report(config, make_report(config))
    except HTTPError as exc:
        exc.close()
        print(
            f"上报失败：HTTP {exc.code}，请检查节点身份、采样时间和中心配置",
            file=sys.stderr,
        )
        return False
    except (OSError, ValueError, HTTPException):
        # Transport exceptions may contain private URLs or response text.
        print("上报失败，请检查网络、TLS 证书、上报大小及中心状态", file=sys.stderr)
        return False
    return True


def report_loop(config):
    """Sample serially, skipping missed ticks rather than queuing stale data."""

    def stop(_signum, _frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop)
    interval = config["interval"]
    try:
        while True:
            start = time.monotonic()
            report_once(config)
            elapsed = time.monotonic() - start
            time.sleep(interval - elapsed % interval)
    except KeyboardInterrupt:
        return 0


def local_snapshot(stream):
    """Use only public probe options. Neither read credentials nor send a report."""
    raw = stream.read(16385)
    if len(raw) > 16384:
        raise ValueError("Snapshot options too large")
    settings = json.loads(raw)
    fields = {"gpu", "interval", "storage"}
    if not isinstance(settings, dict) or set(settings) - fields:
        raise ValueError("Invalid snapshot options")
    interval = settings.get("interval", 30)
    if type(interval) is not int or not 5 <= interval <= 3600:
        raise ValueError("Invalid snapshot interval")
    return collect(
        gpu=validate_gpu_config(settings.get("gpu", {})),
        interval=interval,
        storage=validate_storage_config(settings.get("storage", {})),
    )


def main():
    parser = argparse.ArgumentParser(
        description="ClusterLens Node Reporter（节点上报程序）"
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--config", help="节点专属 JSON 配置；不指定时只打印本机快照")
    parser.add_argument(
        "--loop", action="store_true", help="按配置周期串行采集上报，需要 --config"
    )
    mode.add_argument("--check-config", help="仅校验节点配置，不采集或上报")
    mode.add_argument(
        "--snapshot", action="store_true", help="从标准输入读取公开探针选项，仅输出快照"
    )
    mode.add_argument("--nvml-probe", choices=("nvml", "none"), help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.loop and not args.config:
        parser.error("--loop 需要 --config")
    if args.snapshot:
        try:
            print(
                json.dumps(
                    local_snapshot(sys.stdin.buffer), ensure_ascii=True, allow_nan=False
                )
            )
        except (
            OSError,
            ValueError,
            TypeError,
            RecursionError,
            subprocess.SubprocessError,
        ):
            print("本地快照失败，请检查探针选项和运行环境", file=sys.stderr)
            return 1
        return 0
    if args.nvml_probe:
        try:
            print(
                json.dumps(
                    read_nvml(args.nvml_probe), ensure_ascii=True, allow_nan=False
                )
            )
        except (ImportError, OSError, ValueError):
            return 1
        return 0
    path = args.config if args.config is not None else args.check_config
    if path is None:
        print(json.dumps(collect(), ensure_ascii=True, allow_nan=False))
        return 0
    try:
        config = load_reporter_config(path)
    except (OSError, ValueError) as exc:
        print(f"节点上报配置错误：{str(exc)[:400]}", file=sys.stderr)
        return 1
    if args.check_config:
        print("节点上报配置有效")
        return 0
    if args.loop:
        return report_loop(config)
    return 0 if report_once(config) else 1


if __name__ == "__main__":
    sys.exit(main())
