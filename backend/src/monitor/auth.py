"""Node identity policy. Authentication never trusts a mode from the wire."""

import hmac
from dataclasses import dataclass, field
from typing import Literal, get_args

NodeAuth = Literal["bearer", "hmac-sha256"]
NODE_AUTH_MODES = get_args(NodeAuth)


class NodeAuthenticationError(PermissionError):
    """The credential does not identify the reporting node."""


def matches_bearer(token, header):
    return (
        bool(token)
        and isinstance(header, str)
        and hmac.compare_digest(("Bearer " + token).encode(), header.encode())
    )


@dataclass(frozen=True)
class NodeCredential:
    token: str = field(repr=False)
    mode: NodeAuth = "bearer"

    def matches(self, header, body, path):
        if self.mode == "bearer":
            return matches_bearer(self.token, header)
        if (
            self.mode != "hmac-sha256"
            or not self.token
            or not isinstance(header, str)
            or body is None
            or path not in ("/api/node/report", "/api/agent/report")
        ):
            return False
        # Sign the exact body, including host, collected_at and report_id. The
        # normal freshness and durable ordering checks apply after verification.
        mac = hmac.new(self.token.encode(), digestmod="sha256")
        mac.update(f"ClusterLens/1\nPOST\n{path}\n".encode())
        mac.update(body)
        expected = "ClusterLens-HMAC-SHA256 " + mac.hexdigest()
        return hmac.compare_digest(expected.encode(), header.encode())


class NodeAuthenticator:
    def __init__(self, credentials):
        # String values support callers embedding the original Bearer service.
        self._keys = {
            name: NodeCredential(key) if isinstance(key, str) else key
            for name, key in credentials.items()
        }

    def verify(self, payload, header, body, path):
        name = payload.get("host") if isinstance(payload, dict) else None
        key = self._keys.get(name) if isinstance(name, str) else None
        if not key or not key.matches(header, body, path):
            raise NodeAuthenticationError("无效的节点上报身份")

    def uses_token(self, token):
        return any(key.token == token for key in self._keys.values())
