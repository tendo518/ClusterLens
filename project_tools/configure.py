"""Validate public node settings and materialize separate, stable private identities."""

import json
import re
import secrets
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from monitor.auth import NodeAuth
from monitor.config import CONFIG_VERSION, load_config, parse_config
from monitor.schemas.common import WireModel, invalid, validate
from monitor.schemas.gpu import GPUConfig
from monitor.schemas.storage import StorageConfig
from monitor.ui import parse_ui
from pydantic import ConfigDict, Field, field_validator

from .files import private_write


class PublicNode(WireModel):
    """Only public settings belong in a deployment file or a node list."""

    model_config = ConfigDict(extra="forbid")
    name: str = Field(pattern=r"^[A-Za-z0-9_.-]{1,128}$")
    address: str = Field(min_length=1, max_length=255)
    groups: list[str] = Field(default_factory=list)
    auth: NodeAuth = Field(
        default_factory=lambda: "bearer",
        description="Explicit override for this node. Omit to inherit the deployment policy.",
    )
    gpu: GPUConfig = Field(default_factory=GPUConfig)
    storage: StorageConfig = Field(default_factory=StorageConfig)

    @field_validator("name")
    @classmethod
    def safe_filename(cls, value):
        if value in (".", ".."):
            invalid("节点名不能为 . 或 ..")
        return value


def check_endpoint(url):
    message = "上报地址必须是无凭据、无查询参数的 http(s)://主机[:端口]/api/node/report（兼容 /api/agent/report）"
    if not isinstance(url, str):
        raise ValueError(message)  # noqa: TRY004 -- common CLI validation error
    try:
        parsed = urlsplit(url)
        port = parsed.port
    except ValueError:
        raise ValueError(message) from None
    if (
        parsed.scheme not in ("http", "https")
        or not parsed.hostname
        or not re.fullmatch(
            r"(?:[A-Za-z0-9._-]+|\[[A-Fa-f0-9:.]+\])(?::[0-9]+)?", parsed.netloc
        )
        or parsed.username is not None
        or parsed.password is not None
        or "?" in url
        or "#" in url
        or any(c.isspace() or not c.isprintable() for c in url)
        or (port is not None and not 1 <= port <= 65535)
        or parsed.path not in ("/api/node/report", "/api/agent/report")
    ):
        raise ValueError(message)
    return url


@dataclass(repr=False)
class PrivateConfig:
    server: dict
    agents: dict
    previous_names: set[str]

    def write(self, directory):
        directory = Path(directory)
        agents = directory / "agents"
        if directory.is_symlink() or agents.is_symlink():
            raise ValueError("私密配置目录不能是符号链接")
        for folder in (directory, agents):
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            folder.chmod(0o700)
        for name, agent in self.agents.items():
            private_write(agents / (name + ".json"), json.dumps(agent, indent=2) + "\n")
        for path in agents.glob("*.json"):
            if path.stem in self.previous_names and path.stem not in self.agents:
                path.unlink()
        private_write(directory / "viewer-token", self.server["viewer_token"] + "\n")
        mcp_file = directory / "mcp-token"
        if self.server.get("mcp_token"):
            private_write(mcp_file, self.server["mcp_token"] + "\n")
        else:
            mcp_file.unlink(missing_ok=True)
        private_write(
            directory / "server.json",
            json.dumps(self.server, ensure_ascii=False, indent=2) + "\n",
        )


def prepare_config(
    directory,
    nodes,
    url,
    interval=30,
    stale_after=100,
    retention_days=30,
    ui=None,
    *,
    node_auth=None,
    mcp=None,
    rotate_nodes=(),
    rotate_mcp=False,
):
    """Prepare and validate all files before touching an existing deployment."""
    check_endpoint(url)
    if not isinstance(nodes, list) or not nodes:
        raise ValueError("节点清单必须是非空 JSON 数组")
    parsed = [
        node if isinstance(node, PublicNode) else validate(PublicNode, node)
        for node in nodes
    ]
    previous = Path(directory) / "server.json"
    if previous.is_symlink():
        raise ValueError("中心配置不能是符号链接")
    old = load_config(previous)[0] if previous.exists() else {}
    by_name = {h["name"]: h for h in old.get("hosts", [])}
    if set(rotate_nodes) - (by_name.keys() & {n.name for n in parsed}):
        raise ValueError("只能轮换已经配置且仍在清单中的节点")
    server = {
        "version": CONFIG_VERSION,
        "interval": interval,
        "stale_after": stale_after,
        "retention_days": retention_days,
        "viewer_token": old.get("viewer_token") or secrets.token_urlsafe(32),
        "hosts": [],
    }
    if mcp is True or mcp == "loopback" or (mcp is None and old.get("mcp_token")):
        server["mcp_token"] = (
            old.get("mcp_token") if not rotate_mcp else None
        ) or secrets.token_urlsafe(32)
        if mcp == "loopback" or (mcp is None and old.get("mcp_local_only")):
            server["mcp_local_only"] = True
    elif rotate_mcp:
        raise ValueError("启用 MCP 后才能轮换 MCP 令牌")
    if ui is not None:
        server["ui"] = parse_ui(ui)
    elif "ui" in old:
        server["ui"] = old["ui"]

    agents = {}
    for node in parsed:
        previous_host = by_name.get(node.name, {})
        mode = (
            node.auth
            if "auth" in node.model_fields_set
            else (
                node_auth
                if node_auth is not None
                else previous_host.get("auth", "bearer")
            )
        )
        token = previous_host.get("agent_token")
        if not token or node.name in rotate_nodes:
            token = secrets.token_urlsafe(32)
        identity = {"auth": mode} if mode != "bearer" else {}
        server["hosts"].append(
            {
                "name": node.name,
                "address": node.address,
                "groups": node.groups,
                "agent_token": token,
                **identity,
            }
        )
        agent = {
            "version": 1,
            "host": node.name,
            "url": url,
            "token": token,
            "interval": interval,
            "timeout": 8,
            **identity,
        }
        if "gpu" in node.model_fields_set:
            agent["gpu"] = node.gpu.settings()
        if "storage" in node.model_fields_set:
            agent["storage"] = node.storage.model_dump()
        agents[node.name] = agent
    parse_config(server)
    return PrivateConfig(server, agents, set(by_name))


def generate(directory, nodes, url, *args, **kwargs):
    config = prepare_config(directory, nodes, url, *args, **kwargs)
    config.write(directory)
    return config.server
