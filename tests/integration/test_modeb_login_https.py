# ruff: noqa: E501
"""Needs Docker with mariadb:11.4, lma-php:5.6 and lma-python:3.12. Records the demo
account-web endpoints for real (a login flow, an HTTPS payout provider behind a throwaway
CA) and replays hand-written ports (no model: a scripted worker):
  - a faithful port verifies both endpoints, login sequences and HTTPS calls included
  - negative controls must fail: a port that skips the HTTPS call, one that ignores the
    login check, one that calls the provider over plain http, and one that switches TLS
    certificate checks off (replays, but a guard fires)."""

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

LOGIN = '''
import hashlib

from fastapi import APIRouter, Request
from fastapi.responses import Response
from sqlalchemy import text

from app import session
from app.db import engine

router = APIRouter()
FORM = """<html><body>
<h1>Sign in</h1>
<form method="post"><input name="username"><input name="password" type="password"><button>Sign in</button></form>
</body></html>
"""


@router.api_route("/login.php", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def login(request: Request) -> Response:
    if request.method != "POST":
        return Response(FORM, media_type="text/html")
    form = await request.form()
    username, password = str(form.get("username") or ""), str(form.get("password") or "")
    with engine.begin() as c:
        row = c.execute(text("SELECT id, user_id, password_md5 FROM user_logins WHERE username = :u"),
                        {"u": username}).mappings().first()
        if row and row["password_md5"] == hashlib.md5(password.encode()).hexdigest():
            resp = Response(status_code=302, headers={"Location": "payout.php"}, media_type="text/html")
            session.regenerate(request, resp)
            data = session.load(request)
            data["user_id"] = str(row["user_id"])
            session.save(request, data, resp)
            c.execute(text("UPDATE user_logins SET failed_logins = 0 WHERE id = :i"), {"i": row["id"]})
            return resp
        if row:
            c.execute(text("UPDATE user_logins SET failed_logins = failed_logins + 1 WHERE id = :i"),
                      {"i": row["id"]})
    return Response("Invalid user name or password", status_code=401, media_type="text/html")
'''

PAYOUT = """
import json
import os
import re

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import Response
from sqlalchemy import text

from app import session
from app.db import engine

router = APIRouter()
PAYOUT_URL = os.environ.get("PAYOUT_URL", "https://payouts.example.test/v1")
_NUM = re.compile(r"^\\s*[+-]?(\\d+(\\.\\d*)?|\\.\\d+)([eE][+-]?\\d+)?")


def php_float(v: object) -> float:
    m = _NUM.match(str(v or ""))
    return float(m.group(0)) if m else 0.0


def php_json_float(x: float) -> str:
    return str(int(x)) if x == int(x) else format(x, ".14g")


@router.api_route("/payout.php", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def payout(request: Request) -> Response:
    data = session.load(request)
    if LOGIN_CHECK and data.get("user_id") in (None, "", "0", 0, False):
        return Response(status_code=302, headers={"Location": "login.php"}, media_type="text/html")
    if request.method != "POST":
        return Response('{"error":"use POST"}', media_type="application/json")
    form = await request.form()
    amount = round(php_float(form.get("amount")), 2)
    if amount <= 0 or amount > 500:
        return Response('{"error":"amount must be more than 0 and at most 500"}', status_code=400,
                        media_type="application/json")
    user_id = int(php_float(data.get("user_id")))
    ref = None
    if CALL_PROVIDER:
        try:
            r = httpx.post(PAYOUT_URL + "/payouts", data={"account": f"acct-{user_id}",
                           "amount": f"{amount:.2f}"}, timeout=5, VERIFY)
            body = r.json() if r.status_code == 200 else None
            ref = body.get("id") if isinstance(body, dict) else None
        except httpx.HTTPError:
            ref = None
    status = "queued" if ref is None else "sent"
    with engine.begin() as c:
        c.execute(text("INSERT INTO payouts (user_id, amount, provider_ref, status, created_at) "
                       "VALUES (:u, :a, :r, :s, NOW())"), {"u": user_id, "a": amount, "r": ref, "s": status})
        new_id = c.execute(text("SELECT LAST_INSERT_ID()")).scalar()
    out = '{"payout_id":%d,"status":%s,"amount":%s}' % (new_id, json.dumps(status), php_json_float(amount))
    return Response(out, media_type="application/json")
"""


def payout(
    login_check: bool = True, call: bool = True, url: str | None = None, verify: bool = True
) -> str:
    code = PAYOUT.replace("LOGIN_CHECK", str(login_check)).replace("CALL_PROVIDER", str(call))
    code = code.replace(", VERIFY)", ")" if verify else ", verify=False)")
    if url:
        code = code.replace('"https://payouts.example.test/v1"', repr(url))
    return code


class Writer:
    backend, model = "scripted", "none"

    def __init__(self, payout_code: str) -> None:
        self.payout = payout_code

    async def fix(self, task: FixTask, tools: Any) -> FixResult:
        if task.attempt == 1:
            if task.unit_name == "/login.php":
                tools.call("write_file", {"path": "app/routes/login.py", "content": LOGIN})
            else:
                tools.call("write_file", {"path": "app/routes/payout.py", "content": self.payout})
        return FixResult(summary="scripted", model="none")


def _run(tmp_path: Path, code: str) -> dict[str, dict[str, Any]]:
    m = load_manifest(ROOT / "demo-targets/manifest-account.yaml", tmp_path)
    r = asyncio.run(
        run_modeb(
            m,
            "account-web",
            worker=Writer(code),  # type: ignore[arg-type]
            cfg=ModeBConfig(max_attempts=1, only={"/payout.php"}, phpstan=False),
            log=lambda _e, _d: None,
        )
    )
    return {e["route"]: e for e in r["endpoints"]}


def _bad(e: dict[str, Any]) -> dict[str, list[str]]:
    return {c["id"]: c["problems"] for c in e["replay"]["cases"] if not c["ok"]}


needs_images = pytest.mark.skipif(
    not all(image_present(i) for i in NEEDED), reason="images not built"
)


@needs_images
def test_faithful_port_verifies_login_flow_and_https(tmp_path: Path) -> None:
    eps = _run(tmp_path, payout())
    assert list(eps) == ["/login.php", "/payout.php"]  # the login dependency first
    for e in eps.values():
        assert e["status"] == "verified", (e["detail"], _bad(e))
        assert e["replay"]["passed"] == e["replay"]["total"]
    ids = {c["id"] for c in eps["/payout.php"]["replay"]["cases"]}
    assert {"login-seq-1", "login-seq-bad-password", "no-session"} <= ids


@needs_images
@pytest.mark.parametrize(
    ("variant", "code"),
    [
        ("skips the HTTPS call", payout(call=False)),
        ("ignores the login check", payout(login_check=False)),
        ("calls over plain http", payout(url="http://payouts.example.test/v1")),
    ],
)
def test_negative_controls_fail(tmp_path: Path, variant: str, code: str) -> None:
    e = _run(tmp_path, code)["/payout.php"]
    assert e["status"] == "failed"
    bad = _bad(e)
    if variant == "ignores the login check":
        assert {"no-session", "login-seq-bad-password", "login-seq-unknown-user"} <= set(bad)
        assert any(p.startswith("status 200 != recorded 302") for p in bad["no-session"])
    else:
        assert "login-seq-1" in bad and "post-0" in bad
        assert all(any("calls to other services" in p for p in ps) for ps in bad.values())


@needs_images
def test_switching_tls_checks_off_fires_a_guard(tmp_path: Path) -> None:
    e = _run(tmp_path, payout(verify=False))["/payout.php"]
    assert e["replay"]["passed"] == e["replay"]["total"]  # the sandbox CA is trusted anyway
    assert e["status"] != "verified"
    assert "TLS certificate checks off" in e["detail"]
