"""Load center configuration without creating state, databases, or listeners."""

from pathlib import Path

from .auth import NodeCredential
from .json_input import decode_json
from .models import Host
from .schemas.common import valid_token, validate
from .schemas.config import CONFIG_VERSION, ServerConfig

__all__ = [
    "CONFIG_VERSION",
    "ServerConfig",
    "load_config",
    "parse_config",
    "valid_token",
]


def load_config(path):
    return parse_config(decode_json(Path(path).read_bytes()))


def parse_config(config):
    model = validate(ServerConfig, config)
    hosts = [Host(h.name, h.address, groups=tuple(h.groups)) for h in model.hosts]
    credentials = {h.name: NodeCredential(h.agent_token, h.auth) for h in model.hosts}
    # Preserve optional/unknown fields and omission in generated configurations.
    return config, hosts, credentials
