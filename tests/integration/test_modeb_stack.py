# ruff: noqa: E501
"""Needs Docker with mariadb:11.4, lma-php:5.6 and lma-python:3.12 (`lma env demo-targets
--build`). Records the legacy invoice endpoint for real and proves the replay catches a
naive port and an overfitted one (no model: scripted workers)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest

from lma.envresolver.resolve import image_present
from lma.ingest.manifest import load_manifest
from lma.migrate.worker import FixResult, FixTask
from lma.modeb.run import ModeBConfig, run_modeb

pytestmark = pytest.mark.integration
ROOT = Path(__file__).parents[2]
NEEDED = ("mariadb:11.4", "lma-php:5.6", "lma-python:3.12")

NAIVE = """
from fastapi import APIRouter, Request
from fastapi.responses import Response
from sqlalchemy import text
from app.db import engine

router = APIRouter()


@router.api_route("/api/invoice", methods=["GET", "POST"])
async def invoice(request: Request):
    form = await request.form() if request.method == "POST" else {}
    raw = form.get("order_id", "0")
    order_id = int(raw) if str(raw).lstrip("-").isdigit() else 0   # wrong: "2x" is 2 in PHP
    with engine.begin() as c:
        row = c.execute(text("SELECT user_id, total FROM orders WHERE id=:i"), {"i": order_id}).first()
        c.execute(text("INSERT INTO invoices (order_id, user_id, amount, status) VALUES (:o,:u,:a,'open')"),
                  {"o": order_id, "u": row[0] if row else None, "a": row[1] if row else None})
        new_id = c.execute(text("SELECT LAST_INSERT_ID()")).scalar()
    return Response('{"invoice_id":"%s"}' % new_id, media_type="application/json")
"""

OVERFIT = """
from fastapi import APIRouter
from fastapi.responses import Response

router = APIRouter()


@router.api_route("/api/invoice", methods=["GET", "POST"])
async def invoice():
    return Response('{"invoice_id":"4"}', media_type="application/json")
"""


class Writer:
    backend, model = "scripted", "none"

    def __init__(self, code: str) -> None:
        self.code = code

    async def fix(self, task: FixTask, tools: Any) -> FixResult:
        if task.attempt == 1:
            tools.call("write_file", {"path": "app/routes/invoice.py", "content": self.code})
        return FixResult(summary="scripted", model="none")


@pytest.mark.skipif(not all(image_present(i) for i in NEEDED), reason="images not built")
@pytest.mark.parametrize(("code", "expect"), [(NAIVE, "naive"), (OVERFIT, "overfit")])
def test_replay_rejects_wrong_ports(tmp_path: Path, code: str, expect: str) -> None:
    m = load_manifest(ROOT / "demo-targets/manifest.yaml", tmp_path)
    r = asyncio.run(
        run_modeb(
            m,
            "billing-api",
            worker=Writer(code),  # type: ignore[arg-type]
            cfg=ModeBConfig(max_attempts=2),
            log=lambda _e, _d: None,
        )
    )
    (e,) = r["endpoints"]
    assert e["status"] in {"failed", "needs-review"}
    rp = e["replay"]
    assert rp["passed"] < rp["total"]
    if expect == "naive":
        bad = {c["id"] for c in rp["cases"] if not c["ok"]}
        assert "post-4" in bad  # "2x": PHP (int) gives 2, the naive port gives 0
    else:
        assert not rp["db_ok"]  # never writes the invoice
