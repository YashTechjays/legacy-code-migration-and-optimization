"""Build one project's IR graph from a manifest: ingest -> adapters -> resolve -> link."""

from __future__ import annotations

import json
import posixpath
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from lma.adapters.common import endpoint_key, file_key, main_key, table_key
from lma.adapters.crontab import match_script, parse_crontab
from lma.adapters.dotnet.adapter import convert as convert_dotnet
from lma.adapters.dotnet.projects import load_projects
from lma.adapters.dotnet.projects import to_ir as projects_to_ir
from lma.adapters.dotnet.sidecar import SidecarUnavailable, run_sidecar
from lma.adapters.htaccess import parse_htaccess
from lma.adapters.php.adapter import (
    PhpFileResult,
    RawHttp,
    parse_php,
    web_route_path,
)
from lma.adapters.reports import parse_query_stats, parse_report_registry
from lma.adapters.sql import parse_ddl
from lma.adapters.sql.objects import parse_sql_file
from lma.graph.linker import link_http
from lma.graph.resolve import build_symbols, resolve_repo
from lma.ingest.inventory import SourceFile, commit_sha, scan_repo
from lma.ingest.manifest import Manifest
from lma.ir import Confidence, Edge, EdgeKind, Evidence, IRGraph, Node, NodeKind, uid
from lma.log import get_logger

log = get_logger(__name__)
OTHER_INPUTS = ("crontab", "htaccess", "sql", "report_registry", "query_stats")


@dataclass
class BuildReport:
    project: str
    repos: dict[str, dict[str, Any]] = field(default_factory=dict)
    node_counts: dict[str, int] = field(default_factory=dict)
    edge_counts: dict[str, int] = field(default_factory=dict)
    unresolved: int = 0
    tables_not_in_schema: list[str] = field(default_factory=list)
    duration_s: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


DotnetRunner = Callable[[Path], dict[str, Any]]


def default_dotnet_runner(root: Path) -> dict[str, Any]:
    from lma.config import get_settings

    s = get_settings()
    return run_sidecar(root, s.lma_roslyn_image, s.lma_roslyn_cmd)


def build_project(
    manifest: Manifest, dotnet_runner: DotnetRunner | None = None
) -> tuple[IRGraph, BuildReport]:
    t0 = time.monotonic()
    g = IRGraph()
    report = BuildReport(project=manifest.project)
    project = Node(kind=NodeKind.PROJECT, key=manifest.project, name=manifest.project)
    g.add_node(project)
    default_db = manifest.databases[0].name if manifest.databases else "default"

    # 1. Database schema (shared by all repos)
    for db in manifest.databases:
        for rel in db.schema_files:
            text = manifest.resolve(rel).read_text(encoding="utf-8", errors="replace")
            schema_repo, schema_path = manifest.schema_ref(rel)
            ddl = parse_ddl(text, db.dialect)
            for t in ddl.tables:
                tn = Node(
                    kind=NodeKind.DB_TABLE,
                    key=table_key(db.name, t.name),
                    name=t.name,
                    repo=schema_repo,
                    path=schema_path,
                    line_start=t.line,
                    line_end=t.line,
                    props={"db": db.name, "in_schema": True},
                )
                g.add_node(tn)
                for col in t.columns:
                    cn = Node(
                        kind=NodeKind.DB_COLUMN,
                        key=f"{db.name}:{t.name}.{col}",
                        name=f"{t.name}.{col}",
                        props={"db": db.name},
                    )
                    g.add_node(cn)
                    g.add_edge(Edge(kind=EdgeKind.CONTAINS, src=tn.uid, dst=cn.uid))
            for name, line in ddl.procedures:
                g.add_node(
                    Node(
                        kind=NodeKind.STORED_PROC,
                        key=f"{db.name}:{name}",
                        name=name,
                        repo=schema_repo,
                        path=schema_path,
                        line_start=line,
                        line_end=line,
                        props={"db": db.name},
                    )
                )

    # 2. Per repo: inventory + adapters + resolution
    all_http: list[tuple[str, RawHttp]] = []
    constants: dict[str, dict[str, str | None]] = {}
    # (repo, path, text) per non-PHP input kind
    other_files: dict[str, list[tuple[str, str, str]]] = {k: [] for k in OTHER_INPUTS}
    cron_files, rewrite_files = other_files["crontab"], other_files["htaccess"]
    php_by_repo: dict[str, list[PhpFileResult]] = {}
    for spec in manifest.repos:
        root = manifest.repo_root(spec)
        sha = commit_sha(root)
        repo_node = Node(
            kind=NodeKind.REPO,
            key=spec.name,
            name=spec.name,
            repo=spec.name,
            commit_sha=sha,
            props={"root": str(root), "language": spec.language},
        )
        g.add_node(repo_node)
        g.add_edge(Edge(kind=EdgeKind.CONTAINS, src=project.uid, dst=repo_node.uid))
        files = scan_repo(spec.name, root, spec.exclude)
        results: list[PhpFileResult] = []
        for f in files:
            if f.language == "php":
                res = parse_php(
                    spec.name,
                    f.path,
                    f.abs_path.read_bytes(),
                    content_hash=f.content_hash,
                    commit_sha=sha,
                    db=default_db,
                    is_third_party=f.is_third_party,
                    is_generated=f.is_generated,
                    table_helpers=manifest.table_helpers,
                )
                results.append(res)
                g.merge(res.graph)
                g.add_edge(Edge(kind=EdgeKind.CONTAINS, src=repo_node.uid, dst=res.file_uid))
            elif f.language in OTHER_INPUTS:
                text = f.abs_path.read_text(errors="replace")
                other_files[f.language].append((spec.name, f.path, text))
                fnode = Node(
                    kind=NodeKind.FILE,
                    key=file_key(spec.name, f.path),
                    name=f.path,
                    repo=spec.name,
                    path=f.path,
                    content_hash=f.content_hash,
                    commit_sha=sha,
                    props={"language": f.language},
                )
                g.add_node(fnode)
                g.add_edge(Edge(kind=EdgeKind.CONTAINS, src=repo_node.uid, dst=fnode.uid))
        runner = dotnet_runner or default_dotnet_runner
        dotnet_stats = _dotnet_repo(spec.name, root, files, sha, default_db, runner, g, all_http)
        php_paths = {r.path for r in results}
        syms = build_symbols(spec.name, results, php_paths)
        stats = resolve_repo(results, syms, g, default_db)
        constants[spec.name] = syms.constants
        all_http.extend((spec.name, h) for r in results for h in r.http)
        php_by_repo[spec.name] = results
        report.repos[spec.name] = {
            "files": len(files),
            "php_files": len(results),
            "parse_errors": sum(r.parse_errors for r in results),
            "commit_sha": sha,
            **asdict(stats),
            **dotnet_stats,
        }

    # 3. Scheduled / CLI entry points
    cron_scripts = _cron_endpoints(cron_files, php_by_repo, g)
    for repo, results in php_by_repo.items():
        for r in results:
            if r.is_cli_script and (repo, r.path) not in cron_scripts:
                route = f"CLI {r.path}"
                ep = Node(
                    kind=NodeKind.ENDPOINT,
                    key=endpoint_key(repo, route),
                    name=route,
                    repo=repo,
                    path=r.path,
                    line_start=1,
                    props={"endpoint_kind": "cli"},
                )
                g.add_node(ep)
                g.add_edge(Edge(kind=EdgeKind.EXPOSES, src=r.main_uid, dst=ep.uid))

    _rewrite_endpoints(rewrite_files, php_by_repo, g)
    _sql_objects(other_files["sql"], default_db, _schema_indexes(manifest), g)
    _reports(other_files["report_registry"], php_by_repo, g)
    _query_stats(other_files["query_stats"], default_db, g)

    # 4. Cross-repo linking
    hosts = {r.name: r.hosts for r in manifest.repos if r.hosts}
    link_stats = link_http(all_http, constants, g, hosts)

    # 5. Report
    for table in g.by_kind(NodeKind.DB_TABLE):
        if "in_schema" not in table.props:
            table.props["in_schema"] = False
            report.tables_not_in_schema.append(table.name)
    report.node_counts = dict(Counter(n.kind.value for n in g.nodes.values()))
    report.edge_counts = dict(Counter(e.kind.value for e in g.edges.values()))
    report.unresolved = report.edge_counts.get(EdgeKind.UNRESOLVED.value, 0)
    report.repos["_links"] = asdict(link_stats)
    report.duration_s = round(time.monotonic() - t0, 3)
    log.info("graph_built", project=manifest.project, nodes=len(g.nodes), edges=len(g.edges))
    return g, report


def _cron_endpoints(
    cron_files: list[tuple[str, str, str]],
    php_by_repo: dict[str, list[PhpFileResult]],
    g: IRGraph,
) -> set[tuple[str, str]]:
    seen: set[tuple[str, str]] = set()
    for cron_repo, cron_path, text in cron_files:
        # search the crontab's own repo first, then every other repo
        order = [cron_repo] + [r for r in php_by_repo if r != cron_repo]
        for entry in parse_crontab(text):
            for script in entry.scripts:
                for repo in order:
                    hit = match_script(script, [r.path for r in php_by_repo[repo]])
                    if hit is None:
                        continue
                    route = f"CRON {hit}"
                    ep = Node(
                        kind=NodeKind.ENDPOINT,
                        key=endpoint_key(repo, route),
                        name=route,
                        repo=repo,
                        path=cron_path if repo == cron_repo else hit,
                        line_start=entry.line,
                        line_end=entry.line,
                        props={
                            "endpoint_kind": "cron",
                            "schedule": entry.schedule,
                            "defined_in": f"{cron_repo}/{cron_path}",
                        },
                    )
                    g.add_node(ep)
                    g.add_edge(
                        Edge(
                            kind=EdgeKind.EXPOSES,
                            src=uid(NodeKind.FUNCTION, main_key(repo, hit)),
                            dst=ep.uid,
                            evidence=Evidence(
                                repo=cron_repo,
                                path=cron_path,
                                line_start=entry.line,
                                line_end=entry.line,
                            ),
                        )
                    )
                    seen.add((repo, hit))
                    break
    return seen


def _rewrite_endpoints(
    rewrite_files: list[tuple[str, str, str]],
    php_by_repo: dict[str, list[PhpFileResult]],
    g: IRGraph,
) -> None:
    """.htaccess RewriteRule -> Endpoint exposed by the target script's top-level code."""
    for repo, path, text in rewrite_files:
        php_paths = {r.path for r in php_by_repo.get(repo, [])}
        base = path.rsplit("/", 1)[0] if "/" in path else ""
        for rule in parse_htaccess(text, path):
            if rule.target not in php_paths:
                continue
            if rule.route is None:
                route, conf = f"ANY ~{rule.pattern}", Confidence.DYNAMIC
            else:
                prefix = web_route_path(base) if base else ""
                route, conf = f"ANY {prefix.rstrip('/')}{rule.route}", Confidence.STATIC
            ev = Evidence(repo=repo, path=path, line_start=rule.line, line_end=rule.line)
            ep = Node(
                kind=NodeKind.ENDPOINT,
                key=endpoint_key(repo, route),
                name=route,
                repo=repo,
                path=path,
                line_start=rule.line,
                line_end=rule.line,
                confidence=conf,
                props={
                    "endpoint_kind": "http" if rule.route else "http_pattern",
                    "method": "ANY",
                    "rewrite_pattern": rule.pattern,
                    "target": rule.target,
                },
            )
            g.add_node(ep)
            g.add_edge(
                Edge(
                    kind=EdgeKind.EXPOSES,
                    src=uid(NodeKind.FUNCTION, main_key(repo, rule.target)),
                    dst=ep.uid,
                    confidence=conf,
                    evidence=ev,
                )
            )


# --- optimization track inputs: SQL objects, report registry, query stats -----------------


def _schema_indexes(manifest: Manifest) -> dict[str, set[str]]:
    """table -> leading columns of its PK/indexes, from the manifest's schema files."""
    out: dict[str, set[str]] = {}
    for db in manifest.databases:
        for rel in db.schema_files:
            text = manifest.resolve(rel).read_text(encoding="utf-8", errors="replace")
            sf = parse_sql_file(text)
            for t in sf.tables:
                out.setdefault(t.name, set()).update(t.indexed)
            for table, col, _ in sf.indexes:
                out.setdefault(table, set()).add(col)
    return out


def _sql_objects(
    sql_files: list[tuple[str, str, str]],
    db: str,
    schema_indexes: dict[str, set[str]],
    g: IRGraph,
) -> None:
    """Views and stored procedures in repo .sql files -> DbView / StoredProc nodes with
    DEPENDS_ON edges to what they read. Code that READS a view is retargeted to the DbView."""
    indexes = {t: set(cols) for t, cols in schema_indexes.items()}
    objects: dict[str, tuple[Node, Any]] = {}
    for repo, path, text in sql_files:
        sf = parse_sql_file(text)
        for t in sf.tables:
            if not t.temporary:
                indexes.setdefault(t.name, set()).update(t.indexed)
        for table, col, _ in sf.indexes:
            indexes.setdefault(table, set()).add(col)
        for o in sf.objects:
            onode = Node(
                kind=NodeKind.DB_VIEW if o.kind == "view" else NodeKind.STORED_PROC,
                key=f"{db}:{o.name}",
                name=o.name,
                repo=repo,
                path=path,
                line_start=o.line_start,
                line_end=o.line_end,
                props={
                    "db": db,
                    "object_kind": o.kind,
                    "smell_kinds": sorted({sm.kind for sm in o.smells}),
                    "smells_json": json.dumps([sm.__dict__ for sm in o.smells]),
                    "join_columns": o.join_columns,
                    "filter_columns": o.filter_columns,
                    "temp_tables": o.temp_tables,
                },
            )
            g.add_node(onode)
            objects[o.name] = (onode, o)
    views = {name for name, (n, _) in objects.items() if n.kind == NodeKind.DB_VIEW}
    for onode, o in objects.values():
        for dep, line in o.depends_on.items():
            if dep in objects:
                dst = objects[dep][0].uid
            else:
                tnode = Node(
                    kind=NodeKind.DB_TABLE, key=table_key(db, dep), name=dep, props={"db": db}
                )
                g.add_node(tnode)
                dst = tnode.uid
            ev = Evidence(
                repo=onode.repo or "", path=onode.path or "", line_start=line, line_end=line
            )
            g.add_edge(Edge(kind=EdgeKind.DEPENDS_ON, src=onode.uid, dst=dst, evidence=ev))
    # code that reads a view by name was linked to a DbTable placeholder: move it to the view
    for e in list(g.edges.values()):
        target = g.nodes.get(e.dst)
        if (
            target is not None
            and target.kind == NodeKind.DB_TABLE
            and target.name in views
            and e.kind in (EdgeKind.READS, EdgeKind.WRITES)
        ):
            del g.edges[e.key]
            e.dst = uid(NodeKind.DB_VIEW, f"{db}:{target.name}")
            g.add_edge(e)
    for name in views:
        placeholder = uid(NodeKind.DB_TABLE, table_key(db, name))
        if placeholder in g.nodes and not any(
            placeholder in (e.src, e.dst) for e in g.edges.values()
        ):
            del g.nodes[placeholder]
    for tn in g.by_kind(NodeKind.DB_TABLE):
        if tn.name in indexes:
            tn.props["indexed_columns"] = sorted(indexes[tn.name])


def _reports(
    registry_files: list[tuple[str, str, str]],
    php_by_repo: dict[str, list[PhpFileResult]],
    g: IRGraph,
) -> None:
    """Report registry -> Report nodes, DEPENDS_ON the entry script's top-level code."""
    for repo, path, text in registry_files:
        base = posixpath.dirname(path)
        php_paths = {r.path for r in php_by_repo.get(repo, [])}
        for r in parse_report_registry(text):
            entry = posixpath.normpath(posixpath.join(base, r.entry))
            node = Node(
                kind=NodeKind.REPORT,
                key=f"{repo}:{r.name}",
                name=r.name,
                repo=repo,
                path=path,
                line_start=r.line,
                line_end=r.line,
                props={"title": r.title, "entry": entry, **r.extra},
            )
            g.add_node(node)
            if entry in php_paths:
                ev = Evidence(repo=repo, path=path, line_start=r.line, line_end=r.line)
                main_uid = uid(NodeKind.FUNCTION, main_key(repo, entry))
                g.add_edge(Edge(kind=EdgeKind.DEPENDS_ON, src=node.uid, dst=main_uid, evidence=ev))
            else:
                node.props["entry_missing"] = True


def _query_stats(stats_files: list[tuple[str, str, str]], db: str, g: IRGraph) -> None:
    """Attach QueryStat properties (calls, avg_ms, p95_ms, ...) to reports and SQL objects."""
    reports = {n.name: n for n in g.by_kind(NodeKind.REPORT)}
    for repo, path, text in stats_files:
        meta, stats = parse_query_stats(text)
        for st in stats:
            props = {
                "calls": st.calls,
                "avg_ms": st.avg_ms,
                "p95_ms": st.p95_ms,
                "rows_examined_avg": st.rows_examined_avg,
                "rows_sent_avg": st.rows_sent_avg,
                "stats_repo": repo,
                "stats_path": path,
                "stats_line": st.line,
                "stats_window": meta.get("window"),
                "stats_origin": meta.get("source"),
                "digest_text": st.digest_text,
                "stats_object": st.object,
            }
            name = st.object.lower()
            targets = [
                g.nodes.get(uid(NodeKind.STORED_PROC, f"{db}:{name}")),
                g.nodes.get(uid(NodeKind.DB_VIEW, f"{db}:{name}")),
                g.nodes.get(uid(NodeKind.FUNCTION, main_key(repo, st.object))),
            ]
            if st.report and st.report in reports:
                targets.append(reports[st.report])
            for node in targets:
                if node is not None:
                    node.props.update({k: v for k, v in props.items() if v is not None})


def _dotnet_repo(
    repo: str,
    root: Path,
    files: list[SourceFile],
    sha: str | None,
    db: str,
    runner: DotnetRunner,
    g: IRGraph,
    all_http: list[tuple[str, RawHttp]],
) -> dict[str, Any]:
    """C# files -> Roslyn sidecar -> IR. Without the sidecar the files are still listed."""
    cs = [f for f in files if f.language == "csharp"]
    if not cs:
        return {}
    repo_uid = uid(NodeKind.REPO, repo)
    # projects (.csproj), their references and packages: XML only, works without the sidecar
    projects = load_projects(root)
    pg = projects_to_ir(repo, projects, sha)
    g.merge(pg)
    proj_stats = {"modules": len(projects),
                  "packages": len(pg.by_kind(NodeKind.PACKAGE)),
                  "project_errors": sum(len(p.errors) for p in projects)}  # fmt: skip
    try:
        data = runner(root)
    except SidecarUnavailable as e:
        log.warning("dotnet_sidecar_unavailable", repo=repo, error=str(e))
        for f in cs:
            node = Node(kind=NodeKind.FILE, key=file_key(repo, f.path), name=f.path.split("/")[-1],
                        repo=repo, path=f.path, content_hash=f.content_hash, commit_sha=sha,
                        props={"language": "csharp", "parsed": False})  # fmt: skip
            g.add_node(node)
            g.add_edge(Edge(kind=EdgeKind.CONTAINS, src=repo_uid, dst=node.uid))
        return {"cs_files": len(cs), "dotnet_error": str(e), **proj_stats}
    hashes = {f.path: f.content_hash for f in cs}
    # each .csproj folder is an app root: Web Forms / .svc URLs are relative to it
    web_roots = sorted({p.parent.relative_to(root).as_posix().removeprefix(".")
                        for p in root.rglob("*.csproj")
                        if not {"bin", "obj"} & set(p.relative_to(root).parts)})  # fmt: skip
    res = convert_dotnet(repo, data, db=db, commit_sha=sha, content_hashes=hashes,
                         web_roots=web_roots)  # fmt: skip
    g.merge(res.graph)
    for n in res.graph.by_kind(NodeKind.FILE):
        g.add_edge(Edge(kind=EdgeKind.CONTAINS, src=repo_uid, dst=n.uid))
    all_http.extend((repo, h) for h in res.http)
    return {**res.stats, **proj_stats}
