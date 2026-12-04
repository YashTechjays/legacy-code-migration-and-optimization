"""Build one project's IR graph from a manifest: ingest -> adapters -> resolve -> link."""

from __future__ import annotations

import time
from collections import Counter
from dataclasses import asdict, dataclass, field
from typing import Any

from lma.adapters.crontab import match_script, parse_crontab
from lma.adapters.htaccess import parse_htaccess
from lma.adapters.php.adapter import (
    PhpFileResult,
    RawHttp,
    endpoint_key,
    file_key,
    main_key,
    parse_php,
    table_key,
    web_route_path,
)
from lma.adapters.sql import parse_ddl
from lma.graph.linker import link_http
from lma.graph.resolve import build_symbols, resolve_repo
from lma.ingest.inventory import commit_sha, scan_repo
from lma.ingest.manifest import Manifest
from lma.ir import Confidence, Edge, EdgeKind, Evidence, IRGraph, Node, NodeKind, uid
from lma.log import get_logger

log = get_logger(__name__)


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


def build_project(manifest: Manifest) -> tuple[IRGraph, BuildReport]:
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
            ddl = parse_ddl(text, db.dialect)
            for t in ddl.tables:
                tn = Node(
                    kind=NodeKind.DB_TABLE,
                    key=table_key(db.name, t.name),
                    name=t.name,
                    path=rel,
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
                        path=rel,
                        line_start=line,
                        line_end=line,
                        props={"db": db.name},
                    )
                )

    # 2. Per repo: inventory + adapters + resolution
    all_http: list[tuple[str, RawHttp]] = []
    constants: dict[str, dict[str, str | None]] = {}
    cron_files: list[tuple[str, str, str]] = []  # (repo, path, text)
    rewrite_files: list[tuple[str, str, str]] = []  # (repo, path, text) for .htaccess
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
        files = scan_repo(spec.name, root)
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
                )
                results.append(res)
                g.merge(res.graph)
                g.add_edge(Edge(kind=EdgeKind.CONTAINS, src=repo_node.uid, dst=res.file_uid))
            elif f.language in ("crontab", "htaccess"):
                text = f.abs_path.read_text(errors="replace")
                bucket = cron_files if f.language == "crontab" else rewrite_files
                bucket.append((spec.name, f.path, text))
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
        php_paths = {r.path for r in results}
        syms = build_symbols(spec.name, results, php_paths)
        stats = resolve_repo(results, syms, g)
        constants[spec.name] = syms.constants
        all_http.extend((spec.name, h) for r in results for h in r.http)
        php_by_repo[spec.name] = results
        report.repos[spec.name] = {
            "files": len(files),
            "php_files": len(results),
            "parse_errors": sum(r.parse_errors for r in results),
            "commit_sha": sha,
            **asdict(stats),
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

    # 4. Cross-repo linking
    link_stats = link_http(all_http, constants, g)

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
