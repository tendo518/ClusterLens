"""Load a private reporting identity and send a single bounded report."""

import hmac
import json
import re
import ssl
from urllib.parse import urlsplit
from urllib.request import HTTPSHandler, ProxyHandler, Request, build_opener

from probes.common import NoRedirect
from probes.gpu_config import validate_gpu_config
from probes.smart import validate_storage_config


def _config_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("节点配置存在重复字段")
    return result


def load_reporter_config(path):
    try:
        with open(path, encoding="utf-8") as stream:
            config = json.load(stream, object_pairs_hook=_config_object)
    except (UnicodeError, RecursionError):
        raise ValueError("节点配置编码或嵌套深度无效") from None
    if (
        not isinstance(config, dict)
        or type(config.get("version")) is not int
        or config["version"] != 1
    ):
        raise ValueError("节点上报配置必须为 version=1 的 JSON 对象")
    host, token = config.get("host"), config.get("token")
    if not isinstance(host, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", host):
        raise ValueError("节点上报 host 无效，必须与中心配置中的节点名称一致")
    if config.get("auth", "bearer") not in ("bearer", "hmac-sha256"):
        raise ValueError("节点认证方式无效")
    if (
        not isinstance(token, str)
        or not 16 <= len(token) <= 256
        or any(ord(c) > 127 for c in token)
        or not token.isprintable()
        or any(c.isspace() for c in token)
    ):
        raise ValueError("节点上报 token 必须为至少 16 位无空白的可打印 ASCII 字符")
    endpoint = config.get("url")
    if not isinstance(endpoint, str) or not endpoint:
        raise ValueError("节点上报 url 无效")
    try:
        url = urlsplit(endpoint)
        port = url.port
    except ValueError:
        raise ValueError("节点上报 url 无效") from None
    if (
        url.scheme not in ("http", "https")
        or not url.hostname
        or not re.fullmatch(
            r"(?:[A-Za-z0-9._-]+|\[[A-Fa-f0-9:.]+\])(?::[0-9]+)?", url.netloc
        )
        or url.username is not None
        or url.password is not None
        or (port is not None and not 1 <= port <= 65535)
        or "?" in endpoint
        or "#" in endpoint
        or any(c.isspace() or not c.isprintable() for c in endpoint)
        or url.path not in ("/api/node/report", "/api/agent/report")
    ):
        raise ValueError(
            "节点上报 url 必须是无凭据的 http(s) /api/node/report 上报接口（兼容 /api/agent/report），不允许查询参数或重定向"
        )
    for key, default, minimum, maximum in (
        ("interval", 30, 5, 3600),
        ("timeout", 8, 1, 30),
    ):
        value = config.get(key, default)
        if type(value) is not int or not minimum <= value <= maximum:
            raise ValueError("节点上报 " + key + " 超出范围")
        config[key] = value
    if config.get("ca_file") is not None and not isinstance(config["ca_file"], str):
        raise ValueError("节点上报 ca_file 必须为证书路径")
    config["gpu"] = validate_gpu_config(config.get("gpu", {}))
    if "storage" in config:
        config["storage"] = validate_storage_config(config["storage"])
    return config


def report_authorization(config, body):
    mode = config.get("auth", "bearer")
    if mode == "bearer":
        return "Bearer " + config["token"]
    if mode != "hmac-sha256":
        raise ValueError("节点认证方式无效")
    path = urlsplit(config["url"]).path
    mac = hmac.new(config["token"].encode(), digestmod="sha256")
    mac.update(("ClusterLens/1\nPOST\n" + path + "\n").encode())
    mac.update(body)
    return "ClusterLens-HMAC-SHA256 " + mac.hexdigest()


def _report_bytes(report):
    return json.dumps(
        report, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).encode()


def encode_report(report):
    """A crowded process table must not suppress other telemetry or fake zero activity."""
    gpus = report.get("gpus", [])
    count = sum(len(gpu.get("processes", [])) for gpu in gpus)
    if count <= 4096:
        body = _report_bytes(report)
        if len(body) <= 1024 * 1024:
            return body
    if not count:
        raise ValueError("节点上报不能超过 1 MiB")
    # Mark only devices whose process records were omitted as unreadable.
    reduced = dict(
        report,
        gpus=[
            dict(gpu, processes=[], processes_available=False)
            if gpu.get("processes")
            else gpu
            for gpu in gpus
        ],
        warnings=report.get("warnings", [])[:31] + ["GPU 进程明细过大，本次已省略"],
    )
    body = _report_bytes(reduced)
    if len(body) > 1024 * 1024:
        raise ValueError("节点上报不能超过 1 MiB")
    return body


def send_report(config, report):
    body = encode_report(report)
    context = ssl.create_default_context(cafile=config.get("ca_file"))
    # Management traffic must not accidentally follow HTTP(S)_PROXY from a user's shell.
    opener = build_opener(ProxyHandler({}), HTTPSHandler(context=context), NoRedirect())
    request = Request(
        config["url"],
        data=body,
        headers={
            "Authorization": report_authorization(config, body),
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with opener.open(request, timeout=config["timeout"]) as response:
        body = response.read(4097)
        if response.status != 200 or len(body) > 4096:
            raise ValueError("中心返回异常响应")
        result = json.loads(body.decode("utf-8"))
        if not isinstance(result, dict) or not (
            result.get("accepted") is True or result.get("duplicate") is True
        ):
            raise ValueError("中心未确认接收上报")
        return result
