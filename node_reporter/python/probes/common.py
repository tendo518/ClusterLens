"""Small shared I/O helpers. No configuration or sampling state."""

import os
import pwd
from urllib.request import HTTPRedirectHandler


def read_text(path):
    with open(path, "r", encoding="utf-8", errors="replace") as stream:
        return stream.read()


def process_user(pid):
    try:
        name = pwd.getpwuid(os.stat("/proc/" + str(pid)).st_uid).pw_name
        return name[:255] if name and name.isprintable() else None
    except (OSError, KeyError):
        return None


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Never forward a node credential to a redirect target.
        return None
