"""demo-targets/ ground truth (EXPECTED.md) holds for the static pipeline."""

from __future__ import annotations

from pathlib import Path

import pytest

from lma.adapters.htaccess import parse_htaccess
from lma.graph.build import build_project
from lma.ingest.manifest import load_manifest
from lma.ir import EdgeKind, IRGraph

ROOT = Path(__file__).resolve().parents[2] / "demo-targets"


@pytest.fixture(scope="module")
def graph() -> IRGraph:
    g, _ = build_project(load_manifest(ROOT / "manifest.yaml"))
    return g


def _edges(g: IRGraph, kind: EdgeKind) -> set[tuple[str, str]]:
    return {(e.src, e.dst) for e in g.edges.values() if e.kind == kind}


def test_orders_table_usage(graph: IRGraph) -> None:
    t = "DbTable:default:orders"
    assert {s for s, d in _edges(graph, EdgeKind.WRITES) if d == t} == {
        "Function:shop-web:place_order"
    }
    assert {s for s, d in _edges(graph, EdgeKind.READS) if d == t} == {
        "Function:billing-api:create_invoice",
        "Function:reports:cron/daily_revenue.php#main",
    }


def test_checkout_http_link_via_htaccess(graph: IRGraph) -> None:
    http = [e for e in graph.edges.values() if e.kind == EdgeKind.CALLS_HTTP]
    assert [(e.src, e.dst, e.props["cross_repo"]) for e in http] == [
        ("Function:shop-web:request_invoice", "Endpoint:billing-api:ANY /api/invoice", True)
    ]
    assert http[0].evidence is not None
    assert (http[0].evidence.path, http[0].evidence.line_start) == ("lib/billing.php", 3)
    assert (
        "Function:billing-api:api/invoice.php#main",
        "Endpoint:billing-api:ANY /api/invoice",
    ) in _edges(graph, EdgeKind.EXPOSES)


def test_only_unresolved_edge_is_the_dynamic_call(graph: IRGraph) -> None:
    un = [e for e in graph.edges.values() if e.kind == EdgeKind.UNRESOLVED]
    assert len(un) == 1
    assert un[0].src == "Function:shop-web:notify_customer"
    assert un[0].props["reason"] == "dynamic call"
    assert un[0].evidence is not None and un[0].evidence.line_start == 5


def test_htaccess_patterns() -> None:
    text = "RewriteEngine On\nRewriteRule ^api/invoice/?$ api/invoice.php [L]\n" \
           "RewriteRule ^item/(\\d+)$ item.php?id=$1 [L]\nRewriteRule ^x$ - [F]\n"  # fmt: skip
    rules = parse_htaccess(text, "public/.htaccess")
    assert [(r.route, r.target, r.line) for r in rules] == [
        ("/api/invoice", "public/api/invoice.php", 2),
        (None, "public/item.php", 3),
    ]


def test_ingest_counts_and_discovery(tmp_path: Path) -> None:
    from lma.graph.summary import ingest_counts
    from lma.ingest.manifest import discover_manifest

    g, _ = build_project(discover_manifest(ROOT))
    c = ingest_counts(g)
    # 19 functions / 5 endpoints: reports/web/monthly_revenue.php (#main, ANY /monthly_revenue.php)
    assert (c.repos, c.functions, c.endpoints, c.tables) == (3, 19, 5, 3)
    assert (c.cross_repo_http_links, c.shared_tables, c.unresolved_edges) == (1, 2, 1)
    assert (c.views, c.stored_procs, c.reports) == (1, 1, 2)

    # no manifest: sub-directories with PHP become repos, db/*.sql is schema
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "x.php").write_text("<?php echo 1;")
    (tmp_path / "db").mkdir()
    (tmp_path / "db" / "s.sql").write_text("CREATE TABLE t (id INT);")
    m = discover_manifest(tmp_path)
    assert [r.name for r in m.repos] == ["a"]
    assert m.databases[0].schema_files == ["db/s.sql"]
