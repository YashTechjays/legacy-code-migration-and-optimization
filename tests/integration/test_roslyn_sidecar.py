"""Needs the sidecar image (`make roslyn`). Runs Roslyn on the .NET fixture for real and
checks the recorded output used by the unit tests is still what the sidecar produces."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from lma.adapters.dotnet.sidecar import default_image, run_sidecar

pytestmark = pytest.mark.integration
FIXTURE = Path(__file__).parents[1] / "fixtures" / "dotnet"


def _image_exists(image: str) -> bool:
    try:
        out = subprocess.run(["docker", "image", "inspect", image],  # noqa: S603,S607
                             capture_output=True, check=False, timeout=30)  # fmt: skip
    except (OSError, subprocess.TimeoutExpired):
        return False
    return out.returncode == 0


@pytest.mark.skipif(not _image_exists(default_image()), reason="run `make roslyn` first")
def test_sidecar_output_matches_recording() -> None:
    live = run_sidecar(FIXTURE / "legacy-orders")
    golden = json.loads((FIXTURE / "legacy-orders.sidecar.json").read_text())
    assert live == golden, "sidecar output changed: re-record with `make roslyn-fixture`"


@pytest.mark.skipif(not _image_exists(default_image()), reason="run `make roslyn` first")
def test_semantic_mode_matches_recording() -> None:
    """Per-project compilations with real references, no network, repo mounted read-only."""
    import sys

    sys.path.insert(0, str(FIXTURE))
    from record_semantic import record  # type: ignore[import-not-found]

    golden = json.loads((FIXTURE / "legacy-solution.semantic.json").read_text())
    assert json.loads(json.dumps(record(), sort_keys=True)) == golden, (
        "semantic output changed: re-record with `make roslyn-fixture`"
    )


def test_semantic_command_is_offline_and_read_only(tmp_path: Path) -> None:
    from lma.adapters.dotnet.sidecar import semantic_command

    argv = semantic_command(Path("/repo"), tmp_path, default_image())
    assert argv[argv.index("--network") + 1] == "none"
    assert "/repo:/src:ro" in argv and f"{tmp_path}:/pkgs:ro" in argv


def test_upper_case_extension_is_csharp(tmp_path: Path) -> None:
    # MSBuild on Windows compiles Foo.CS; Orchard.Blogs has four such files
    (tmp_path / "A.CS").write_text("namespace U { class A { void M() { N(); } void N() {} } }\n")
    out = run_sidecar(tmp_path)
    assert [f["path"] for f in out["files"]] == ["A.CS"]
