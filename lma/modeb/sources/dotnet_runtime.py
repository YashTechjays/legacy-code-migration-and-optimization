"""Legacy runtime for .NET Core 3.1 / .NET 5-9 web apps (B2 recording), all in Docker:

    restore   pinned SDK image, the only step with network (NuGet), project copied to a
              scratch folder (the client's checkout is mounted read-only, never written)
    build     same image, `dotnet publish --no-restore`, `--network none`; the copied source
              is deleted afterwards and configuration files in the output are scrubbed
              (connection strings and secret-looking values replaced by a stand-in)
    run       pinned ASP.NET Core runtime image, `--network none`, on 127.0.0.1 inside the
              container; the database is the Mode B MariaDB over its unix socket, injected
              as ConnectionStrings__<name> environment variables (ASP.NET Core config)

.NET Framework apps need Windows: not run here (gated by the source adapter).
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from lma.modeb.spec import EndpointSpec
from lma.modeb.stack import SOCKET_DIR, Stack, StackError, docker

NUGET_CACHE = "lma-nuget-cache"  # docker volume: packages, shared between builds
STAND_IN = "lma-stand-in"
_SECRET_KEY = re.compile(r"password|passwd|pwd|secret|token|apikey|api_key|credential", re.I)
_SKIP = {"bin", "obj", ".git", ".vs", "node_modules"}


def web_project(root: Path, file: str) -> Path | None:
    """The .csproj nearest above `file` that is a web project (Sdk Microsoft.NET.Sdk.Web)."""
    d = (root / file).parent
    while True:
        for p in sorted(d.glob("*.csproj")):
            if "Microsoft.NET.Sdk.Web" in p.read_text(encoding="utf-8-sig", errors="replace"):
                return p
        if d == root or root not in d.parents:
            return None
        d = d.parent


def assembly_name(csproj: Path) -> str:
    m = re.search(r"<AssemblyName>\s*([^<]+?)\s*<", csproj.read_text(encoding="utf-8-sig"))
    return m.group(1) if m else csproj.stem


def tfm(csproj: Path) -> str | None:
    m = re.search(r"<TargetFrameworks?>\s*([^<;]+)", csproj.read_text(encoding="utf-8-sig"))
    return m.group(1).strip() if m else None


def source_hash(root: Path, extra: str) -> str:
    h = hashlib.sha256(extra.encode())
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        if p.is_file() and not _SKIP & set(rel.parts):
            h.update(rel.as_posix().encode() + b"\0" + p.read_bytes())
    return h.hexdigest()


def scrub_config(out: Path) -> list[str]:
    """Replace connection strings and secret-looking values in the published config files.
    Returns the keys replaced (names only, never values)."""
    replaced: list[str] = []

    def walk(v: Any, path: str, under_cs: bool) -> Any:
        if isinstance(v, dict):
            return {k: walk(x, f"{path}:{k}", under_cs or k == "ConnectionStrings")
                    for k, x in v.items()}  # fmt: skip
        if isinstance(v, str) and (under_cs or _SECRET_KEY.search(path.rsplit(":", 1)[-1])):
            replaced.append(path.lstrip(":"))
            return STAND_IN
        return v

    for p in sorted(out.glob("appsettings*.json")) + sorted(out.glob("*.config")):
        if p.suffix == ".config":  # web.config from publish: no secrets expected; drop it
            p.unlink()
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError:
            p.unlink()  # unreadable: never keep it
            replaced.append(f"{p.name} (removed, not JSON)")
            continue
        p.write_text(json.dumps(walk(data, "", False), indent=2))
    return replaced


@dataclass
class DotnetBuild:
    ok: bool
    out: Path
    dll: str
    sdk: str
    seconds: float = 0.0
    cached: bool = False
    log: str = ""
    scrubbed: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "dll": self.dll, "sdk": self.sdk, "seconds": self.seconds,
                "cached": self.cached, "scrubbed_keys": self.scrubbed,
                "log": self.log[-1500:]}  # fmt: skip


def build(root: Path, csproj: Path, sdk: str, work: Path) -> DotnetBuild:
    """Restore (network) then publish (no network) into work/<hash>/out. Cached by source
    hash + SDK image."""
    rel = csproj.relative_to(root).as_posix()
    key = source_hash(root, f"{sdk}|{rel}")[:16]
    base = (work / key).resolve()
    out = base / "out"
    dll = assembly_name(csproj) + ".dll"
    if (base / "ok.json").is_file() and (out / dll).is_file():
        meta = json.loads((base / "ok.json").read_text())
        return DotnetBuild(True, out, dll, sdk, cached=True, scrubbed=meta.get("scrubbed", []))
    if base.exists():
        shutil.rmtree(base)
    base.mkdir(parents=True)
    t0 = time.monotonic()
    common = ["run", "--rm", "--memory", "2g", "-v", f"{root.resolve()}:/src:ro", "-v",
              f"{base}:/work", "-v", f"{NUGET_CACHE}:/root/.nuget/packages",
              "-e", "DOTNET_CLI_TELEMETRY_OPTOUT=1", "-e", "DOTNET_NOLOGO=1"]  # fmt: skip
    skip = " ".join(f"-not -path '*/{d}/*'" for d in sorted(_SKIP))
    restore = (
        "mkdir -p /work/src && cd /src && "
        f"find . -type f {skip} -exec cp --parents {{}} /work/src/ \\; && "
        f"cd /work/src && dotnet restore '{rel}' --nologo"
    )
    publish = (
        f"cd /work/src && dotnet publish '{rel}' -c Release --no-restore -o /work/out --nologo; "
        "rc=$?; rm -rf /work/src; exit $rc"
    )
    log = ""
    try:
        log += docker([*common, sdk, "sh", "-c", restore], timeout=900)
        log += docker([*common, "--network", "none", sdk, "sh", "-c", publish], timeout=900)
    except StackError as e:
        shutil.rmtree(base / "src", ignore_errors=True)
        return DotnetBuild(False, out, dll, sdk, round(time.monotonic() - t0, 1), log=str(e))
    finally:
        shutil.rmtree(base / "src", ignore_errors=True)
    if not (out / dll).is_file():
        return DotnetBuild(False, out, dll, sdk, round(time.monotonic() - t0, 1),
                           log=log + f"\n{dll} not in the publish output")  # fmt: skip
    scrubbed = scrub_config(out)
    (base / "ok.json").write_text(json.dumps({"sdk": sdk, "project": rel, "scrubbed": scrubbed}))
    return DotnetBuild(True, out, dll, sdk, round(time.monotonic() - t0, 1), log=log[-3000:],
                       scrubbed=scrubbed)  # fmt: skip


@dataclass
class DotnetRuntime:
    """Runs the published app for one recording (Harness.record_runtime)."""

    image: str  # ASP.NET Core runtime image (pinned)
    built: DotnetBuild
    connections: list[str]  # connection string names the code reads
    database: str
    port: int = 8001  # same port as the migrated app: absolute URLs (Location) compare equal

    def env(self) -> dict[str, str]:
        cs = f"Server={SOCKET_DIR}/mysqld.sock;Protocol=Unix;Database={self.database};User ID=root"
        env = {"ASPNETCORE_URLS": f"http://127.0.0.1:{self.port}",
               "ASPNETCORE_ENVIRONMENT": "Production", "DOTNET_CLI_TELEMETRY_OPTOUT": "1",
               "TZ": "UTC"}  # fmt: skip
        for name in self.connections:
            env[f"ConnectionStrings__{name}"] = cs
        return env

    def start(self, stack: Stack, spec: EndpointSpec, work: Path) -> str:
        work.mkdir(parents=True, exist_ok=True)
        return stack.start_dotnet(self.image, self.built.out, self.built.dll, self.env(),
                                  port=self.port)  # fmt: skip

    def errors(self, stack: Stack, app: str, work: Path) -> str:
        return stack.logs(app)
