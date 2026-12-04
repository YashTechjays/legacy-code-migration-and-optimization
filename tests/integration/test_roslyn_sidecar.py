"""Needs the sidecar image (`make roslyn`). Runs Roslyn on the .NET fixture for real and
checks the recorded output used by the unit tests is still what the sidecar produces."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from lma.adapters.dotnet.sidecar import run_sidecar

pytestmark = pytest.mark.integration
FIXTURE = Path(__file__).parents[1] / "fixtures" / "dotnet"


def _image_exists(image: str) -> bool:
    try:
        out = subprocess.run(["docker", "image", "inspect", image],  # noqa: S603,S607
                             capture_output=True, check=False, timeout=30)  # fmt: skip
    except (OSError, subprocess.TimeoutExpired):
        return False
    return out.returncode == 0


@pytest.mark.skipif(not _image_exists("lma-roslyn:1"), reason="run `make roslyn` first")
def test_sidecar_output_matches_recording() -> None:
    live = run_sidecar(FIXTURE / "legacy-orders")
    golden = json.loads((FIXTURE / "legacy-orders.sidecar.json").read_text())
    assert live == golden, "sidecar output changed: re-record with `make roslyn-fixture`"
