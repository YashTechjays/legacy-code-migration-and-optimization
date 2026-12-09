"""Anti-forgery tokens in Mode B, end to end without a model or a Windows host
(lma/modeb/antiforgery.py). Needs Docker with mariadb:11.4 and lma-python:3.12.

A small FastAPI app plays the legacy MVC app: its form page carries the token in a hidden
input (as @Html.AntiForgeryToken() writes it), its POST deletes a row only with a valid
pair, and it answers a bad token or an unknown id with a page that looks like ASP.NET's
error page. The "migrated" app uses the skeleton's app/antiforgery.py and the JSON token
endpoint. Negative control: a port that never checks the token."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from lma.envresolver.resolve import image_present
from lma.ingest.manifest import load_manifest
from lma.modeb import antiforgery
from lma.modeb.harness import Harness
from lma.modeb.run import SKELETON
from lma.modeb.sources.dotnet import DotnetSource
from lma.modeb.spec import Case
from lma.modeb.stack import PY_IMAGE, SOCKET_DIR, Stack

ROOT = Path(__file__).parents[2]
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not image_present(PY_IMAGE), reason=f"{PY_IMAGE} not built"),
    pytest.mark.skipif(not image_present("mariadb:11.4"), reason="mariadb:11.4 not pulled"),
]

LEGACY = """
import secrets
from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import text
from app.db import engine

router = APIRouter()
PAIRS = {}  # cookie -> field (the legacy app's own scheme, opaque to the harness)
YSOD = ("<html><head><title>@@T@@</title></head><body><h1>Server Error in '/' Application."
        "</h1><h2><i>@@T@@</i></h2><pre>at legacy.Thing() in C:\\\\src\\\\x.cs:line @@N@@</pre>"
        "</body></html>")

def ysod(title):
    return HTMLResponse(YSOD.replace("@@T@@", title).replace("@@N@@", str(secrets.randbelow(999))),
                        status_code=500)

@router.get("/Account/Delete")
def page(request: Request, id: int | None = None):
    if id is None:
        return HTMLResponse("bad request", status_code=400)
    cookie = request.cookies.get("__RequestVerificationToken") or secrets.token_hex(8)
    PAIRS[cookie] = secrets.token_hex(16)
    html = ('<form method="post"><input name="__RequestVerificationToken" type="hidden" '
            f'value="{PAIRS[cookie]}" /><input type="text" name="other" value="x" />'
            '<button>Delete</button></form>')
    r = HTMLResponse(html)
    r.set_cookie("__RequestVerificationToken", cookie)
    return r

@router.post("/Account/Delete")
def delete(request: Request, id: int,
           token: str | None = Form(None, alias="__RequestVerificationToken")):
    cookie = request.cookies.get("__RequestVerificationToken")
    if not token:
        return ysod("The required anti-forgery form field is not present.")
    if PAIRS.get(cookie or "") != token:
        return ysod("The anti-forgery token could not be decrypted.")
    with engine.begin() as c:
        n = c.execute(text("DELETE FROM user_logins WHERE id = :i"), {"i": id}).rowcount
    if not n:
        return ysod("Value cannot be null.")
    return RedirectResponse("/", status_code=302)
"""

PORT = """
from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import text
from app import antiforgery
from app.db import engine

router = APIRouter()
CHECK = @@CHECK@@

@router.post("/Account/Delete")
def delete(request: Request, id: int,
           token: str | None = Form(None, alias="__RequestVerificationToken")):
    if CHECK and not antiforgery.valid(request, token):
        return HTMLResponse("error", status_code=500)
    with engine.begin() as c:
        n = c.execute(text("DELETE FROM user_logins WHERE id = :i"), {"i": id}).rowcount
    if not n:
        return HTMLResponse("error", status_code=500)
    return RedirectResponse("/", status_code=302)
"""


def _app(root: Path, code: str) -> Path:
    for rel, text in (SKELETON | DotnetSource.skeleton).items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    (root / "app" / "routes" / "account_delete.py").write_text(code)
    return root


class _PyLegacy:
    image = PY_IMAGE
    port = 8001

    def __init__(self, app_dir: Path, database: str) -> None:
        self.app_dir, self.database = app_dir, database

    def start(self, stack: Stack, spec: Any, work: Path) -> str:
        url = (f"mysql+pymysql://root@localhost/{self.database}"
               f"?unix_socket={SOCKET_DIR}/mysqld.sock&charset=utf8mb4")  # fmt: skip
        return stack.start_python(self.app_dir, {"DATABASE_URL": url})

    def errors(self, stack: Stack, app: str, work: Path) -> str:
        return ""


def test_token_is_fetched_recorded_and_replayed(tmp_path: Path) -> None:
    m = load_manifest(ROOT / "demo-targets/manifest-account.yaml", tmp_path)
    stack = Stack()
    try:
        h = Harness(m, tmp_path / "run", stack)
        h.start("app")
        page = {"path": "/Account/Delete", "query": {"id": "1"}}
        base = [Case("typical", "POST", "/Account/Delete", {"id": "1"}),
                Case("other", "POST", "/Account/Delete", {"id": "2"}),
                Case("no-row", "POST", "/Account/Delete", {"id": "999"}, hidden=True)]  # fmt: skip
        spec = SimpleNamespace(slug="account-delete", route="/Account/Delete", session={},
                               stubs=[], mail=False, boundaries=[], credentials=None, login=None,
                               antiforgery={"field": antiforgery.FIELD, "page": page})  # fmt: skip
        spec.cases = antiforgery.add_cases(spec, base)  # type: ignore[arg-type]
        legacy = _app(tmp_path / "legacy", LEGACY)
        rec = h.record_runtime(spec, _PyLegacy(legacy, h.database))  # type: ignore[arg-type]
        by = {r["id"]: r for r in rec["results"]}
        assert rec["problems"] == []
        assert [by[i]["status"] for i in ("typical", "other", "no-row")] == [302, 302, 500]
        assert by["typical"]["antiforgery"] == "issued" and by["typical"]["location"] == "/"
        removed = by["typical"]["db_diff"]["user_logins"]["removed"]
        assert len(removed) == 1 and removed[0]["id"] == 1
        # without a valid token nothing is deleted; the error page is kept as its title
        for cid, how in (("token-missing", "missing"), ("token-wrong", "wrong")):
            assert by[cid]["status"] == 500 and by[cid]["db_diff"] == {}
            assert by[cid]["antiforgery"] == how and by[cid]["error_page"] is True
        assert by["token-missing"]["body"] == (
            "[ASP.NET error page] The required anti-forgery form field is not present."
        )
        assert "C:\\" not in str(rec["results"])

        good = h.replay(spec, _app(tmp_path / "good", PORT.replace("@@CHECK@@", "True")),
                        rec, hidden=True)  # type: ignore[arg-type]  # fmt: skip
        assert good.get("error") is None, good
        assert good["passed"] == good["total"] == 5, good["cases"]
        assert set(good["error_pages"]) == {"no-row", "token-missing", "token-wrong"}

        # negative control: a port that skips the token check deletes the row anyway
        bad = h.replay(spec, _app(tmp_path / "bad", PORT.replace("@@CHECK@@", "False")),
                       rec, hidden=True)  # type: ignore[arg-type]  # fmt: skip
        failed = {c["id"] for c in bad["cases"] if not c["ok"]}
        assert failed == {"token-missing", "token-wrong"}
        assert not bad["db_ok"] and not bad["responses_ok"]
    finally:
        stack.close()
