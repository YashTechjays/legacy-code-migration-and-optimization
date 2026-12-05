"""Optimization execution without Docker: probes, parity gate, comparison, tool guards."""

from __future__ import annotations

import json
from pathlib import Path

from lma.ingest.manifest import load_manifest
from lma.optimize.evaluate import compare
from lma.optimize.run import index_candidate, parity_gate, probes_for, sql_objects
from lma.optimize.sandbox import Probe, Scale, synthetic_data
from lma.optimize.tools import OptTools

ROOT = Path(__file__).parents[2]
CHAIN = [
    {
        "from": "Report:reports:monthly_revenue",
        "rel": "DEPENDS_ON",
        "to": "Function:reports:web/monthly_revenue.php#main",
        "to_kind": "Function",
    },
]


def test_probes_cover_years_and_the_view() -> None:
    m = load_manifest(ROOT / "demo-targets/manifest.yaml")
    objs = sql_objects(m)
    assert {"sp_monthly_revenue_report", "v_monthly_revenue"} <= set(objs)
    probes, notes = probes_for(["sp_monthly_revenue_report", "v_monthly_revenue"], objs)
    ids = [p.id for p in probes]
    assert ids[:4] == [f"sp_monthly_revenue_report({y})" for y in (2026, 2025, 2024, 1999)]
    assert probes[0].ordered and not probes[-1].ordered and not notes


def test_parity_gate_blocks_until_the_report_code_is_verified(tmp_path: Path) -> None:
    m = load_manifest(ROOT / "demo-targets/manifest.yaml", tmp_path)
    ok, detail, _ = parity_gate(m, CHAIN)
    assert not ok and "not been migrated" in detail
    ev = tmp_path / "demo/modeb/evidence"
    ev.mkdir(parents=True)
    unit = {"repo": "reports", "path": "web/monthly_revenue.php"}
    (ev / "r.json").write_text(json.dumps({"unit": unit, "status": "failed"}))
    ok, detail, _ = parity_gate(m, CHAIN)
    assert not ok and "failed" in detail
    (ev / "r.json").write_text(json.dumps({"unit": unit, "status": "verified"}))
    ok, _, db = parity_gate(m, CHAIN)
    assert ok and db == "shop"


def _run(rows: list[list[object]], ms: float, sums: str = "1") -> dict[str, object]:
    res = {"columns": ["month", "revenue"], "rows": rows}
    return {
        "probes": {"p": {"result": res, "ms": [ms, ms, ms], "stable": True}},
        "checksums": {"orders": sums},
    }


def test_compare_needs_identical_results_side_effect_free_and_faster() -> None:
    p = [Probe("p", "CALL x()", ordered=True)]
    legacy = _run([["2026-01", "10.00"], ["2026-02", "0.00"]], 100)
    why, parity, _, speed = compare(
        p, legacy, _run([["2026-01", "10.00"], ["2026-02", "0.00"]], 10)
    )
    assert why == [] and parity == {"p": True} and speed == 10.0
    why, parity, _, _ = compare(p, legacy, _run([["2026-01", "10.00"], ["2026-02", "0"]], 10))
    assert not parity["p"] and "first difference at row 1" in why[0]  # 0 is not 0.00
    why, _, _, _ = compare(p, legacy, _run([["2026-02", "0.00"], ["2026-01", "10.00"]], 10))
    assert why  # order matters when the legacy SQL sorts
    why, _, _, _ = compare(p, legacy, _run([["2026-01", "10.00"], ["2026-02", "0.00"]], 10, "2"))
    assert any("side effect" in w for w in why)
    why, _, _, _ = compare(p, legacy, _run([["2026-01", "10.00"], ["2026-02", "0.00"]], 95))
    assert any("not faster enough" in w for w in why)


def test_rewrite_tool_rejects_data_and_index_changes() -> None:
    t = OptTools({"sp_x": "CREATE PROCEDURE sp_x() BEGIN SELECT 1; END"}, {}, lambda s: {})
    assert "not allowed" in t.call("write_candidate", {"sql": "CREATE INDEX i ON t (a);"})["error"]
    assert "not allowed" in t.call("write_candidate", {"sql": "UPDATE orders SET x = 1;"})["error"]
    body = (
        "DROP PROCEDURE IF EXISTS sp_x;\nCREATE PROCEDURE sp_x() BEGIN\n"
        "INSERT INTO tmp SELECT 1;\nEND"
    )
    assert t.call("write_candidate", {"sql": body})["bytes"]  # inside a body: allowed
    assert "same name" in t.call("write_candidate", {"sql": "CREATE VIEW v2 AS SELECT 1"})["error"]
    assert "write_candidate" not in str(t.call("check", {}))


def test_synthetic_data_has_edge_cases() -> None:
    cols = {
        "orders": [
            ("id", "INT"),
            ("user_id", "INT"),
            ("total", "DECIMAL(10,2)"),
            ("created_at", "DATETIME"),
        ]
    }
    sql = synthetic_data(cols, Scale(orders=100))
    assert "FROM seq_1_to_100" in sql and "IS NULL" not in sql
    assert sql.count("% 97 = 0, NULL") == 3  # every non-key column gets NULLs
    assert "INTERVAL 1 SECOND" in sql and "-(5 + seq % 50)" in sql


def test_index_candidate_from_the_analysis() -> None:
    a = {
        "suggestions": [
            {
                "step": "index",
                "actions": [
                    {"proposed_ddl": "CREATE INDEX a ON t (x);"},
                    {"proposed_ddl": "CREATE INDEX b ON u (y);"},
                ],
            }
        ]
    }
    c = index_candidate(a)
    assert c is not None and c.sql.count("CREATE INDEX") == 2 and c.ladder_step == "index"
    assert index_candidate({"suggestions": []}) is None
