"""app/netcompat.py (the B2 skeleton helper) against .NET 8 output. The expected strings were
printed by a .NET 8 program (mcr.microsoft.com/dotnet/sdk:8.0, System.Text.Json defaults,
Math.Round) in this repo on 2026-12-07."""

from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal as D

import pytest

pytest.importorskip("fastapi")
from lma.modeb.skeleton import netcompat as nc

# (C# expression, .NET 8 JSON output, Python equivalent)
CASES = [
    ("33.250m/100m", "0.3325", lambda: D("33.250") / D(100)),
    ("10.00m/100m", "0.10", lambda: D("10.00") / D(100)),
    ("10m/4m", "2.5", lambda: D(10) / D(4)),
    ("1.50m/0.5m", "3.0", lambda: D("1.50") / D("0.5")),
    ("100m/100m", "1", lambda: D(100) / D(100)),
    ("1m/3m", "0.3333333333333333333333333333", lambda: D(1) / D(3)),
    ("Math.Round(2.0m,2)", "2.0", lambda: nc.math_round(D("2.0"), 2)),
    ("Math.Round(2.675m,2)", "2.68", lambda: nc.math_round(D("2.675"), 2)),
    ("Math.Round(2.665m,2,AwayFromZero)", "2.67", lambda: nc.math_round(D("2.665"), 2, True)),
    ("Math.Round(-2.5m)", "-2", lambda: nc.math_round(D("-2.5"))),
    ("Math.Round(2.50m,1)", "2.5", lambda: nc.math_round(D("2.50"), 1)),
    ('decimal.Parse("1e3")', "1000", lambda: D("1e3")),
]


@pytest.mark.parametrize(("expr", "dotnet", "py"), CASES, ids=[c[0] for c in CASES])
def test_decimal_text_matches_dotnet(expr: str, dotnet: str, py: object) -> None:
    assert nc.dumps(py()) == dotnet  # type: ignore[operator]


def test_float_round_differs_from_dotnet() -> None:
    """The negative control's premise: float rounding is not Math.Round on decimal."""
    assert round(2.675, 2) == 2.67  # .NET decimal: 2.68
    assert str(round(D("2.0"), 2)) == "2.00"  # .NET Math.Round(2.0m, 2): 2.0


def test_datetimes_like_system_text_json() -> None:
    assert nc.dumps(datetime(2026, 11, 30, 10, 1, 0)) == '"2026-11-30T10:01:00"'
    assert nc.dumps(datetime(2026, 11, 30, 10, 1, 0, 123450)) == '"2026-11-30T10:01:00.12345"'
    assert nc.dotnet_datetime(datetime(2026, 12, 7, 7, 43, 29, 890086), utc_kind=True) == (
        "2026-12-07T07:43:29.890086Z"
    )


def test_dumps_compact_and_problem_shape() -> None:
    assert nc.dumps({"a": [D("0.00"), None, "é€"]}) == '{"a":[0.00,null,"é€"]}'
    r = nc.problem(400, "One or more validation errors occurred.", {"qty": ["bad"]})
    body = json.loads(r.body)
    assert r.status_code == 400 and r.media_type.startswith("application/problem+json")
    assert body["type"] == "https://tools.ietf.org/html/rfc9110#section-15.5.1"
    assert body["errors"] == {"qty": ["bad"]} and body["traceId"].startswith("00-")
