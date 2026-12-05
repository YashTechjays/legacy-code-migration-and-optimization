"""NuGet packages for semantic analysis: restore (network, opt-in) and lookup (offline).

`lma fetch --packages` downloads the packages a .NET repo's projects declare into
`<workspace>/<project>/packages/<id>.<version>/`, keeping only `lib/`. That is the one step
that touches the network, and only the configured NuGet feed (nuget.org by default; a client
would point `LMA_NUGET_URL` at its internal mirror). Analysis then mounts the folder
read-only into the sidecar, which runs with --network none.
"""

from __future__ import annotations

import io
import re
import urllib.parse
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

DEFAULT_FEED = "https://api.nuget.org/v3-flatcontainer"
MAX_PACKAGE_BYTES = 200 * 1024 * 1024
TIMEOUT_S = 60
# lib/ folders that compile against .NET Framework 4.8, best first
FRAMEWORK_LIBS = [
    "net48",
    "net472",
    "net471",
    "net47",
    "net462",
    "net461",
    "net46",
    "net452",
    "net451",
    "net45",
    "net403",
    "net40",
    "net35",
    "net20",
    "netstandard2.0",
    "netstandard1.6",
    "netstandard1.3",
    "netstandard1.1",
    "netstandard1.0",
]
_PORTABLE = re.compile(r"^(netstandard2\.[01]|netcoreapp\d|net[5-9]\.0|net1\d\.0)", re.I)
_SAFE = re.compile(r"^[A-Za-z0-9_.+-]+$")


def normalize_version(version: str) -> str:
    """NuGet's normalised form: 1.02.0.0 -> 1.2.0, build metadata dropped, lower case."""
    core, _, pre = version.split("+")[0].partition("-")
    parts = [str(int(x)) if x.isdigit() else x for x in core.split(".")]
    while len(parts) > 3 and parts[-1] == "0":
        parts.pop()
    while len(parts) < 3:
        parts.append("0")
    return (".".join(parts) + (f"-{pre}" if pre else "")).lower()


def package_dir(packages_dir: Path, pkg_id: str, version: str) -> Path | None:
    d = packages_dir / f"{pkg_id.lower()}.{normalize_version(version)}"
    return d if d.is_dir() else None


def _lib_dirs(pkg: Path) -> dict[str, Path]:
    lib = pkg / "lib"
    if not lib.is_dir():
        return {}
    out = {}
    for d in lib.iterdir():
        if d.is_dir():
            # portable-net45+win8 style folders: take the first member
            out[d.name.lower().split("+")[0].removeprefix("portable-")] = d
    return out


def best_lib(pkg: Path) -> tuple[str, list[Path]] | None:
    """(folder, DLLs) to compile a .NET Framework 4.8 project against; None if none fits.
    A package with only root lib/*.dll counts as 'lib'."""
    dirs = _lib_dirs(pkg)
    for fw in FRAMEWORK_LIBS:
        if fw in dirs:
            dlls = sorted(dirs[fw].glob("*.dll"))
            if dlls:
                return fw, dlls
    root = sorted((pkg / "lib").glob("*.dll")) if (pkg / "lib").is_dir() else []
    return ("lib", root) if root else None


def is_portable(pkg: Path) -> bool:
    """Ships a build that runs on .NET 10 (netstandard2.x, netcoreapp, net5+)."""
    return any(_PORTABLE.match(name) for name in _lib_dirs(pkg))


@dataclass
class RestoreResult:
    restored: list[str]
    already: list[str]
    failed: dict[str, str]


def restore(
    packages: set[tuple[str, str]], packages_dir: Path, feed: str = DEFAULT_FEED
) -> RestoreResult:
    """Download each (id, version) once and unpack its lib/ folder. Never runs package code."""
    if not feed.startswith("https://"):
        raise ValueError("NuGet feed must be https")
    res = RestoreResult([], [], {})
    packages_dir.mkdir(parents=True, exist_ok=True)
    for pkg_id, version in sorted(packages, key=lambda x: (x[0].lower(), x[1])):
        label = f"{pkg_id} {version}"
        if not _SAFE.match(pkg_id) or not _SAFE.match(version):
            res.failed[label] = "unsafe package id or version"
            continue
        low, ver = pkg_id.lower(), normalize_version(version)
        dest = packages_dir / f"{low}.{ver}"
        if dest.is_dir():
            res.already.append(label)
            continue
        url = f"{feed.rstrip('/')}/{low}/{ver}/{low}.{ver}.nupkg"
        try:
            with urllib.request.urlopen(url, timeout=TIMEOUT_S) as r:  # noqa: S310 - https only
                data = r.read(MAX_PACKAGE_BYTES + 1)
        except OSError as e:
            res.failed[label] = str(e)[:200]
            continue
        if len(data) > MAX_PACKAGE_BYTES:
            res.failed[label] = "package larger than the size cap"
            continue
        try:
            _unpack_lib(data, dest)
        except (zipfile.BadZipFile, ValueError) as e:
            res.failed[label] = f"bad package: {e}"
            continue
        res.restored.append(label)
    return res


def _unpack_lib(data: bytes, dest: Path) -> None:
    tmp = dest.with_name(dest.name + ".partial")
    tmp.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for info in z.infolist():
            name = urllib.parse.unquote(info.filename).replace("\\", "/")
            parts = name.split("/")
            if parts[0].lower() != "lib" or info.is_dir() or ".." in parts or name.startswith("/"):
                continue
            out = tmp.joinpath(*[p for p in parts if p])
            if tmp.resolve() not in out.resolve().parents:
                raise ValueError(f"unsafe path in package: {name}")
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(z.read(info))
    (tmp / "lib").mkdir(exist_ok=True)
    tmp.rename(dest)
