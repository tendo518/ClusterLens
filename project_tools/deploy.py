"""Single-file deployment settings. Only the controller owns process supervision."""

import fcntl
import ipaddress
import json
import os
import select
import signal
import subprocess
import sys
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import Literal

from monitor.auth import NodeAuth
from monitor.json_input import decode_json
from monitor.schemas.common import WireModel, invalid, validate, version
from monitor.schemas.ui import UIConfig
from pydantic import ConfigDict, Field, field_validator, model_validator

from .configure import PublicNode, check_endpoint, prepare_config
from .files import private_write
from .reporter import REPORTER_HEADER, reporter_bytes

PROJECT = Path(__file__).resolve().parents[1]


class Deployment(WireModel):
    """Non-secret JSON, with paths relative to the deployment file."""

    model_config = ConfigDict(extra="forbid")
    version: version("部署文件必须为 version=1")
    state_dir: str = Field(min_length=1)
    database: str | None = Field(default=None, min_length=1)
    listen: str = "127.0.0.1"
    port: int = Field(default=8080, ge=1, le=65535)
    report_url: str | None = None
    local_node: str | None = None
    node_auth: NodeAuth = "hmac-sha256"
    interval: int = Field(default=30, ge=5, le=3600)
    stale_after: int | None = Field(default=None, ge=30, le=86400)
    retention_days: int = Field(default=30, ge=1, le=365)
    mcp: bool | Literal["loopback"] = False
    ui: UIConfig = Field(default_factory=UIConfig)
    nodes: list[PublicNode] = Field(min_length=1)

    @field_validator("listen")
    @classmethod
    def literal_address(cls, value):
        try:
            address = ipaddress.ip_address(value)
        except ValueError:
            invalid("listen 需要 IPv4 或 IPv6 地址")
        if "%" in value or address.is_multicast:
            invalid("listen 不支持该地址")
        return str(address)

    @model_validator(mode="after")
    def check_nodes(self):
        names = {node.name for node in self.nodes}
        if len(names) != len(self.nodes):
            invalid("部署文件中的节点名重复")
        if self.local_node is not None and self.local_node not in names:
            invalid("local_node 必须指定清单中的一台节点")
        if self.report_url is None and names - {self.local_node}:
            invalid("部署其他节点时必须提供 report_url")
        if self.report_url is not None:
            check_endpoint(self.report_url)
        return self

    @property
    def local_url(self):
        host = {"0.0.0.0": "127.0.0.1", "::": "::1"}.get(self.listen, self.listen)
        return (
            f"http://[{host}]:{self.port}"
            if ":" in host
            else f"http://{host}:{self.port}"
        )

    def prepare(self, directory, *, rotate_nodes=(), rotate_mcp=False):
        local_url = self.local_url + "/api/node/report"
        config = prepare_config(
            directory,
            self.nodes,
            self.report_url or local_url,
            self.interval,
            self.stale_after or max(100, self.interval * 3 + 10),
            self.retention_days,
            self.ui.model_dump(),
            node_auth=self.node_auth,
            mcp=self.mcp,
            rotate_nodes=rotate_nodes,
            rotate_mcp=rotate_mcp,
        )
        if self.local_node:
            # An embedded reporter must always target the instance we launch.
            config.agents[self.local_node]["url"] = local_url
        return config


@contextmanager
def deployment_lock(root):
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(root, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("此状态目录已有运行中的部署") from None
        yield
    finally:
        os.close(fd)


@contextmanager
def child(*args, **options):
    env = {
        k: v
        for k, v in os.environ.items()
        if k
        not in (
            "CLUSTERLENS_VIEWER_TOKEN",
            "CLUSTERLENS_MCP_TOKEN",
            "CLUSTERLENS_RELEASE_ID",
        )
    }
    with subprocess.Popen(
        [sys.executable, "-I", *args],
        env=env,
        stdin=subprocess.DEVNULL,
        start_new_session=True,
        **options,
    ) as process:
        try:
            yield process
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=45)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


def supervise(settings, root, database):
    """Wait for this exact center to bind. Never probe a port with credentials."""
    private = root / "private"
    stopping = False

    def shutdown(_signum, _frame):
        nonlocal stopping
        stopping = True

    with ExitStack() as stack:
        for sig in (signal.SIGINT, signal.SIGTERM):
            stack.callback(signal.signal, sig, signal.signal(sig, shutdown))
        center = stack.enter_context(
            child(
                "-m",
                "monitor",
                "--config",
                private / "server.json",
                "--host",
                settings.listen,
                "--port",
                str(settings.port),
                "--db",
                database,
                "--print-bound",
                stdout=subprocess.PIPE,
            )
        )
        if not select.select([center.stdout], [], [], 30)[0]:
            raise ValueError("监控中心启动超时")
        line = center.stdout.readline(1024)
        if not line or json.loads(line).get("pid") != center.pid:
            raise ValueError("监控中心未能绑定端口，请检查配置和监听地址")
        center.stdout.close()
        print(
            f"中心 {settings.local_url}，查看令牌文件 {private / 'viewer-token'}",
            flush=True,
        )
        if settings.mcp:
            print(
                f"MCP {settings.local_url}/mcp，独立令牌文件 {private / 'mcp-token'}",
                flush=True,
            )
        workers = [center]
        if settings.local_node:
            workers.append(
                stack.enter_context(
                    child(
                        "-B",
                        "-S",
                        root / "agent.py",
                        "--config",
                        private / "agents" / (settings.local_node + ".json"),
                        "--loop",
                    )
                )
            )
        while not stopping:
            if any(p.poll() is not None for p in workers):
                raise ValueError("监控中心或节点上报程序已提前退出")
            time.sleep(0.2)


def _check_paths(path, root, database):
    private = root / "private"
    script = root / "agent.py"
    if any(
        item.is_symlink()
        for item in (root, private, private / "agents", script, database)
    ):
        raise ValueError("部署输出不允许符号链接")
    if any(
        folder.exists() and not folder.is_dir()
        for folder in (root, private, private / "agents")
    ):
        raise ValueError("部署目录与已有文件冲突")
    if (
        path.resolve().is_relative_to(private.resolve())
        or path.resolve() == script.resolve()
        or database.resolve().is_relative_to(private.resolve())
        or database.resolve() in (root.resolve(), script.resolve(), path.resolve())
        or database.is_dir()
    ):
        raise ValueError("数据库、配置和上报程序的路径不能冲突")
    if script.exists():
        if not script.is_file():
            raise ValueError("agent.py 必须是普通文件")
        with script.open("rb") as stream:
            if stream.readline(len(REPORTER_HEADER)) != REPORTER_HEADER:
                raise ValueError("部署目录中已有其他 agent.py，请指定独立的 state_dir")


def deploy(path, *, check=False, prepare_only=False, rotate_nodes=(), rotate_mcp=False):
    path = Path(path).absolute()
    settings = validate(Deployment, decode_json(path.read_bytes()))
    root = Path(os.path.abspath(path.parent / settings.state_dir))
    database = (
        path.parent / settings.database
        if settings.database
        else root / "history.sqlite3"
    )
    private = root / "private"
    _check_paths(path, root, database)
    if check:
        settings.prepare(private, rotate_nodes=rotate_nodes, rotate_mcp=rotate_mcp)
        print("部署配置有效，未写入文件或启动服务")
        return
    script = reporter_bytes(PROJECT)
    with deployment_lock(root):
        config = settings.prepare(
            private, rotate_nodes=rotate_nodes, rotate_mcp=rotate_mcp
        )
        config.write(private)
        private_write(root / "agent.py", script)
        print(
            f"已准备 {len(settings.nodes)} 台节点的配置和上报程序，目录 {root}",
            flush=True,
        )
        if not prepare_only:
            supervise(settings, root, database)
