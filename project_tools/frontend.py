"""Export prepared frontend assets as a standalone, credential-free static site."""

import html
import json
import os
import shutil
import tempfile
from pathlib import Path

from monitor.api.app import SECURITY_HEADERS
from monitor.frontend import parse_frontend
from monitor.ui import favicon, icon_bytes, parse_ui, render_page

from .assets import PROJECT, public_files, verify_receipt


def export_frontend(output, config=None, ui=None, *, frontend=None, project=PROJECT):
    config = parse_frontend({} if config is None else config)
    ui = parse_ui({} if ui is None else ui)
    assets = public_files(frontend or Path(project) / "frontend/dist")
    verify_receipt(Path(project) / "frontend", assets)
    if config["allowBackendSwitch"]:
        connections = config["allowedBackendUrls"] or ["http:", "https:"]
    else:
        connections = [config["apiBaseUrl"]] if config["apiBaseUrl"] else []
    csp = SECURITY_HEADERS["Content-Security-Policy"].replace(
        "connect-src 'self'", "connect-src " + " ".join(["'self'", *connections])
    )
    # frame-ancestors is only effective in an HTTP response header.
    meta_csp = csp.replace("frame-ancestors 'none'; ", "")
    page = render_page(assets["index.html"].decode(), ui).decode()
    page = page.replace(
        "<head>",
        '<head>\n  <meta name="referrer" content="no-referrer">\n  <meta http-equiv="Content-Security-Policy" content="'
        + html.escape(meta_csp, quote=True)
        + '">',
        1,
    )
    assets["index.html"] = page.encode()
    assets["favicon.svg"] = favicon(ui)
    if ui["icon"] is not None:
        assets["brand-icon.png"] = icon_bytes(ui["icon"])
    assets["clusterlens-config.json"] = (
        json.dumps(config, ensure_ascii=False, indent=2) + "\n"
    ).encode()
    headers = {**SECURITY_HEADERS, "Content-Security-Policy": csp}
    assets["_headers"] = (
        "/*\n"
        + "".join("  " + key + ": " + value + "\n" for key, value in headers.items())
    ).encode()
    output = Path(output).expanduser().absolute()
    if (
        output.exists()
        or output.is_symlink()
        or any(parent.is_symlink() for parent in output.parents)
    ):
        raise ValueError("独立前端输出必须是不存在的目录，且不得经过符号链接")
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix=".frontend-", dir=output.parent))
    try:
        for name, content in assets.items():
            target = temporary / name
            target.parent.mkdir(parents=True, exist_ok=True)
            parent = target.parent
            while parent != temporary:
                parent.chmod(0o755)
                parent = parent.parent
            target.write_bytes(content)
            target.chmod(0o644)
        temporary.chmod(0o755)
        os.rename(temporary, output)
    finally:
        if temporary.exists():
            shutil.rmtree(temporary)
    return config
