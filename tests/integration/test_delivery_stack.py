# ruff: noqa: E501
"""Needs Docker with mariadb:11.4, lma-php:5.6, lma-python:3.12 and nginx:1.27-alpine.
Runs the generated strangler config for real in front of legacy PHP and the new app, and
the data-script sandbox dry run. No model: the port is scripted."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from lma.delivery.data import dry_run
from lma.delivery.run import deliver_modeb
from lma.envresolver.resolve import image_present
from lma.ingest.manifest import load_manifest
from lma.modeb.run import ModeBConfig, run_modeb
from tests.integration.test_modeb_stack import NAIVE, Writer

pytestmark = pytest.mark.integration
ROOT = Path(__file__).parents[2]
NEEDED = ("mariadb:11.4", "lma-php:5.6", "lma-python:3.12", "nginx:1.27-alpine")
needs_images = pytest.mark.skipif(
    not all(image_present(i) for i in NEEDED), reason="images not pulled / built"
)

CORRECT = """
import re
from fastapi import APIRouter, Request
from fastapi.responses import Response
from sqlalchemy import text
from app.db import engine

router = APIRouter()
_INT = re.compile(r"[ \\t\\n\\r\\v\\f]*([+-]?\\d+)")


def php_int(v):
    if v is None:
        return 0
    m = _INT.match(v)
    return int(m.group(1)) if m else 0


@router.api_route("/api/invoice", methods=["GET", "POST"])
async def invoice(request: Request):
    form = await request.form() if request.method == "POST" else {}
    oid = php_int(form.get("order_id"))
    with engine.begin() as c:
        row = c.execute(text("SELECT user_id, total FROM orders WHERE id=:i"), {"i": oid}).first()
        c.execute(text("INSERT INTO invoices (order_id, user_id, amount, status) VALUES (:o,:u,:a,'open')"),
                  {"o": oid, "u": row[0] if row else None, "a": row[1] if row else None})
        new_id = c.execute(text("SELECT LAST_INSERT_ID()")).scalar()
    return Response('{"invoice_id":"%s"}' % new_id, media_type="application/json")
"""


@needs_images
@pytest.mark.parametrize(
    ("code", "status", "upstream"), [(CORRECT, "verified", "migrated"), (NAIVE, "failed", "legacy")]
)
def test_strangler_routes_by_evidence_and_keeps_behaviour(
    tmp_path: Path, code: str, status: str, upstream: str
) -> None:
    m = load_manifest(ROOT / "demo-targets/manifest.yaml", tmp_path)
    r = asyncio.run(
        run_modeb(
            m,
            "billing-api",
            worker=Writer(code),
            cfg=ModeBConfig(max_attempts=1),  # type: ignore[arg-type]
            log=lambda _e, _d: None,
        )
    )
    assert r["endpoints"][0]["status"] == status
    d = deliver_modeb(m, "billing-api")
    (e,) = d["strangler"]["endpoints"]
    assert e["expected_upstream"] == upstream and e["upstreams"] == [upstream]
    assert e["ok"] and e["passed"] == e["cases"] == 9, e
    assert d["bundles"]["series_check"]["ok"]
    delivered = [b["unit"] for b in d["bundles"]["bundles"]]
    assert ("/api/invoice" in delivered) == (status == "verified")
    assert (tmp_path / "demo/delivery/billing-api/strangler.nginx.conf").is_file()


@needs_images
def test_data_dry_run_reports_lost_rows_and_script_errors(tmp_path: Path) -> None:
    m = load_manifest(ROOT / "demo-targets/manifest.yaml", tmp_path)
    purge = tmp_path / "purge.sql"
    purge.write_text("DELETE FROM invoices WHERE status = 'open';\n")
    r = dry_run(m, purge, "shop", tmp_path / "work")
    assert r["ok"] and r["rows_lost"] == ["invoices"]
    broken = tmp_path / "broken.sql"
    broken.write_text("ALTER TABLE no_such_table ADD x INT;\n")
    r = dry_run(m, broken, "shop", tmp_path / "work")
    assert r["ran"] and not r["ok"] and "no_such_table" in r["script_error"]
