"""Validate an explicit GPU source before contacting a driver or exporter."""

import re
from urllib.parse import urlsplit

GPU_CONFIG_ERROR = "GPU 采集配置无效"
DEFAULT_DCGM_URL = "http://127.0.0.1:9400/metrics"


def validate_gpu_config(value):
    """Normalize the per-reporter opt-in; errors never include supplied values."""
    if not isinstance(value, dict):
        raise ValueError(GPU_CONFIG_ERROR)  # noqa: TRY004 -- shared config contract
    provider = value.get("provider", "nvidia-smi")
    if provider == "nvidia-smi" and not set(value) - {"provider"}:
        return {"provider": "nvidia-smi"}
    timeout = value.get("timeout", 3)
    if type(timeout) is not int or not 1 <= timeout <= 8:
        raise ValueError(GPU_CONFIG_ERROR)
    if provider == "nvml":
        processes = value.get("processes", "nvml")
        if set(value) - {"provider", "timeout", "processes"} or processes not in (
            "nvml",
            "none",
        ):
            raise ValueError(GPU_CONFIG_ERROR)
        return {"provider": provider, "timeout": timeout, "processes": processes}
    if provider != "dcgm" or set(value) - {"provider", "url", "timeout", "processes"}:
        raise ValueError(GPU_CONFIG_ERROR)
    endpoint = value.get("url", DEFAULT_DCGM_URL)
    processes = value.get("processes", "nvidia-smi")
    if not isinstance(endpoint, str) or processes not in ("nvidia-smi", "none"):
        raise ValueError(GPU_CONFIG_ERROR)
    try:
        url = urlsplit(endpoint)
        port = url.port  # Access can itself fail for malformed/overflowing ports.
        valid = (
            url.scheme == "http"
            and url.hostname in ("127.0.0.1", "::1")
            and url.username is None
            and url.password is None
            and url.path == "/metrics"
            and "?" not in endpoint
            and "#" not in endpoint
            and not any(
                c.isspace() or ord(c) < 32 or 127 <= ord(c) <= 159 for c in endpoint
            )
            and (port is None or 1 <= port <= 65535)
            # urlsplit accepts suffixes after a closing IPv6 bracket. An exact
            # authority also rules out encoded aliases, zones and empty ports.
            and re.fullmatch(r"(?:127\.0\.0\.1|\[::1\])(?::[0-9]+)?", url.netloc)
        )
    except ValueError:
        valid = False
    if not valid:
        raise ValueError(GPU_CONFIG_ERROR)
    return {
        "provider": "dcgm",
        "url": endpoint,
        "timeout": timeout,
        "processes": processes,
    }
