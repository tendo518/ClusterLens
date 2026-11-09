"""Opt-in exact-origin CORS, exclusively for the read-only viewer API."""

from fastapi import FastAPI
from starlette.middleware.cors import CORSMiddleware

VIEWER_PATHS = {b"/api/overview", b"/api/history", b"/api/export.csv", b"/api/runtime"}


class ViewerAPI(FastAPI):
    """Keep a real FastAPI app/routes, with CORS outside its error handlers."""

    def __init__(self, *args, cors_origins=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.viewer_origins = cors_origins

    def build_middleware_stack(self):
        stack = super().build_middleware_stack()
        return ViewerCORS(stack, self.viewer_origins) if self.viewer_origins else stack


class ViewerCORS:
    def __init__(self, app, origins):
        self.app = app
        self.cors = CORSMiddleware(
            app,
            allow_origins=origins,
            allow_methods=["GET", "HEAD"],
            allow_headers=["Authorization"],
            allow_credentials=False,
            expose_headers=["Content-Disposition"],
            max_age=600,
        )

    async def __call__(self, scope, receive, send):
        path = scope.get("raw_path", scope.get("path", "").encode("utf-8"))
        target = (
            self.cors if scope["type"] == "http" and path in VIEWER_PATHS else self.app
        )
        await target(scope, receive, send)
