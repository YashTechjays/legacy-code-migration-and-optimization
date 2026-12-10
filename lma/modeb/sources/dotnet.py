""".NET source adapter (B2 .NET -> FastAPI).

Specs for every ASP.NET (Core) endpoint in the graph. Recording needs the legacy app to run:
  - .NET Core 3.1 / .NET 5-9 with a pinned runtime in the catalogue: built and run in
    Docker on Linux (lma.modeb.sources.dotnet_runtime) against the Mode B MariaDB
  - .NET Framework: needs the Windows host. Without one (the default): specs only, every
    endpoint gated, nothing marked verified. With `--windows-host` and a configured host:
    built and served under IIS on the VM (lma.modeb.sources.netfx_runtime); an app on
    SQL Server runs against its own database on the VM, which is then the sandbox
    (lma.modeb.sqlserver); other database engines are gated there
  - a database provider other than MySQL / MariaDB (SQL Server, PostgreSQL, ...): gated,
    the sandbox database is MariaDB only
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar

from lma.envresolver.resolve import core_entry, resolve_repo
from lma.ingest.manifest import Manifest, RepoSpec
from lma.ir import IRGraph
from lma.modeb import antiforgery
from lma.modeb.prompts import B2_VERSION
from lma.modeb.sources.base import Log, Prepared
from lma.modeb.sources.dotnet_runtime import DotnetRuntime, build, tfm, web_project
from lma.modeb.sources.dotnet_spec import (
    build_dotnet_spec,
    connection_names,
    database_name,
    dotnet_endpoints,
    make_dotnet_cases,
)
from lma.modeb.sources.netfx_runtime import NetfxRuntime, netfx_web_project, solution_for
from lma.modeb.spec import EndpointSpec, table_columns
from lma.paths.b2_dotnet_python import load_rule_pack
from lma.winhost.base import WindowsHost

if TYPE_CHECKING:
    from lma.modeb.run import ModeBConfig

_SKEL = Path(__file__).parents[1] / "skeleton"
WINDOWS = "gated: .NET Framework: the legacy runtime needs the Windows host (not set up yet)"
NETFX_DB = (
    "gated: .NET Framework on the Windows host: only SQL Server is set up there as the "
    "app's database"
)
NOT_NETFX_APP = (
    "gated: not in a .NET Framework web project of this repo: not part of the legacy app "
    "served on the Windows host"
)
NETFX_STUBS = "gated: outbound HTTP stubs are not reachable from the Windows host"
PROVIDERS = (  # (pattern, provider, supported by the MariaDB sandbox)
    (re.compile(r"\bUseMySql\b|\bUseMySQL\b|\bMySqlConnection\b|MySqlConnector|Pomelo"),
     "mysql", True),
    (re.compile(r"\bUseSqlServer\b|\bSqlConnection\b|SqlClient"), "sqlserver", False),
    (re.compile(r"\bUseNpgsql\b|\bNpgsqlConnection\b"), "postgresql", False),
    (re.compile(r"\bUseSqlite\b|\bSqliteConnection\b"), "sqlite", False),
    (re.compile(r"\bUseOracle\b|\bOracleConnection\b"), "oracle", False),
)  # fmt: skip


def providers(root: Path) -> dict[str, bool]:
    found: dict[str, bool] = {}
    for p in sorted(root.rglob("*")):
        if p.suffix not in (".cs", ".csproj") or {"bin", "obj"} & set(p.parts):
            continue
        text = p.read_text(encoding="utf-8-sig", errors="replace")
        for rx, name, ok in PROVIDERS:
            if rx.search(text):
                found[name] = ok
    return found


class DotnetSource:
    code = "B2"
    path_label = "B2 .NET -> FastAPI"
    profile = "modeb-b2"
    prompt_version = B2_VERSION
    tests_note = "legacy tests exercise the C# code; they are not run against the Python port"
    strict = True  # decimal scale and DateTime shape are part of the JSON contract
    skeleton: ClassVar[dict[str, str]] = {
        "app/netcompat.py": (_SKEL / "netcompat.py").read_text(),
        "app/antiforgery.py": (_SKEL / "antiforgery.py").read_text(),
        "app/routes/antiforgery_token.py": (
            '"""GET /antiforgery/token (see app/antiforgery.py)."""\n\n'
            'from app.antiforgery import router\n\n__all__ = ["router"]\n'
        ),
    }

    sql_server = False  # this run's sandbox is the legacy app's SQL Server database

    def __init__(self) -> None:
        self.pack = load_rule_pack()

    def prepare(
        self, m: Manifest, repo: RepoSpec, root: Path, g: IRGraph, cfg: ModeBConfig, log: Log
    ) -> Prepared:
        res = resolve_repo(repo, root)
        conns = connection_names(root)
        database = (database_name(root, conns[0]) if conns else None) or "app"
        specs: list[EndpointSpec] = []
        for verb, route, action in dotnet_endpoints(g, repo.name):
            if cfg.only and f"{verb} {route}" not in cfg.only and route not in cfg.only:
                continue
            specs.append(
                build_dotnet_spec(
                    m.project, repo.name, root, g, verb, route, action, self.pack, database
                )
            )
        schema = "\n".join(
            m.resolve(f).read_text(encoding="utf-8") for d in m.databases for f in d.schema_files
        )
        seeded = {c for cols in table_columns(schema).values() for c, _ in cols}
        for s in specs:
            s.cases = make_dotnet_cases(s, self.pack, seeded)
            if s.antiforgery:  # the form page's typical request issues the token
                page = build_dotnet_spec(
                    m.project,
                    repo.name,
                    root,
                    g,
                    "GET",
                    s.route,
                    s.antiforgery.pop("page_action"),
                    self.pack,
                    database,
                )
                first = make_dotnet_cases(page, self.pack, seeded)[0]
                s.antiforgery["page"] = {"path": first.path, "query": dict(first.query)}
        info: dict[str, Any] = {"image": res.image, "label": res.label, "rung": res.rung_name}
        report: dict[str, Any] = {"rule_pack": f"b2_dotnet_python v{self.pack.version}",
                                  "connection_strings": conns, "database": database}  # fmt: skip
        runtime_kind = res.profile.get("runtime")
        gate = ""
        provs = providers(root)
        report["providers"] = provs
        entry = core_entry(list(res.profile.get("versions_seen", [])))
        if runtime_kind == "netfx":
            host = getattr(cfg, "windows_host", None)
            if host is None:
                gate = WINDOWS
            else:
                gate, runtime_fx = self._netfx(root, specs, provs, host, report)
                if runtime_fx is not None:
                    info |= {"image": runtime_fx.image, "label": "Windows host",
                             "rung": "exact"}  # fmt: skip
                    for s in specs:
                        if s.stubs:
                            s.unsupported.insert(0, NETFX_STUBS)
                    return Prepared(specs, runtime_fx, info, report)
        elif runtime_kind != "netcore":
            gate = "gated: no target framework found in the project files"
        elif entry is None:
            gate = (f"gated: no pinned .NET runtime in the catalogue for "
                    f"{', '.join(res.profile.get('versions_seen', []))}")  # fmt: skip
        elif not provs:
            gate = "gated: no database provider found (MySQL / MariaDB expected)"
        elif not all(provs.values()):
            bad = ", ".join(k for k, ok in provs.items() if not ok)
            gate = (f"gated: database provider {bad}: the sandbox database is MariaDB only "
                    "(SQL Server in Docker is not set up)")  # fmt: skip
        elif not conns:
            gate = "gated: no GetConnectionString(...) found: cannot inject the sandbox database"
        runtime = None
        projects = {web_project(root, s.script) for s in specs}
        csproj = projects.pop() if len(projects) == 1 else None
        if not gate and specs and (csproj is None or entry is None):
            gate = "gated: endpoints not in exactly one web project (one per run for now)"
        elif not gate and specs and csproj is not None and entry is not None:
            sdk, run_image = entry[1]["image"], entry[1]["runtime"]
            log("legacy_build", {"project": csproj.name, "tfm": tfm(csproj), "sdk": sdk})
            work = (m.workspace_root / m.project / "modeb" / "legacy-build").resolve()
            built = build(root, csproj, sdk, work)
            report["legacy_build"] = built.as_dict() | {"project": csproj.name,
                                                       "tfm": tfm(csproj)}  # fmt: skip
            log("legacy_built", {"ok": built.ok, "seconds": built.seconds,
                                 "cached": built.cached})  # fmt: skip
            if built.ok:
                runtime = DotnetRuntime(run_image, built, conns, database)
                info |= {"image": run_image, "sdk": sdk}
            else:
                gate = "gated: the legacy build failed (see legacy_build in the run report)"
        if gate:
            for s in specs:
                s.unsupported.insert(0, gate)
            info["gate"] = gate
        return Prepared(specs, runtime, info, report)

    def _netfx(
        self,
        root: Path,
        specs: list[EndpointSpec],
        provs: dict[str, bool],
        host: WindowsHost,
        report: dict[str, Any],
    ) -> tuple[str, NetfxRuntime | None]:
        """.NET Framework with a Windows host: (gate, None) or ("", runtime)."""
        report["windows_host"] = host.label
        other = sorted(k for k in provs if k != "sqlserver")
        if other:
            return (f"{NETFX_DB} (found: {', '.join(other)})", None)
        # an endpoint outside every .NET Framework web project (e.g. a second, SDK-style
        # app kept in the same repo) is not part of the app served on the host
        by_spec = {id(s): netfx_web_project(root, s.script) for s in specs}
        for s in specs:
            if by_spec[id(s)] is None:
                s.unsupported.insert(0, NOT_NETFX_APP)
        projects = {p for p in by_spec.values() if p is not None}
        csproj = projects.pop() if len(projects) == 1 else None
        if csproj is None:
            return ("gated: endpoints not in exactly one ASP.NET project (one per run)", None)
        sln = solution_for(root, csproj)
        if sln is None:
            return (f"gated: no .sln lists {csproj.name} (MSBuild needs the solution)", None)
        rel = csproj.parent.relative_to(root).as_posix()
        report["legacy_build"] = {"project": csproj.name, "solution": sln, "on": host.label}
        self.sql_server = "sqlserver" in provs
        report["database_on_host"] = "sqlserver" if self.sql_server else None
        return "", NetfxRuntime(host, root, sln, "" if rel == "." else rel,
                                database=self.sql_server)  # fmt: skip

    def guards(self, spec: EndpointSpec, code: str) -> list[str]:
        return self.pack.guards([r["id"] for r in spec.rules], code)

    def notes(self, spec: EndpointSpec) -> list[str]:
        out = [f"B2 rule pack v{self.pack.version}: " + ", ".join(r["id"] for r in spec.rules)]
        if spec.antiforgery:
            out.append(
                f"anti-forgery: token from GET {spec.antiforgery['page']['path']} on the "
                f"legacy app and from GET {antiforgery.ISSUER} on the migrated app; token "
                "values are not compared; a legacy-issued token is not accepted by the "
                "migrated app (the form page and its POST cut over together)"
            )
        if spec.params:
            out.append("parameters: " + ", ".join(
                f"{p['name']} ({p['type']}, {p['source']})" for p in spec.params))  # fmt: skip
        return out
