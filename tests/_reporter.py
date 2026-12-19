"""Load the independently shipped Python script for cross-component tests."""

from node_reporter.tests._standalone import REPORTER
from node_reporter.tests._standalone import agent as remote_probe

__all__ = ["REPORTER", "remote_probe"]
