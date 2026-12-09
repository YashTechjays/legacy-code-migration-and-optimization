"""Anti-forgery tokens in Mode B (lma/modeb/antiforgery.py): detection, cases, driver
payload, the migrated app's token module, ASP.NET error pages in recordings, and the
[ActionName] route the form page is found by."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from lma.adapters.dotnet.adapter import _routes
from lma.modeb import antiforgery
from lma.modeb.compare import compare_all, compare_case, error_page, squash_error_pages
from lma.modeb.spec import Case
from lma.modeb.stack import DRIVER_PY

SKEL = Path(antiforgery.__file__).parent / "skeleton"
ACTION = """        // POST: Catalog/Delete/5
        [HttpPost, ActionName("Delete")]
        [ValidateAntiForgeryToken]
        public ActionResult DeleteConfirmed(int id)
        {
            return RedirectToAction("Index");
        }"""
YSOD = ("<html><head><title>The required anti-forgery form field &quot;__RequestVerification"
        "Token&quot; is not present.</title></head><body><h1>Server Error in '/' Application."
        "</h1><pre>at X.Y() in C:\\inetpub\\x.cs:line 12</pre></body></html>")  # fmt: skip


def _attr(name: str, *args: str) -> dict[str, Any]:
    return {"name": name, "args": list(args), "named": {}}


def test_action_name_attribute_gives_the_route() -> None:
    cls = {"name": "CatalogController", "bases": ["Controller"], "attributes": []}
    m = {"name": "DeleteConfirmed", "is_public": True, "is_static": False,
         "attributes": [_attr("HttpPost"), _attr("ActionName", "Delete")]}  # fmt: skip
    assert _routes(cls, m) == [("POST", "/Catalog/Delete", "conventional")]
    m["attributes"] = [_attr("HttpPost")]
    assert _routes(cls, m) == [("POST", "/Catalog/DeleteConfirmed", "conventional")]


def test_required_on_the_action_or_the_class_only() -> None:
    assert antiforgery.required(ACTION, "DeleteConfirmed")
    assert not antiforgery.required(ACTION.replace("[ValidateAntiForgeryToken]", ""),
                                    "DeleteConfirmed")  # fmt: skip
    # the attribute of the next method, or a mention in the body, does not count
    later = "public ActionResult A(int id)\n{ }\n[ValidateAntiForgeryToken]\npublic void B() {}"
    assert not antiforgery.required(later, "A")
    cls = "[Authorize]\n[ValidateAntiForgeryToken]\npublic class X : Controller\n{ [Other] }"
    assert antiforgery.required("public ActionResult A()", "A", cls)
    assert not antiforgery.required(
        "public ActionResult A()", "A", "public class X\n{ [ValidateAntiForgeryToken] void B(){} }"
    )


def test_cases_and_payload() -> None:
    page = {"path": "/Catalog/Delete", "query": {"id": "1"}}
    spec = SimpleNamespace(antiforgery={"field": antiforgery.FIELD, "page": page})
    cases = antiforgery.add_cases(spec, [Case("typical", "POST", "/Catalog/Delete", {"id": "1"}),
                                         Case("c01", "POST", "/Catalog/Delete", {"id": "2"})])  # type: ignore[arg-type]  # fmt: skip
    assert [(c.id, c.antiforgery) for c in cases] == [
        ("typical", "valid"), ("c01", "valid"), ("token-missing", "missing"),
        ("token-wrong", "wrong")]  # fmt: skip
    assert cases[2].query == {"id": "1"} and cases[2].method == "POST"
    assert antiforgery.payload(spec, target=False) == {"field": antiforgery.FIELD, "page": page}  # type: ignore[arg-type]
    assert antiforgery.payload(spec, target=True)["page"] == {  # type: ignore[arg-type,index]
        "path": antiforgery.ISSUER, "query": {}}  # fmt: skip
    assert antiforgery.payload(SimpleNamespace(antiforgery=None), False) is None  # type: ignore[arg-type]


def test_driver_reads_the_token_from_html_or_json_and_never_records_it() -> None:
    assert 'AF = p.get("antiforgery")' in DRIVER_PY and "def af_token(cl)" in DRIVER_PY
    assert 'res["antiforgery"] = token' in DRIVER_PY  # the outcome word, not the value
    assert DRIVER_PY.index("with_token(cl, req)") < DRIVER_PY.index("before = snapshot()")


def _module() -> Any:
    spec = importlib.util.spec_from_file_location("af_skel", SKEL / "antiforgery.py")
    mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


def test_migrated_app_accepts_only_its_own_pair() -> None:
    af = _module()
    set_cookies: dict[str, str] = {}
    resp = SimpleNamespace(set_cookie=lambda k, v, **kw: set_cookies.update({k: v}))
    token = af.issue(SimpleNamespace(cookies={}), resp)
    cookie = set_cookies[af.COOKIE]
    req = SimpleNamespace(cookies={af.COOKIE: cookie})
    assert af.valid(req, token)
    assert not af.valid(req, None) and not af.valid(req, "lma-not-a-token")
    assert not af.valid(SimpleNamespace(cookies={}), token)
    assert not af.valid(SimpleNamespace(cookies={af.COOKIE: "other"}), token)
    # a caller that already has the cookie keeps it; the field stays the same
    again: dict[str, str] = {}
    assert (
        af.issue(req, SimpleNamespace(set_cookie=lambda k, v, **kw: again.update({k: v}))) == token
    )
    assert again == {} and token != cookie


def _res(status: int, body: str, **more: Any) -> dict[str, Any]:
    return {"id": "c", "status": status, "content_type": "text/html", "location": None,
            "body": body, "db_diff": {}, **more}  # fmt: skip


def test_aspnet_error_page_is_kept_as_its_title_and_not_compared_as_text() -> None:
    assert error_page(200, "text/html", YSOD) is None
    assert error_page(500, "application/json", YSOD) is None
    assert error_page(500, "text/html", "<h1>our own error</h1>") is None
    rec = [_res(500, YSOD, steps=[_res(500, YSOD)])]
    squash_error_pages(rec)
    assert rec[0]["error_page"] and rec[0]["steps"][0]["error_page"]
    assert rec[0]["body"] == ('[ASP.NET error page] The required anti-forgery form field '
                              '"__RequestVerificationToken" is not present.')  # fmt: skip
    one = {k: v for k, v in rec[0].items() if k != "steps"}
    assert compare_case(one, _res(500, "anything")) == []
    # status, content type and database changes still count
    assert compare_case(one, _res(200, "x")) == ["status 200 != recorded 500"]
    wrote = compare_case(one, _res(500, "x", db_diff={"t": {"added": [{"id": 1}], "removed": []}}))
    assert len(wrote) == 1 and wrote[0].startswith("database changes differ")
    assert compare_all([one], [_res(500, "x")])["error_pages"] == ["c"]
    # an ordinary page is still compared as text
    assert compare_case(_res(200, "a"), _res(200, "b"))


def test_token_outcome_is_compared() -> None:
    rec = _res(302, "", antiforgery="issued")
    assert compare_case(rec, _res(302, "", antiforgery="issued")) == []
    got = compare_case(rec, _res(302, "", antiforgery="no token on the page"))
    assert got == ["anti-forgery token: 'no token on the page', recorded 'issued'"]
