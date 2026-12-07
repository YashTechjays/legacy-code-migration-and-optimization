"""B2 end to end without a model. Needs Docker with mariadb:11.4, lma-python:3.12,
lma-roslyn:2 and the pinned mcr.microsoft.com/dotnet/sdk:8.0 + aspnet:8.0 images (NuGet
restore needs network once). Records GET /api/Quote of the .NET 8 fixture on its real
runtime, then replays scripted ports:
  - a faithful port (Decimal + Math.Round semantics via app.netcompat): verified, hidden
    cases included
  - a naive float port (float + builtin round()): fails, among others on the banker's
    rounding midpoint 2.675 (decimal 2.68, float 2.67), and the rule pack guards fire
  - a Decimal port that rounds half up everywhere: fails on 2.665 (ToEven gives 2.66)
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest

from lma.envresolver.resolve import core_entry, image_present
from lma.ingest.manifest import load_manifest
from lma.migrate.worker import FixResult, FixTask
from lma.modeb.run import ModeBConfig, run_modeb

pytestmark = pytest.mark.integration
ROOT = Path(__file__).parents[2]
_, ENTRY = core_entry(["net8.0"]) or ("", {})
NEEDED = ("mariadb:11.4", "lma-python:3.12", "lma-roslyn:2", ENTRY.get("image", "-"),
          ENTRY.get("runtime", "-"))  # fmt: skip

COMMON = """
from decimal import Decimal, InvalidOperation
from fastapi import APIRouter, Request
from app.netcompat import json_response, problem

router = APIRouter()


def _num(q, name, kind, default, errors):
    raw = q.get(name)
    if raw is None:
        return default
    try:
        return int(raw) if kind is int else Decimal(raw)
    except (InvalidOperation, ValueError):
        errors[name] = [f"The value '{raw}' is not valid."]
        return default


@router.get("/api/Quote")
@router.get("/api/quote")
def quote(request: Request):
    q, errors = request.query_params, {}
    price = _num(q, "price", Decimal, Decimal(0), errors)
    qty = _num(q, "qty", int, 1, errors)
    tax_rate = _num(q, "taxRate", Decimal, Decimal("0.2"), errors)
    disc = _num(q, "discountPct", Decimal, Decimal(0), errors)
    if errors:
        return problem(400, "One or more validation errors occurred.", errors)
    if qty <= 0:
        return json_response({"error": "qty must be positive"}, 400)
    if price < 0 or disc > 100:
        return json_response({"error": "price or discount out of range"}, 400)
"""

FAITHFUL = (
    COMMON
    + """
    from app.netcompat import math_round
    unit = math_round(price, 2)
    subtotal = unit * qty
    discount = math_round(subtotal * disc / Decimal(100), 2, away=True)
    net = subtotal - discount
    tax = math_round(net * tax_rate, 2)
    return json_response({"unitPrice": unit, "quantity": qty, "subtotal": subtotal,
                          "discount": discount, "tax": tax, "total": net + tax,
                          "note": "promo" if disc > 0 else None})
"""
)

NAIVE_FLOAT = (
    COMMON
    + """
    unit = round(float(price), 2)
    subtotal = unit * qty
    discount = round(subtotal * float(disc) / 100, 2)
    net = subtotal - discount
    tax = round(net * float(tax_rate), 2)
    return json_response({"unitPrice": unit, "quantity": qty, "subtotal": subtotal,
                          "discount": discount, "tax": tax, "total": net + tax,
                          "note": "promo" if disc > 0 else None})
"""
)

HALF_UP = (
    COMMON
    + """
    from decimal import ROUND_HALF_UP
    def r2(d):
        e = d.as_tuple().exponent
        return d if -e <= 2 else d.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    unit = r2(price)
    subtotal = unit * qty
    discount = r2(subtotal * disc / Decimal(100))
    net = subtotal - discount
    tax = r2(net * tax_rate)
    return json_response({"unitPrice": unit, "quantity": qty, "subtotal": subtotal,
                          "discount": discount, "tax": tax, "total": net + tax,
                          "note": "promo" if disc > 0 else None})
"""
)


class Writer:
    backend, model = "scripted", "none"

    def __init__(self, code: str) -> None:
        self.code = code

    async def fix(self, task: FixTask, tools: Any) -> FixResult:
        if task.attempt == 1:
            tools.call("write_file", {"path": "app/routes/quote.py", "content": self.code})
        return FixResult(summary="scripted", model="none")


def _run(tmp_path: Path, code: str) -> dict[str, Any]:
    m = load_manifest(ROOT / "tests/fixtures/dotnet/core-api/manifest.yaml", tmp_path)
    r = asyncio.run(
        run_modeb(
            m,
            "orders-api",
            worker=Writer(code),  # type: ignore[arg-type]
            cfg=ModeBConfig(max_attempts=1, only={"GET /api/Quote"}),
            log=lambda _e, _d: None,
        )
    )
    (e,) = r["endpoints"]
    return e


needs = pytest.mark.skipif(not all(image_present(i) for i in NEEDED), reason="images not pulled")


@needs
def test_faithful_port_is_verified_incl_hidden(tmp_path: Path) -> None:
    e = _run(tmp_path, FAITHFUL)
    rp = e["replay"]
    assert e["status"] == "verified", e["detail"]
    assert rp["passed"] == rp["total"] and any(c["hidden"] for c in rp["cases"])


@needs
def test_negative_control_float_port_fails(tmp_path: Path) -> None:
    e = _run(tmp_path, NAIVE_FLOAT)
    assert e["status"] == "failed"
    bad = {c["id"]: c for c in e["replay"]["cases"] if not c["ok"]}
    assert "c02" in bad  # price=2.675: decimal ToEven 2.68, float 2.67
    assert "2.67" in " ".join(bad["c02"]["problems"])


@needs
def test_negative_control_half_up_port_fails(tmp_path: Path) -> None:
    e = _run(tmp_path, HALF_UP)
    assert e["status"] == "failed"
    bad = {c["id"] for c in e["replay"]["cases"] if not c["ok"]}
    assert "c03" in bad  # price=2.665: ToEven 2.66, half up 2.67
