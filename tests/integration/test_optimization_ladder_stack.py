"""Needs Docker with mariadb:11.4, lma-python:3.12, redis:7-alpine and lma-python-opt:3.12
(`make opt-image`). Ladder steps (c)-(f) for the demo monthly revenue report on a small
sandbox (no model)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from lma.envresolver.resolve import image_present
from lma.ingest.manifest import load_manifest
from lma.optimize.evaluate import Candidate
from lma.optimize.ladder import (
    control_reports,
    evaluate_summary,
    invalidation_writes,
    requests_for,
    schema_cols,
    summary_candidate,
)
from lma.optimize.run import probes_for, sql_objects
from lma.optimize.sandbox import FROZEN_EPOCH, Scale
from lma.optimize.serving import evaluate_serving, serving_verdicts

IMAGES = ("mariadb:11.4", "lma-python:3.12", "redis:7-alpine", "lma-python-opt:3.12")
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not all(image_present(i) for i in IMAGES), reason="images"),
]
ROOT = Path(__file__).parents[2]
SMALL = Scale(users=100, orders=3000)
NAMES = ["sp_monthly_revenue_report", "v_monthly_revenue"]
INDEXES = """CREATE INDEX ix_invoices_order_id_status ON invoices (order_id, status);
CREATE INDEX ix_orders_created_at ON orders (created_at);
"""


@pytest.fixture(scope="module")
def setup() -> tuple[Any, dict[str, tuple[str, str]], list[Any]]:
    m = load_manifest(ROOT / "demo-targets/manifest.yaml")
    objs = sql_objects(m)
    probes, _ = probes_for(NAMES, objs)
    return m, objs, probes


def test_summary_table_is_identical_also_after_writes(setup: Any, tmp_path: Path) -> None:
    m, objs, probes = setup
    c, bv, _ = summary_candidate(objs, NAMES, schema_cols(m), INDEXES)
    assert c is not None and bv is not None
    legacy = {n: objs[n][1] for n in NAMES}
    v, extra = evaluate_summary(
        m, c, bv, legacy, probes, database="shop", work=tmp_path, scale=SMALL, runs=1
    )
    assert v.status == "accepted", v.why
    ir = extra["incremental_refresh"]
    assert ir["identical_after_writes"]
    assert ir["results_changed_by_writes"]  # the writes really moved the report
    assert not [w for w in ir["writes"] if w.get("error")]


def test_negative_control_summary_without_invoice_triggers_is_rejected(
    setup: Any, tmp_path: Path
) -> None:
    """Drop the refresh triggers on invoices: reads still match right after the build, but
    writes to invoices leave the summary stale, and the after-writes check must catch it."""
    m, objs, probes = setup
    c, bv, _ = summary_candidate(objs, NAMES, schema_cols(m), INDEXES)
    assert c is not None and bv is not None
    mutant = c.sql + "".join(
        f"DROP TRIGGER lma_sum_v_monthly_revenue_invoices_{t};\n" for t in ("ai", "au", "ad")
    )
    bad = Candidate(
        "summary-mutant", "summary_table", "no invoice triggers", mutant, "test", "summary_table"
    )
    legacy = {n: objs[n][1] for n in NAMES}
    v, extra = evaluate_summary(
        m, bad, bv, legacy, probes, database="shop", work=tmp_path, scale=SMALL, runs=1
    )
    assert v.status == "rejected"
    assert not extra["incremental_refresh"]["identical_after_writes"]
    assert any(w.startswith("after writes:") for w in v.why)


def test_cache_blobs_and_jobs_on_the_sandbox(setup: Any, tmp_path: Path) -> None:
    m, _objs, probes = setup
    reads = {"monthly_revenue": ["invoices", "orders"], "daily_revenue": ["invoices", "orders"]}
    reqs = requests_for("monthly_revenue", probes, ["sp_monthly_revenue_report"])
    writes = invalidation_writes(schema_cols(m), reads["monthly_revenue"])
    raw = evaluate_serving(
        m,
        reqs,
        reads | control_reports(writes, reads),
        writes,
        as_of=FROZEN_EPOCH,
        ttl_s=300,
        vary_by=["tenant", "role", "user"],
        database="shop",
        work=tmp_path,
        scale=SMALL,
        runs=1,
        hit_runs=10,
    )
    failed = [c for c in raw["checks"] if not c["ok"]]
    assert not failed, failed
    verdicts = {v["step"]: v for v in serving_verdicts(raw)}
    assert all(v["status"] == "accepted" for v in verdicts.values()), verdicts
    inval = {i["table"]: i for i in raw["invalidation"]}
    # the control entry reads only users: dropped by the users write, kept by the others
    assert inval["users"]["invalidated_reports"] == ["lma_control_users"]
    assert inval["orders"]["invalidated_reports"] == ["daily_revenue", "monthly_revenue"]
    assert inval["orders"]["entries_kept"] == 1 and not inval["orders"]["wrong"]
    assert raw["drift"]["sp_monthly_revenue_report(2024)"]["plus_1_day"]  # rolling window
    assert not (tmp_path / "blobs").exists()


def test_negative_control_cache_map_missing_a_table_is_caught(setup: Any, tmp_path: Path) -> None:
    """Build the cache with a map that forgets monthly_revenue reads invoices (a missed graph
    edge): the write to invoices must be reported as not invalidating it, and the served
    result must differ from live after the write."""
    m, _objs, probes = setup
    reads = {"monthly_revenue": ["invoices", "orders"], "daily_revenue": ["invoices", "orders"]}
    wrong = {**reads, "monthly_revenue": ["orders"]}
    reqs = requests_for("monthly_revenue", probes, ["sp_monthly_revenue_report"])
    writes = [
        w
        for w in invalidation_writes(schema_cols(m), reads["monthly_revenue"])
        if w["table"] == "invoices"
    ]
    raw = evaluate_serving(
        m,
        reqs,
        reads,
        writes,
        as_of=FROZEN_EPOCH,
        ttl_s=300,
        vary_by=["tenant", "role", "user"],
        database="shop",
        work=tmp_path,
        scale=SMALL,
        runs=1,
        hit_runs=2,
        cache_reads=wrong,
    )
    inv = raw["invalidation"][0]
    assert inv["invalidated_reports"] == ["daily_revenue"]
    assert inv["wrong"]  # monthly_revenue entries kept although it reads invoices
    failed = {c["check"] for c in raw["checks"] if not c["ok"]}
    assert "write to invoices: exactly the reports reading it are invalidated" in failed
    if inv["results_changed"]:  # the insert moved a probe: then a stale value was served
        assert "write to invoices: served result equals live after the write" in failed
