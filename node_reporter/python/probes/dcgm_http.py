"""Bound a local DCGM scrape by total time and total response size."""

import io
import re
import time
from http.client import HTTPConnection, HTTPException
from urllib.error import HTTPError, URLError
from urllib.request import HTTPHandler, ProxyHandler, Request, build_opener

from probes.common import NoRedirect
from probes.gpu_config import GPU_CONFIG_ERROR, validate_gpu_config

DCGM_MAX_BYTES = 2 * 1024 * 1024


def _deadline_left(deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise OSError("DCGM request deadline exceeded")
    return remaining


class _DeadlineReader(io.RawIOBase):
    """Set the remaining whole-request budget before *every* raw socket read."""

    def __init__(self, stream, sock, deadline):
        self.stream, self.sock, self.deadline = stream, sock, deadline

    def readable(self):
        return True

    def readinto(self, buffer):
        self.sock.settimeout(_deadline_left(self.deadline))
        size = self.stream.readinto(buffer)
        _deadline_left(self.deadline)
        return size

    def close(self):
        try:
            self.stream.close()
        finally:
            super().close()


class _DeadlineSocket:
    def __init__(self, sock, deadline):
        self.sock, self.deadline = sock, deadline

    def __getattr__(self, name):
        return getattr(self.sock, name)

    def sendall(self, data):
        self.sock.settimeout(_deadline_left(self.deadline))
        return self.sock.sendall(data)

    def makefile(self, mode):
        # Use an unbuffered SocketIO: a buffered read could do many receives
        # with the same timeout. This also bounds headers and chunk framing.
        raw = self.sock.makefile(mode, buffering=0)
        return io.BufferedReader(_DeadlineReader(raw, self.sock, self.deadline))


class _DeadlineHTTPConnection(HTTPConnection):
    def __init__(self, host, deadline, **kwargs):
        self.deadline = deadline
        super().__init__(host, **kwargs)

    def connect(self):
        self.timeout = min(self.timeout, _deadline_left(self.deadline))
        super().connect()
        self.sock = _DeadlineSocket(self.sock, self.deadline)


class _DeadlineHTTPHandler(HTTPHandler):
    def __init__(self, deadline):
        self.deadline = deadline
        super().__init__()

    def http_open(self, request):
        def connection(host, **kwargs):
            return _DeadlineHTTPConnection(host, self.deadline, **kwargs)

        return self.do_open(connection, request)


def read_dcgm_metrics(config):
    """Read one bounded UTF-8 scrape from an already running local exporter."""
    config = validate_gpu_config(config)
    if config["provider"] != "dcgm":
        raise ValueError(GPU_CONFIG_ERROR)
    deadline = time.monotonic() + config["timeout"]
    try:
        opener = build_opener(
            ProxyHandler({}), NoRedirect(), _DeadlineHTTPHandler(deadline)
        )
        request = Request(
            config["url"],
            headers={"Accept": "text/plain", "Accept-Encoding": "identity"},
            method="GET",
        )
        with opener.open(request, timeout=config["timeout"]) as response:
            if (
                response.status != 200
                or response.headers.get("Content-Encoding", "identity") != "identity"
            ):
                raise ValueError("DCGM response invalid")
            length = response.headers.get("Content-Length")
            if length is not None and (
                not re.fullmatch(r"[0-9]{1,10}", length) or int(length) > DCGM_MAX_BYTES
            ):
                raise ValueError("DCGM response too large")
            body = bytearray()
            while True:
                _deadline_left(deadline)
                chunk = response.read(min(65536, DCGM_MAX_BYTES + 1 - len(body)))
                _deadline_left(deadline)
                if not chunk:
                    break
                body.extend(chunk)
                if len(body) > DCGM_MAX_BYTES:
                    raise ValueError("DCGM response too large")
            if length is not None and len(body) != int(length):
                raise ValueError("DCGM response incomplete")
            return body.decode("utf-8")
    except HTTPError as exc:
        # opener.open raised before entering the response context manager.
        exc.close()
        raise ValueError("DCGM metrics unavailable") from None
    except (OSError, ValueError, HTTPException, URLError):
        # Never expose an exporter response body, URL or underlying exception.
        raise ValueError("DCGM metrics unavailable") from None
