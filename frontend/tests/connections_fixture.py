"""Loopback-only browser fixture: two independent centers and two static hosts."""

import asyncio
import json
import signal
import sys
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from monitor.models import Host
from monitor.server import MonitorServer
from monitor.service import MonitoringService
from monitor.store import Store

from project_tools.frontend import export_frontend

TOKENS = {
    "a": "connections-fixture-viewer-a-not-a-real-secret",
    "b": "connections-fixture-viewer-b-not-a-real-secret",
}
root = Path(sys.argv[1])
summary = {
    "leaked_other_backend_tokens": 0,
    "backend_cookie_leaks": 0,
    "requests": {"a": 0, "b": 0},
    "delay_a": False,
}


class Static(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == "/_test/summary":
            body = json.dumps(summary).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/_test/delay-a":
            summary["delay_a"] = True
            self.send_response(204)
            self.end_headers()
        else:
            super().do_GET()


class Audit:
    def __init__(self, app, name):
        self.app, self.name = app, name

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            headers = dict(scope["headers"])
            if b"fixture_cookie=" in headers.get(b"cookie", b""):
                summary["backend_cookie_leaks"] += 1
            other = TOKENS["b" if self.name == "a" else "a"]
            if headers.get(b"authorization") == ("Bearer " + other).encode():
                summary["leaked_other_backend_tokens"] += 1
            summary["requests"][self.name] += 1
            if (
                self.name == "a"
                and scope["path"] == "/api/overview"
                and summary["delay_a"]
            ):
                summary["delay_a"] = False
                await asyncio.sleep(3)
        await self.app(scope, receive, send)


def static(directory):
    return ThreadingHTTPServer(
        ("127.0.0.1", 0),
        lambda *args, **kwargs: Static(*args, directory=str(directory), **kwargs),
    )


def url(server):
    return "http://127.0.0.1:" + str(server.server_port)


def main():
    dynamic = static(root / "dynamic")
    fixed = static(root / "fixed")
    servers, threads = [dynamic, fixed], []
    try:
        backends = {}
        for name, token in TOKENS.items():
            store = Store(root / (name + ".sqlite3"))
            service = MonitoringService(
                [Host(name + "-only", "192.0.2.1")],
                store,
                credentials={name + "-only": "fixture-node-" + name},
            )
            server = MonitorServer(
                ("127.0.0.1", 0),
                service,
                token,
                cors_origins=[url(dynamic), url(fixed)],
            )
            server.app.add_middleware(Audit, name=name)
            servers.append(server)
            backends[name] = url(server)
        export_frontend(
            root / "dynamic",
            {
                "apiBaseUrl": backends["a"],
                "allowBackendSwitch": True,
                "allowedBackendUrls": list(backends.values()),
            },
        )
        export_frontend(root / "fixed", {"apiBaseUrl": backends["a"]})
        for server in servers:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            threads.append(thread)
        print(
            json.dumps(
                {
                    "dynamic": url(dynamic),
                    "fixed": url(fixed),
                    "backends": backends,
                    "tokens": TOKENS,
                }
            ),
            flush=True,
        )
        stopped = threading.Event()
        for signum in (signal.SIGTERM, signal.SIGINT):
            signal.signal(signum, lambda *_: stopped.set())
        stopped.wait()
    finally:
        for server in reversed(servers):
            server.shutdown()
            server.server_close()
        for thread in threads:
            thread.join(5)


if __name__ == "__main__":
    main()
