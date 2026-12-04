"""Smoke test: every package in the documented layout imports cleanly."""

import importlib

import pytest

PACKAGES = [
    "lma",
    "lma.ingest",
    "lma.adapters",
    "lma.adapters.php",
    "lma.adapters.dotnet",
    "lma.adapters.sql",
    "lma.graph",
    "lma.envresolver",
    "lma.summarise",
    "lma.agents",
    "lma.mcp_server",
    "lma.gateway",
    "lma.api",
    "lma.evals",
    "lma.paths",
    "lma.targets",
]


@pytest.mark.parametrize("name", PACKAGES)
def test_package_imports(name: str) -> None:
    assert importlib.import_module(name) is not None
