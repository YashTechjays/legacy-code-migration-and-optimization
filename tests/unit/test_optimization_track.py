"""Optimization track, demo slice: SQL objects, reports, stats, graph edges and advice."""

from __future__ import annotations

from pathlib import Path

import pytest

from lma.adapters.reports import parse_query_stats, parse_report_registry
from lma.adapters.sql.objects import parse_sql_file, split_statements
from lma.graph.build import build_project
from lma.ingest.manifest import load_manifest
from lma.ir import EdgeKind, IRGraph, NodeKind
from lma.mcp_server.report_analysis import (
    LADDER,
    STATUS,
    ReportFacts,
    SqlObjectFacts,
    missing_indexes,
    notes_for,
    suggest,
)

ROOT = Path(__file__).resolve().parents[2] / "demo-targets"
REPORTS = ROOT / "reports"


# ---- SQL objects ---------------------------------------------------------------------------
def test_view_dependencies_and_smells() -> None:
    sf = parse_sql_file((REPORTS / "sql" / "v_monthly_revenue.sql").read_text())
    (view,) = sf.objects
    assert (view.kind, view.name, view.line_start, view.line_end) == (
        "view", "v_monthly_revenue", 3, 16,
    )  # fmt: skip
    assert view.depends_on == {"invoices": 9, "orders": 10}
    smells = {(s.kind, s.line) for s in view.smells}
    assert {("correlated_subquery", 8), ("non_sargable", 12), ("time_dependent", 15)} <= smells
    assert "invoices.order_id" in view.join_columns
    assert "orders.created_at" in view.filter_columns


def test_procedure_with_cursor_and_delimiter() -> None:
    sf = parse_sql_file((REPORTS / "sql" / "sp_monthly_revenue_report.sql").read_text())
    (proc,) = sf.objects
    assert (proc.kind, proc.name, proc.line_start, proc.line_end) == (
        "procedure", "sp_monthly_revenue_report", 3, 32,
    )  # fmt: skip
    assert proc.depends_on == {"v_monthly_revenue": 11, "orders": 27}
    kinds = {s.kind for s in proc.smells}
    assert {"cursor_loop", "query_in_loop", "temp_table", "select_star"} <= kinds
    assert "tmp_monthly_report" in proc.temp_tables  # temp table is not a dependency


def test_split_statements_and_indexes() -> None:
    text = (
        "-- c\nCREATE TABLE t (id INT PRIMARY KEY, a INT, KEY ix_a (a));\n"
        "CREATE INDEX ix_b ON t (b, c);\n"
        "DELIMITER //\nCREATE PROCEDURE p() BEGIN SELECT 1; END //\nDELIMITER ;\n"
    )
    stmts = split_statements(text)
    assert [(s[1], s[2]) for s in stmts] == [(2, 2), (3, 3), (5, 5)]
    sf = parse_sql_file(text)
    assert {(t.name, tuple(t.indexed)) for t in sf.tables} == {("t", ("id", "a"))}
    assert sf.indexes == [("t", "b", 3)]
    assert [o.name for o in sf.objects] == ["p"]


# ---- report registry + query stats ---------------------------------------------------------
def test_report_registry_and_stats() -> None:
    reports = parse_report_registry((REPORTS / "report_registry.ini").read_text())
    assert [(r.name, r.entry, r.line) for r in reports] == [
        ("monthly_revenue", "web/monthly_revenue.php", 2),
        ("daily_revenue", "cron/daily_revenue.php", 7),
    ]
    meta, stats = parse_query_stats((REPORTS / "seed_query_stats.json").read_text())
    assert "SYNTHETIC" in meta["source"]
    sp = next(s for s in stats if s.object == "sp_monthly_revenue_report")
    assert (sp.report, sp.calls, sp.avg_ms, sp.p95_ms, sp.line) == (
        "monthly_revenue", 2140, 9200, 18400, 6,
    )  # fmt: skip


# ---- graph -----------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def graph() -> IRGraph:
    g, _ = build_project(load_manifest(ROOT / "manifest.yaml"))
    return g


def test_report_dependency_chain_in_graph(graph: IRGraph) -> None:
    edges = {(e.kind, e.src, e.dst) for e in graph.edges.values()}
    rep, main = "Report:reports:monthly_revenue", "Function:reports:web/monthly_revenue.php#main"
    sp, view = "StoredProc:default:sp_monthly_revenue_report", "DbView:default:v_monthly_revenue"
    assert (EdgeKind.DEPENDS_ON, rep, main) in edges
    assert (EdgeKind.CALLS, main, sp) in edges  # mysql_query("CALL sp_...")
    assert (EdgeKind.DEPENDS_ON, sp, view) in edges
    assert (EdgeKind.DEPENDS_ON, view, "DbTable:default:orders") in edges
    assert (EdgeKind.DEPENDS_ON, view, "DbTable:default:invoices") in edges
    # the view is not mistaken for a table, and the temp table is not a node
    assert "DbTable:default:v_monthly_revenue" not in graph.nodes
    assert not any("tmp_monthly_report" in n for n in graph.nodes)


def test_query_stats_and_indexes_attached(graph: IRGraph) -> None:
    rep = graph.nodes["Report:reports:monthly_revenue"]
    assert (rep.props["calls"], rep.props["avg_ms"], rep.props["stats_line"]) == (2140, 9200, 6)
    view = graph.nodes["DbView:default:v_monthly_revenue"]
    assert (view.props["avg_ms"], view.props["stats_line"]) == (8100, 16)
    assert "time_dependent" in view.props["smell_kinds"]
    assert graph.nodes["DbTable:default:invoices"].props["indexed_columns"] == ["id"]
    daily = graph.nodes["Report:reports:daily_revenue"]
    assert daily.props["calls"] == 30
    assert graph.by_kind(NodeKind.REPORT) and graph.by_kind(NodeKind.DB_VIEW)


# ---- advice (pure) ---------------------------------------------------------------------------
def _facts(calls: int = 2140, avg: float = 9200, p95: float = 18400) -> ReportFacts:
    view = SqlObjectFacts(
        id="DbView:default:v", kind="DbView", name="v", cite="[r/v.sql:L3-L16]", repo="r",
        path="v.sql",
        smells=[{"kind": "correlated_subquery", "line": 8, "detail": ""},
                {"kind": "time_dependent", "line": 15, "detail": "NOW"}],
        join_columns=["invoices.order_id", "orders.id"],
        filter_columns=["invoices.status", "orders.created_at"],
    )  # fmt: skip
    return ReportFacts(
        name="monthly", title="Monthly", cite="[r/reg.ini:L2-L2]",
        stats={"calls": calls, "avg_ms": avg, "p95_ms": p95, "rows_examined_avg": 4_800_000,
               "rows_sent_avg": 12},
        stats_cite="[r/stats.json:L6-L6]", objects=[view],
        table_indexes={"orders": ["id"], "invoices": ["id"]},
        table_cites={"orders": ["[r/v.sql:L10-L10]"], "invoices": ["[r/v.sql:L9-L9]"]},
        writers={"orders": [{"function": "Function:shop:place", "repo": "shop",
                             "cite": "[shop/c.php:L12-L12]"}]},
    )  # fmt: skip


def test_suggestions_follow_the_ladder_with_evidence() -> None:
    out = suggest(_facts())
    steps = [s["step"] for s in out]
    assert steps == list(LADDER)
    assert [s["rank"] for s in out] == list(range(1, len(out) + 1))
    for s in out:
        assert s["status"] == STATUS and "not applied" in s["status"]
        assert s["evidence"] and all(c.startswith("[") for c in s["evidence"])
        assert s["expected_gain"]["label"] == "estimate, needs benchmark"
        assert len(s["evidence"]) == len(set(s["evidence"]))
        assert s["cite"] and s["cite"].split(" ")[0] == s["evidence"][0]
    cache = next(s for s in out if s["step"] == "cache")["actions"][0]
    assert "{tenant}" in cache["key"] and "{role}" in cache["key"]
    assert cache["key"].endswith(":{as_of_date}")  # NOW() in the view
    assert cache["writers_to_hook"][0]["function"] == "Function:shop:place"


def test_composite_index_join_column_first() -> None:
    assert missing_indexes(_facts()) == [
        {"table": "invoices", "columns": ["order_id", "status"],
         "used_for": {"order_id": ["join"], "status": ["filter"]}},
        {"table": "orders", "columns": ["created_at"], "used_for": {"created_at": ["filter"]}},
    ]  # fmt: skip


def test_cheap_report_gets_no_cache_or_async() -> None:
    steps = [s["step"] for s in suggest(_facts(calls=30, avg=400, p95=900))]
    assert "cache" not in steps and "async_job" not in steps and "pre_generate" not in steps
    assert steps[0] == "rewrite"


def test_notes_say_recommendations_only_and_flag_clock() -> None:
    notes = notes_for(_facts())
    assert notes[0].startswith("Recommendations only")
    assert any("time-dependent [r/v.sql:L15-L15]" in n for n in notes)


def test_placeholder_takes_location_of_later_definition(graph: IRGraph) -> None:
    sp = graph.nodes["StoredProc:default:sp_monthly_revenue_report"]
    assert (sp.repo, sp.path, sp.line_start, sp.line_end) == (
        "reports", "sql/sp_monthly_revenue_report.sql", 3, 32,
    )  # fmt: skip
