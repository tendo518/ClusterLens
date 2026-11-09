"""Public, credential-free frontend configuration and exact HTTP origin validation."""

import ipaddress
import re
from urllib.parse import urlsplit

DEFAULT_FRONTEND = {
    "version": 1,
    "apiBaseUrl": "",
    "allowBackendSwitch": False,
    "allowedBackendUrls": [],
}


def origin(value):
    """Canonical origin only: never credentials, paths, queries or fragments."""
    message = "后端 / CORS 地址必须是无凭据、路径和参数的 HTTP(S) origin"
    try:
        if (
            not isinstance(value, str)
            or not 1 <= len(value) <= 2048
            or not re.fullmatch(r"[\x21-\x7e]+", value)
            or "\\" in value
            or "?" in value
            or "#" in value
        ):
            raise ValueError
        parts = urlsplit(value)
        host = parts.hostname
        if (
            parts.scheme not in ("http", "https")
            or not host
            or len(host) > 253
            or parts.username is not None
            or parts.password is not None
            or parts.path not in ("", "/")
            or not re.fullmatch(r"[a-z0-9.:-]+", host)
        ):
            raise ValueError
        if ":" in host:
            host = "[" + str(ipaddress.IPv6Address(host)) + "]"
        elif re.fullmatch(r"[0-9]+|0x[0-9a-f]+", host.rstrip(".").split(".")[-1]):
            # Reject ambiguous WHATWG IPv4 aliases (127.1, octal, integer/hex).
            host = str(ipaddress.IPv4Address(host))
        port = parts.port
        if port is not None and not 1 <= port <= 65535:
            raise ValueError
        suffix = (
            ""
            if port is None or port == {"http": 80, "https": 443}[parts.scheme]
            else ":" + str(port)
        )
        return parts.scheme + "://" + host + suffix
    except (ValueError, TypeError) as exc:
        # Do not echo potentially secret user input.
        raise ValueError(message) from exc


def origins(value):
    if not isinstance(value, list) or len(value) > 32:
        raise ValueError("CORS / 后端白名单必须是最多 32 个 HTTP(S) origin 的列表")
    return list(dict.fromkeys(origin(item) for item in value))


def parse_frontend(value):
    if not isinstance(value, dict) or value.keys() - DEFAULT_FRONTEND.keys():
        raise ValueError("前端公开配置无效；不得包含令牌或未知字段")
    result = {**DEFAULT_FRONTEND, **value}
    if (
        type(result["version"]) is not int
        or result["version"] != 1
        or type(result["allowBackendSwitch"]) is not bool
    ):
        raise ValueError("前端公开配置必须为 version=1，切换开关必须为布尔值")
    if result["apiBaseUrl"] != "":
        result["apiBaseUrl"] = origin(result["apiBaseUrl"])
    result["allowedBackendUrls"] = origins(result["allowedBackendUrls"])
    if (
        result["allowedBackendUrls"]
        and result["apiBaseUrl"] not in result["allowedBackendUrls"]
    ):
        raise ValueError("默认后端必须在后端白名单中")
    return result
