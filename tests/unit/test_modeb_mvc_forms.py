"""MVC 5 form-bound models (Mode B / B2) and the HTML page comparison."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import pytest

from lma.modeb.compare import body_equal, html_diff
from lma.modeb.sources import dotnet_spec
from lma.modeb.sources.dotnet_spec import Param, _form_cases, form_model, method_params

ACTION = """
[HttpPost]
[ValidateAntiForgeryToken]
public ActionResult Create([Bind(Include = "Id,Name,Price,OnReorder")] CatalogItem item)
{ return View(item); }
"""


def _prop(name: str, kind: str, **validation: list[str]) -> dict[str, Any]:
    return {"name": name, "json": name.lower(), "type": kind, "kind": kind, "list": False,
            "nullable": False, "validation": validation}  # fmt: skip


MODEL = {"type": "CatalogItem", "properties": [
    _prop("Id", "int"), _prop("Name", "string", Required=[], StringLength=["50"]),
    _prop("Price", "decimal", Range=["0", "1000000"]), _prop("OnReorder", "bool"),
    _prop("Brand", "object"), _prop("Secret", "string"),
]}  # fmt: skip


def test_bind_include_is_read_from_the_parameter() -> None:
    params = method_params(ACTION, "Create", 1)
    assert params is not None and params[0].base == "CatalogItem"
    assert params[0].attrs["Bind"] == ["Id", "Name", "Price", "OnReorder"]


def test_form_model_keeps_bound_simple_properties(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(dotnet_spec, "body_model", lambda *a, **k: {**MODEL, "properties": list(
        MODEL["properties"])})  # fmt: skip
    p = Param("item", "CatalogItem", "form", attrs={"Bind": ["Id", "Name", "Price", "OnReorder"]})
    m = form_model(None, "r", None, p)  # type: ignore[arg-type]
    assert [x["name"] for x in m["properties"]] == ["Id", "Name", "Price", "OnReorder"]
    # no [Bind]: every simple property, never the nested object
    free = form_model(None, "r", None, Param("item", "CatalogItem", "form"))  # type: ignore[arg-type]
    assert [x["name"] for x in free["properties"]] == ["Id", "Name", "Price", "OnReorder", "Secret"]
    assert free["bind"] is None


def test_form_cases_change_one_field_at_a_time() -> None:
    model = {"properties": MODEL["properties"][:4]}
    cases = _form_cases(model, set(), date(2026, 12, 10))
    typical, why = cases[0]
    assert why == "typical form"
    assert typical == {"Id": "1", "Name": "text", "Price": "10.50", "OnReorder": "true"}
    by_why = {w: f for f, w in cases}
    assert "Name" not in by_why["form: Name missing"] and by_why["form: Name empty"]["Name"] == ""
    assert by_why["form: Name too long"]["Name"] == "x" * 51
    assert by_why["form: Price above Range"]["Price"] == "1000001"
    assert by_why["form: Price three decimals"]["Price"] == "1.234"
    assert by_why["form: Id no such row"]["Id"] == "999"
    assert by_why["form: OnReorder not a boolean"]["OnReorder"] == "on"
    assert by_why["form: Name markup"]["Name"] == "<b>x</b>"
    assert by_why["form: lower-case field names"].keys() == {"id", "name", "price", "onreorder"}
    assert by_why["form: empty"] == {}
    # every other case differs from the typical form in exactly one field
    for form, w in cases[1:-3]:
        changed = {k for k in typical.keys() | form.keys() if typical.get(k) != form.get(k)}
        assert len(changed) == 1, w


PAGE = """<html><body><!-- built 1 --><form action="/Catalog/Create" method="post">
<input name="__RequestVerificationToken" type="hidden" value="{token}">
<input class="form-control text-box" id="Name" name="Name" value="{name}">
<span class="field-validation-error">{error}</span></form></body></html>"""


def test_html_pages_are_compared_by_structure() -> None:
    rec = PAGE.format(token="AAA", name="text", error="The Name field is required.")  # noqa: S106
    # token value, attribute order, class order, comments and whitespace do not count
    same = (
        '<html><body><form method="post" action="/Catalog/Create">'
        '<input value="text" name="Name" id="Name" class="text-box form-control">'
        '<span class="field-validation-error">The Name field is required.</span>'
        '<input type="hidden" name="__RequestVerificationToken" value="BBB"></form></body></html>'
    )
    assert body_equal(rec, same, "text/html") == (True, "HTML page")
    # negative controls: another message, another value, no token, another date in the text
    for bad in (
        same.replace("is required", "is needed"),
        same.replace('value="text"', 'value="other"'),
        same.replace('<input type="hidden" name="__RequestVerificationToken" value="BBB">', ""),
    ):
        ok, what = body_equal(rec, bad, "text/html")
        assert not ok and what.startswith("HTML page (")
    dated = rec.replace("is required.", "since 01/02/2020")
    assert html_diff(dated, dated.replace("01/02/2020", "03/04/2021"), "")
    # other content types keep the text comparison
    assert body_equal("a  b", "a b", "text/plain")[0] and not body_equal("a", "b", "text/plain")[0]


def test_own_address_is_masked_only_when_both_sides_carry_it() -> None:
    from lma.modeb.compare import compare_case

    def row(port: int, body: str, base: bool = True) -> dict[str, object]:
        r: dict[str, object] = {
            "id": "c1", "status": 200, "content_type": "text/html", "location": None,
            "body": body, "db_diff": {},
        }  # fmt: skip
        if base:
            r["base"] = f"http://127.0.0.1:{port}"
        return r

    page = '<html><body><img src="http://127.0.0.1:{}/items/1/pic"></body></html>'
    assert compare_case(row(8080, page.format(8080)), row(8000, page.format(8000))) == []
    # a port that hard-codes the legacy address is not its own address: still a difference
    assert compare_case(row(8080, page.format(8080)), row(8000, page.format(8080)))
    # the legacy app knows itself by its IIS port, not the port the request came in on
    iis = {**row(8001, page.format(8080)), "base_also": ["http://127.0.0.1:8080"]}
    assert compare_case(iis, row(8001, page.format(8001))) == []
    # recordings without the address are compared as before
    assert compare_case(row(8080, page.format(8080), False), row(8000, page.format(8000)))


class _FakeMssql:
    """pymssql stand-in: records every batch; fails the first `drop` executes."""

    class Error(Exception):
        pass

    class OperationalError(Error):
        pass

    def __init__(self, drop: int = 0, cut: bool = False) -> None:
        self.drop, self.cut, self.batches, self.connects = drop, cut, [], 0

    def connect(self, **_kw: Any) -> Any:
        self.connects += 1
        outer = self

        class Cursor:
            description: Any = None
            _rows: Any = ()

            def __enter__(self) -> Any:
                return self

            def __exit__(self, *a: Any) -> None:
                return None

            def execute(self, sql: str, args: Any = None) -> None:
                if outer.drop:
                    outer.drop -= 1
                    raise outer.OperationalError("Unexpected EOF from the server")
                outer.batches.append((sql, args))
                done = "lma-batch-done" in sql and not outer.cut
                self.description, self._rows = (
                    ((("x",),), [("lma-batch-done",)]) if done else (None, ())
                )

            def fetchall(self) -> list[Any]:
                return self._rows

            def nextset(self) -> bool:
                return False

        class Conn:
            def cursor(self) -> Cursor:
                return Cursor()

            def close(self) -> None:
                return None

        return Conn()


def _driver_reset(fake: _FakeMssql, monkeypatch: pytest.MonkeyPatch) -> Any:
    import datetime
    import decimal
    import json
    import os
    import re
    import sys
    import time
    import uuid

    from lma.modeb.sqlserver import DB_PY

    monkeypatch.setitem(sys.modules, "pymssql", fake)
    monkeypatch.setenv("LMA_DB_USER", "u")
    monkeypatch.setenv("LMA_DB_PASSWORD", "x")
    table = {"schema": "dbo", "table": "Catalog", "cols": ["Id", "Name"],
             "types": ["int", "nvarchar"], "identity": "Id", "ident": [1, 1, 2],
             "rows": [[1, "a"], [2, "b"]]}  # fmt: skip
    p = {"db": {"kind": "mssql"}, "database": "d", "tables": ["Catalog"],
         "seed": {"tables": {"Catalog": table}, "sequences": {"[dbo].[hilo]": 7}}}  # fmt: skip
    g: dict[str, Any] = {"p": p, "datetime": datetime, "decimal": decimal, "json": json,
                         "os": os, "re": re, "sys": sys, "time": time, "uuid": uuid}  # fmt: skip
    exec(compile(DB_PY, "db_py", "exec"), g)  # noqa: S102 - our own driver source
    return g["reset"]


def test_sql_reset_is_a_few_batches(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _FakeMssql()
    _driver_reset(fake, monkeypatch)()
    assert len(fake.batches) == 3  # constraints off + delete | one table | constraints on
    first, rows, last = (b[0] for b in fake.batches)
    assert first.index("NOCHECK CONSTRAINT ALL") < first.index("DELETE FROM [dbo].[Catalog]")
    assert rows.count("INSERT INTO [dbo].[Catalog]") == 2
    assert rows.index("IDENTITY_INSERT [dbo].[Catalog] ON") < rows.index("INSERT INTO")
    assert "DBCC CHECKIDENT ('[dbo].[Catalog]', RESEED, 2)" in rows
    assert fake.batches[1][1] == (1, "a", 2, "b", "[dbo].[Catalog]")
    assert "WITH CHECK CHECK CONSTRAINT ALL" in last
    assert "ALTER SEQUENCE [dbo].[hilo] RESTART WITH 7" in last


def test_sql_reset_reconnects_after_a_dropped_connection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _FakeMssql(drop=1)
    _driver_reset(fake, monkeypatch)()
    assert fake.connects == 2 and len(fake.batches) == 3


def test_sql_reset_fails_when_a_batch_stops_early(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(RuntimeError, match="did not run to its end"):
        _driver_reset(_FakeMssql(cut=True), monkeypatch)()


def test_clock_values_are_masked_and_stored_dates_are_not() -> None:
    from lma.modeb.compare import mask_clock

    at = 1796887873.0  # 2026-12-10 07:31:13 UTC
    assert mask_clock("<small>VM, 12/10/2026 7:31:13 AM</small>", at) == "<small>VM, <ts></small>"
    assert mask_clock("12/10/2026 1:01:44 PM", at) == "<ts>"  # another time zone
    assert mask_clock("ordered 3/1/2020 9:00:00 AM", at) == "ordered 3/1/2020 9:00:00 AM"
    assert mask_clock("12/10/2026 7:31:13 AM", None) == "12/10/2026 7:31:13 AM"


def test_host_past_its_time_limit_stops_recording() -> None:
    from types import SimpleNamespace

    from lma.modeb.sources.netfx_runtime import NetfxRuntime

    rt = NetfxRuntime(host=None, root=Path("."), solution="s.sln", project_dir="p")  # type: ignore[arg-type]
    assert rt.gone() == "" and rt.machine == ""
    rt._app = SimpleNamespace(machine="VM1", session=SimpleNamespace(labels={"lma-expires": "1"}))  # type: ignore[assignment]
    assert rt.machine == "VM1" and "time limit" in rt.gone()
    rt._app.session.labels["lma-expires"] = "99999999999"  # type: ignore[union-attr]
    assert rt.gone() == ""


def test_cases_the_legacy_app_answers_two_ways_are_flagged_not_compared() -> None:
    from lma.modeb.compare import compare_all, mark_unstable

    def row(cid: str, body: str) -> dict[str, Any]:
        return {"id": cid, "status": 200, "content_type": "text/html", "location": None,
                "body": f"<html><body><span>{body}</span></body></html>", "db_diff": {},
                "base": "http://127.0.0.1:8001"}  # fmt: skip

    cases = [{"id": "c1", "form": {"Price": "1"}}, {"id": "c17", "form": {"Price": "-1"}}]
    earlier = {"cases": cases, "results": [row("c1", "ok"), row("c17", "must be positive")]}
    now = [row("c1", "ok"), row("c17", "must be between 0 and 10")]
    assert mark_unstable(now, cases, earlier) == ["c17"]
    assert "unstable" in now[1] and "unstable" not in now[0]
    # the migrated app is held to the stable case only; the other one is listed
    out = compare_all(now, [row("c1", "ok"), row("c17", "anything")])
    assert (out["passed"], out["total"], out["unstable"]) == (1, 1, ["c17"])
    assert compare_all(now, [row("c1", "different")])["passed"] == 0
    # the mark stays; a case that was sent differently before is not judged
    again = [row("c1", "ok"), row("c17", "must be between 0 and 10")]
    assert mark_unstable(again, cases, {"cases": cases, "results": now}) == ["c17"]
    changed = [{"id": "c1", "form": {"Price": "2"}}, cases[1]]
    fresh = [row("c1", "other"), row("c17", "x")]
    assert mark_unstable(fresh, changed, {"cases": cases, "results": [row("c1", "ok")]}) == []
    assert mark_unstable(fresh, cases, None) == []
