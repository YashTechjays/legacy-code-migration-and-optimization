# ruff: noqa: E501, S608
"""Needs Docker with mariadb:11.4 and lma-python:3.12. Evaluates optimization candidates
for the demo monthly revenue report on the sandbox (no model)."""

from __future__ import annotations

from pathlib import Path

import pytest

from lma.envresolver.resolve import image_present
from lma.ingest.manifest import load_manifest
from lma.optimize.evaluate import Candidate, evaluate
from lma.optimize.run import probes_for, sql_objects
from lma.optimize.sandbox import Scale

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not all(image_present(i) for i in ("mariadb:11.4", "lma-python:3.12")), reason="images"
    ),
]
ROOT = Path(__file__).parents[2]
SMALL = Scale(users=100, orders=3000)

INDEXES = """CREATE INDEX ix_invoices_order_id_status ON invoices (order_id, status);
CREATE INDEX ix_orders_created_at ON orders (created_at);
"""

_HEAD = "DROP PROCEDURE IF EXISTS sp_monthly_revenue_report;\nDELIMITER //\nCREATE PROCEDURE sp_monthly_revenue_report(IN p_year INT)\nBEGIN\n"
_CUSTOMERS = (
    "(SELECT COUNT(DISTINCT user_id) FROM orders WHERE DATE_FORMAT(created_at, '%Y-%m') = v.month)"
)

NO_CURSOR = (
    _HEAD
    + f"""  SELECT v.month, CAST(v.revenue AS DECIMAL(12,2)) AS revenue, CAST(v.paid_amount AS DECIMAL(12,2)) AS paid,
         v.open_invoices, {_CUSTOMERS} AS customers
  FROM v_monthly_revenue v WHERE LEFT(v.month, 4) = p_year ORDER BY v.month;
END //
DELIMITER ;
"""
)

# drops the legacy quirk: an order with two invoices counts twice in the legacy revenue
NO_QUIRK = (
    _HEAD
    + f"""  SELECT v.month,
         CAST((SELECT SUM(o.total) FROM orders o WHERE DATE_FORMAT(o.created_at, '%Y-%m') = v.month
               AND o.created_at >= DATE_SUB(NOW(), INTERVAL 24 MONTH)) AS DECIMAL(12,2)) AS revenue,
         CAST(v.paid_amount AS DECIMAL(12,2)) AS paid, v.open_invoices, {_CUSTOMERS} AS customers
  FROM v_monthly_revenue v WHERE LEFT(v.month, 4) = p_year ORDER BY v.month;
END //
DELIMITER ;
"""
)


@pytest.fixture(scope="module")
def setup() -> tuple[object, list[object]]:
    m = load_manifest(ROOT / "demo-targets/manifest.yaml")
    probes, _ = probes_for(["sp_monthly_revenue_report", "v_monthly_revenue"], sql_objects(m))
    return m, probes


@pytest.mark.parametrize(
    ("cid", "sql", "parity", "status"),
    [
        ("index", INDEXES, True, "accepted"),
        ("no-cursor", NO_CURSOR, True, None),
        ("no-quirk", NO_QUIRK, False, "rejected"),
    ],
)
def test_candidates(
    setup: tuple[object, list[object]],
    tmp_path: Path,
    cid: str,
    sql: str,
    parity: bool,
    status: str | None,
) -> None:
    m, probes = setup
    v = evaluate(
        m,
        Candidate(cid, "rewrite", cid, sql, "test", "rewrite"),
        probes,  # type: ignore[arg-type]
        database="shop",
        work=tmp_path,
        scale=SMALL,
        runs=1,
    )
    assert all(v.parity.values()) is parity, v.why
    if status:
        assert v.status == status, v.why
    if not parity:
        assert any("results differ" in w for w in v.why)
