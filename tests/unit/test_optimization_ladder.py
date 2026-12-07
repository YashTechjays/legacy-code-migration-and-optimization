"""Optimization ladder steps (c)-(f): freshness policy, time-dependent SQL, the summary-table
generator, the serving layer (cache isolation, exact invalidation, encryption, async jobs)
and the ladder recommendation. No Docker: the live proof is tests/integration."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest
import yaml

from lma.graph.build import build_project
from lma.ingest.manifest import FreshnessSigner, load_manifest
from lma.optimize.ladder import (
    invalidation_writes,
    recommend,
    render_ladder,
    report_tables,
    schema_cols,
    summary_candidate,
    table_writers,
)
from lma.optimize.policy import FreshnessPolicy, PolicyError, load_policy
from lma.optimize.run import sql_objects
from lma.optimize.runtime.report_cache import (
    BlobStore,
    ReportCache,
    ReportJobs,
    Scope,
    Sealer,
    SealError,
    canonical,
    outbox_ddl,
)
from lma.optimize.signoff import generate_keypair, load_private_key, public_key_b64, sign
from lma.optimize.summary import NotCovered, parse_bucket_view
from lma.optimize.timedep import clock_uses, summarize

ROOT = Path(__file__).parents[2]
DEMO = ROOT / "demo-targets"
NAMES = ["sp_monthly_revenue_report", "v_monthly_revenue"]
A = Scope("tenant-a", "finance", "alice")


class FakeKV:
    def __init__(self) -> None:
        self.d: dict[str, Any] = {}

    def get(self, name: str) -> Any:
        return self.d.get(name)

    def set(self, name: str, value: Any, ex: int | None = None) -> None:
        self.d[name] = value

    def incr(self, name: str) -> int:
        self.d[name] = int(self.d.get(name) or 0) + 1
        return int(self.d[name])

    def delete(self, *names: str) -> int:
        return sum(self.d.pop(n, None) is not None for n in names)

    def rpush(self, name: str, *values: Any) -> int:
        self.d.setdefault(name, []).extend(values)
        return len(self.d[name])

    def lpop(self, name: str) -> Any:
        q = self.d.get(name) or []
        return q.pop(0) if q else None


@pytest.fixture(scope="module")
def demo() -> tuple[Any, dict[str, tuple[str, str]], dict[str, list[tuple[str, str]]]]:
    m = load_manifest(DEMO / "manifest.yaml")
    return m, sql_objects(m), schema_cols(m)


# ------------------------------------------------------------------ policy
def test_demo_policy_is_unsigned_and_buckets_as_of() -> None:
    p = load_policy(DEMO / "optimization-policy.yaml", "monthly_revenue")
    assert p.freshness == "max_staleness" and p.staleness_s == 300
    assert not p.approved  # nobody signed it off: the agent never fills this in
    assert p.as_of(1_796_040_123) == 1_796_040_000
    assert p.allows("cache")[0] and not p.allows("pre_generate")[0]  # 5 min is too short


def test_default_policy_is_real_time_and_blocks_serving(tmp_path: Path) -> None:
    p = load_policy(None, "monthly_revenue")
    assert p.freshness == "real_time" and p.as_of(123) == 123
    assert not p.allows("cache")[0] and not p.allows("pre_generate")[0]
    f = tmp_path / "p.yaml"
    f.write_text("reports:\n  r:\n    freshness: daily\n    vary_by: [tenant]\n")
    with pytest.raises(PolicyError, match="verified client signature"):
        load_policy(f, "r")  # narrowing the cache scope needs a signature
    f.write_text("reports:\n  r:\n    freshness: hourly\n")
    with pytest.raises(PolicyError):
        load_policy(f, "r")
    f.write_text(
        "reports:\n  r:\n    freshness: daily\n    approved_by: Client CFO\n"
        "    approved_on: 2026-12-01\n"
    )
    old = load_policy(f, "r")  # free text from before signatures: loads, approves nothing
    assert not old.approved and old.status is not None and old.status.state == "unsigned"
    assert old.as_of(86_400 * 3 + 5) == 86_400 * 3


# ------------------------------------------------------------------ time-dependent SQL
def test_clock_reads_found_with_lines_and_pinnability(demo: Any) -> None:
    _, objs, _ = demo
    path, text = objs["v_monthly_revenue"]
    uses = clock_uses("v_monthly_revenue", path, text)
    assert [(u.function, u.line, u.pinnable) for u in uses] == [("NOW", 15, True)]
    sql = "-- NOW() in a comment\nSELECT UNIX_TIMESTAMP(created_at), GETDATE(), CURRENT_DATE"
    got = {u.function: u.pinnable for u in clock_uses("x", "x.sql", sql)}
    assert got == {"GETDATE": False, "CURRENT_DATE": True}
    s = summarize(uses, {"p(2024)": {"plus_1_day": True, "plus_31_days": True}})
    assert s["time_dependent"] and s["closed_periods_immutable"] is False
    assert s["probes_that_drift"] == ["p(2024)"]


# ------------------------------------------------------------------ (c) summary table
def test_summary_candidate_for_the_demo_report(demo: Any) -> None:
    _, objs, cols = demo
    c, bv, notes = summary_candidate(objs, NAMES, cols, "CREATE INDEX ix ON orders (created_at);")
    assert c is not None and bv is not None and notes == []
    roles = {x.name: x.role for x in bv.cols}
    assert roles == {
        "month": "key",
        "order_count": "windowed",
        "revenue": "windowed",
        "paid_amount": "windowed",
        "open_invoices": "bucket_wide",
    }
    assert bv.window == ("24", "MONTH") and bv.links == {"invoices": ("order_id", "id")}
    assert [x.name for x in bv.extra] == ["x_customers"]  # the per-row query in the cursor
    sql = c.sql
    for trg in ("orders_ai", "orders_au", "orders_ad", "invoices_ai", "invoices_au", "invoices_ad"):
        assert f"lma_sum_v_monthly_revenue_{trg}" in sql
    assert "CREATE INDEX ix ON orders" in sql  # the accepted index is a prerequisite
    assert "UNION ALL" in sql  # the bucket the window cuts is aggregated live
    assert (
        "DATE_FORMAT(created_at"
        not in sql.split("CREATE PROCEDURE lma_refresh")[1].split("END //")[0]
    )  # refresh is sargable
    assert "CURSOR" not in sql.split("CREATE PROCEDURE sp_monthly_revenue_report")[1]


def test_shapes_outside_the_pattern_are_reported_not_guessed() -> None:
    cols = {"orders": [("id", "INT"), ("created_at", "DATETIME"), ("total", "DECIMAL(10,2)")]}
    no_window = (
        "CREATE VIEW v AS SELECT DATE_FORMAT(o.created_at, '%Y-%m') AS m, SUM(o.total) AS t "
        "FROM orders o GROUP BY DATE_FORMAT(o.created_at, '%Y-%m')"
    )
    with pytest.raises(NotCovered, match="window"):
        parse_bucket_view("v", no_window, cols)
    by_id = "CREATE VIEW v AS SELECT o.id, SUM(o.total) AS t FROM orders o GROUP BY o.id"
    with pytest.raises(NotCovered, match="time bucket"):
        parse_bucket_view("v", by_id, cols)


# ------------------------------------------------------------------ (d) cache
def _cache(reads: dict[str, list[str]]) -> tuple[ReportCache, FakeKV]:
    kv = FakeKV()
    return ReportCache(kv, Sealer(os.urandom(32)), os.urandom(32), reads, ttl_s=300), kv


def test_scopes_never_share_entries_and_forged_copies_are_refused() -> None:
    cache, kv = _cache({"r": ["t"]})
    res = {"columns": ["month"], "rows": [["2026-01"]]}
    assert cache.get_or_compute("r", {"y": 1}, A, 0, lambda: res) == (res, False)
    assert cache.get_or_compute("r", {"y": 1}, A, 0, lambda: {})[1] is True
    sentinel = {"columns": ["s"], "rows": []}
    for other in (
        Scope("tenant-b", "finance", "alice"),
        Scope("tenant-a", "auditor", "alice"),
        Scope("tenant-a", "finance", "bob"),
    ):
        assert cache.get_or_compute("r", {"y": 1}, other, 0, lambda: sentinel) == (sentinel, False)
    b = Scope("tenant-c", "finance", "carol")
    ka, kb = (cache.key("r", {"y": 1}, s, 0, 0) for s in (A, b))
    kv.d[kb] = kv.d[ka]  # A's sealed value copied under C's key
    assert cache.get_or_compute("r", {"y": 1}, b, 0, lambda: sentinel) == (sentinel, False)
    assert cache.stats["rejected"] == 1
    assert not any(s in k for k in kv.d for s in ("tenant", "alice", "finance", ":r:"))
    assert b"2026-01" not in kv.d[ka]  # encrypted at rest
    with pytest.raises(ValueError):
        Scope("", "finance", "alice")
    with pytest.raises(KeyError):
        cache.get_or_compute("unknown", {}, A, 0, lambda: res)  # no READS map: never cached


def test_a_write_invalidates_exactly_the_reports_that_read_the_table() -> None:
    cache, _ = _cache({"r1": ["orders", "invoices"], "r2": ["users"], "r3": ["invoices"]})
    for r in ("r1", "r2", "r3"):
        cache.get_or_compute(r, {}, A, 0, lambda: {"rows": []})
    assert cache.on_write("INVOICES") == ["r1", "r3"]
    assert [
        cache.get_or_compute(r, {}, A, 0, lambda: {"rows": []})[1] for r in ("r1", "r2", "r3")
    ] == [False, True, False]
    assert cache.on_write("payments") == []


def test_a_result_computed_across_a_write_is_not_stored() -> None:
    cache, _ = _cache({"r": ["t"]})

    def slow() -> dict[str, Any]:
        cache.on_write("t")  # a write lands while the report runs
        return {"rows": [[1]]}

    cache.get_or_compute("r", {}, A, 0, slow)
    assert cache.stats["not_stored"] == 1
    assert cache.get_or_compute("r", {}, A, 0, lambda: {"rows": [[2]]})[1] is False


def test_outbox_triggers_cover_every_read_table() -> None:
    ddl = outbox_ddl(["orders", "invoices"])
    assert len(ddl) == 1 + 6 and all("lma_change_log" in s for s in ddl)
    with pytest.raises(ValueError):
        outbox_ddl(["orders; DROP TABLE x"])


# ------------------------------------------------------------------ (e) blobs, (f) jobs
def test_blobs_are_sealed_bound_to_scope_and_tamper_evident(tmp_path: Path) -> None:
    key, secret = os.urandom(32), os.urandom(32)
    store = BlobStore(tmp_path, Sealer(key), secret)
    res = {"columns": ["month", "revenue"], "rows": [["2026-01", "41568.05"]]}
    p = store.put("r", {"y": 2026}, A, 100, res)
    assert store.get("r", {"y": 2026}, A, 100) == res
    raw = p.read_bytes()
    assert b"41568.05" not in raw and b"2026-01" not in raw and "tenant" not in p.name
    with pytest.raises(SealError):
        BlobStore(tmp_path, Sealer(os.urandom(32)), secret).get("r", {"y": 2026}, A, 100)
    b = Scope("tenant-b", "finance", "bob")
    store.path("r", {"y": 2026}, b, 100).write_bytes(raw)
    with pytest.raises(SealError):
        store.get("r", {"y": 2026}, b, 100)
    t = bytearray(raw)
    t[-3] ^= 1
    p.write_bytes(bytes(t))
    with pytest.raises(SealError):
        store.get("r", {"y": 2026}, A, 100)
    assert store.get("r", {"y": 2026}, A, 400) is None  # next as-of bucket: not this blob
    with pytest.raises(SealError):
        Sealer(key).open(raw, canonical("r", {"y": 2025}, A, 100))


def test_async_jobs_run_once_and_stay_private() -> None:
    jobs = ReportJobs(FakeKV(), Sealer(os.urandom(32)))
    jid = jobs.submit("r", {"y": 1}, A, 100)
    assert jobs.status(jid, A)["status"] == "queued"
    ran: list[tuple[str, int]] = []
    done: list[str] = []

    def run(rep: str, params: dict[str, Any], as_of: int) -> dict[str, Any]:
        ran.append((rep, as_of))
        return {"rows": [[1]]}

    assert jobs.work_once(run, notify=lambda j, s: done.append(s)) == jid
    assert jobs.work_once(run) is None and ran == [("r", 100)] and done == ["done"]
    assert jobs.status(jid, A) == {
        "status": "done",
        "as_of": 100,
        "report": "r",
        "result": {"rows": [[1]]},
    }
    assert jobs.status(jid, Scope("tenant-b", "finance", "alice")) == {"status": "unknown"}
    bad = jobs.submit("r", {}, A, 1)
    jobs.work_once(lambda *_: 1 / 0)
    assert jobs.status(bad, A)["status"] == "failed"


# ------------------------------------------------------------------ graph + ladder
def test_reads_and_writers_come_from_the_graph(demo: Any) -> None:
    m, _, cols = demo
    g, _ = build_project(m)
    reads = report_tables(g)
    assert reads["monthly_revenue"] == ["invoices", "orders"]
    assert reads["daily_revenue"] == ["invoices", "orders"]
    w = table_writers(g)
    assert [x["function"] for x in w["orders"]] == ["Function:shop-web:place_order"]
    assert w["orders"][0]["cite"] == "[shop-web/checkout.php:L12-L12]"
    writes = invalidation_writes(cols, reads["monthly_revenue"])
    assert [x["table"] for x in writes] == ["users", "invoices", "orders"]


def _steps() -> list[dict[str, Any]]:
    def mk(step: str, ms: float) -> dict[str, Any]:
        return {"step": step, "status": "accepted", "per_request_ms": ms}

    return [
        mk("rewrite", 8.0),
        mk("index", 200.0),
        mk("rewrite+index", 6.0),
        mk("summary_table", 1.0),
        mk("cache", 0.2),
        mk("pre_generate", 0.3),
        mk("async_job", 0.5),
    ]


def _signed(tmp_path: Path, entry: dict[str, Any]) -> FreshnessPolicy:
    """A policy signed by a synthetic signer whose key lives only in tmp_path."""
    sk = load_private_key(generate_keypair()[0])
    signer = FreshnessSigner(name="Example Client QA", public_key=public_key_b64(sk))
    block = sign(sk, "demo", "r", {**FreshnessPolicy("r").fields(), **entry}, signer.name, "d")
    f = tmp_path / "signed.yaml"
    f.write_text(yaml.safe_dump({"reports": {"r": {**entry, "signoff": block}}}))
    return load_policy(f, "r", project="demo", signers=[signer])


def test_ladder_recommends_the_cheapest_step_that_meets_the_target(tmp_path: Path) -> None:
    pol = FreshnessPolicy("r", freshness="max_staleness", max_staleness_s=300, target_ms=50)
    got = {s["step"]: s["recommendation"] for s in recommend(_steps(), pol, 2000.0)}
    assert got["rewrite"].startswith("recommended")
    assert got["summary_table"].startswith("not needed")
    assert got["cache"].startswith("awaiting")  # no sign-off
    assert got["pre_generate"].startswith("not allowed")  # 5 min staleness
    assert got["async_job"].startswith("not needed")  # 2 s < async_over_ms
    entry = {"freshness": "daily", "target_ms": 0.25, "async_over_ms": 1000}
    free_text = FreshnessPolicy("r", **entry, approved_by="CFO", approved_on="2026-12-01")
    got1 = {s["step"]: s["recommendation"] for s in recommend(_steps(), free_text, 2000.0)}
    assert got1["cache"].startswith("awaiting")  # free text is not a sign-off
    pol2 = _signed(tmp_path, entry)
    assert pol2.approved
    got2 = {s["step"]: s["recommendation"] for s in recommend(_steps(), pol2, 2000.0)}
    assert got2["summary_table"].startswith("accepted, but")
    assert got2["cache"].startswith("recommended")
    assert got2["pre_generate"].startswith("not needed")
    assert got2["async_job"].startswith("recommended")


def test_render_ladder_states_sign_off_and_steps() -> None:
    pol = FreshnessPolicy("r", freshness="max_staleness", max_staleness_s=300, target_ms=50)
    lad = {"policy": pol.as_dict(), "steps": recommend(_steps(), pol, 100.0)}
    md = "\n".join(render_ladder(lad))
    assert "Client sign-off: **not approved**" in md
    assert md.count("| **accepted** |") == 7
    assert md.index("rewrite") < md.index("summary_table") < md.index("async_job")
