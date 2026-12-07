"""Runs the Roslyn sidecar (infra/sidecars/roslyn) on one repo and returns its JSON.

Default: the `lma-roslyn:2` Docker image (LMA_ROSLYN_IMAGE), with the repo mounted read-only
and no network:
    docker run --rm --pull never --network none -v <repo>:/src:ro lma-roslyn:2 /src
Semantic mode (per-project compilations with real references; see projects.semantic_plan):
    docker run -i ... -v <repo>:/src:ro [-v <packages>:/pkgs:ro] lma-roslyn:2 --plan < plan
Protocol 2 (image tag 2): one entry per overload with its `signature`; call targets are
overload ids "Ns.Type::Method(int,string)". A protocol-1 image is refused.
`LMA_ROSLYN_CMD` can name a local command instead (e.g. a published `lma-roslyn` binary);
the repo path is appended as its last argument. Build the image with `make roslyn`.
"""

from __future__ import annotations

import json
import shlex
import shutil
import subprocess
from pathlib import Path
from typing import Any

PROTOCOL_VERSION = 2
DEFAULT_IMAGE = "lma-roslyn:2"
TIMEOUT_S = 900


class SidecarUnavailable(RuntimeError):
    """The sidecar could not run. Ingest goes on and reports the repo as not parsed."""


def sidecar_command(root: Path, image: str, cmd: str | None) -> list[str]:
    if cmd:
        return [*shlex.split(cmd), str(root)]
    # --pull never: a missing image is a local build step, never a registry download
    return ["docker", "run", "--rm", "--pull", "never", "--network", "none",
            "-v", f"{root}:/src:ro", image, "/src"]  # fmt: skip


def semantic_command(root: Path, packages_dir: Path | None, image: str) -> list[str]:
    mounts = ["-v", f"{root}:/src:ro"]
    if packages_dir is not None:
        mounts += ["-v", f"{packages_dir}:/pkgs:ro"]
    return ["docker", "run", "-i", "--rm", "--pull", "never", "--network", "none", *mounts,
            image, "--plan"]  # fmt: skip


def default_image() -> str:
    """The configured image (LMA_ROSLYN_IMAGE), else DEFAULT_IMAGE."""
    from lma.config import get_settings  # local: keeps the adapter importable without settings

    return get_settings().lma_roslyn_image or DEFAULT_IMAGE


def run_sidecar(root: Path, image: str | None = None, cmd: str | None = None) -> dict[str, Any]:
    image = image or default_image()
    return _run(sidecar_command(root.resolve(), image, cmd), image)


def run_semantic(root: Path, plan: dict[str, Any], packages_dir: Path | None = None,
                 image: str | None = None) -> dict[str, Any]:  # fmt: skip
    """Semantic mode. `plan` uses the container paths (/src, /pkgs, /refs)."""
    image = image or default_image()
    pkgs = packages_dir.resolve() if packages_dir is not None and packages_dir.is_dir() else None
    argv = semantic_command(root.resolve(), pkgs, image)
    data = _run(argv, image, stdin=json.dumps(plan).encode())
    if data.get("mode") != "semantic":
        raise SidecarUnavailable("sidecar has no semantic mode: rebuild it with `make roslyn`")
    return data


def image_id(image: str) -> str | None:
    """The local image's content id (changes on every `make roslyn`), or None if unknown."""
    if shutil.which("docker") is None:
        return None
    try:
        out = subprocess.run(  # noqa: S603 - fixed docker argv, no shell
            ["docker", "image", "inspect", "--format", "{{.Id}}", image],  # noqa: S607
            capture_output=True, text=True, timeout=30, check=False,
        )  # fmt: skip
    except (OSError, subprocess.TimeoutExpired):
        return None
    return out.stdout.strip() or None if out.returncode == 0 else None


def _run(argv: list[str], image: str, stdin: bytes | None = None) -> dict[str, Any]:
    if shutil.which(argv[0]) is None:
        raise SidecarUnavailable(f"{argv[0]!r} not found: install Docker, or set LMA_ROSLYN_CMD")
    try:
        out = subprocess.run(argv, input=stdin, capture_output=True, timeout=TIMEOUT_S,  # noqa: S603
                             check=False)  # fmt: skip
    except subprocess.TimeoutExpired as e:
        raise SidecarUnavailable(f"Roslyn sidecar timed out after {TIMEOUT_S}s") from e
    if out.returncode != 0:
        err = out.stderr.decode(errors="replace").strip()[-400:]
        if "No such image" in err or "Unable to find image" in err or "pull" in err:
            err = f"image {image} not built: run `make roslyn`"
        raise SidecarUnavailable(f"Roslyn sidecar failed: {err}")
    try:
        data: dict[str, Any] = json.loads(out.stdout)
    except json.JSONDecodeError as e:
        raise SidecarUnavailable(f"Roslyn sidecar printed invalid JSON: {e}") from e
    if data.get("version") != PROTOCOL_VERSION:
        raise SidecarUnavailable(
            f"sidecar protocol {data.get('version')}, expected {PROTOCOL_VERSION}: `make roslyn`"
        )
    return data
