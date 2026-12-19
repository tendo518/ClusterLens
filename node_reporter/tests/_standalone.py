"""Test exactly what is shipped to nodes without loading any center dependencies."""

import atexit
import importlib.util
import tempfile
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


builder = load_module("builder", PROJECT / "project_tools/reporter.py")
_directory = tempfile.TemporaryDirectory()
atexit.register(_directory.cleanup)
REPORTER = Path(_directory.name) / "agent.py"
REPORTER.write_bytes(builder.reporter_bytes(PROJECT))
agent = load_module("standalone_reporter_test", REPORTER)
