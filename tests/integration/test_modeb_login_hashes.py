"""Login seeding for hashed passwords, end to end without a model (lma/modeb/login.py).
Needs Docker with mariadb:11.4, lma-php:5.6 and lma-python:3.12 (with bcrypt).

The fixture has two PHP logins: password_verify (bcrypt) and md5 with a per-row salt
column. The synthetic seed must be accepted by the real PHP code (a good login answers
200 on the legacy runtime), scripted faithful ports are verified, and ports that check
the password another way fail."""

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
needs_images = pytest.mark.skipif(
    not all(image_present(i) for i in NEEDED), reason="images not built"
)

PORT = """
import hashlib

import bcrypt
from fastapi import APIRouter, Request
from fastapi.responses import Response
from sqlalchemy import text

from app import session
from app.db import engine

router = APIRouter()


def check(row, password: str) -> bool:
@@CHECK@@


@router.api_route("@@ROUTE@@", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def login(request: Request) -> Response:
    if request.method != "POST":
        resp = Response(status_code=405, media_type="text/html")
        session.save(request, session.load(request), resp)
        return resp
    form = await request.form()
    username, password = str(form.get("username") or ""), str(form.get("password") or "")
    with engine.begin() as c:
        row = c.execute(text("SELECT * FROM @@TABLE@@ WHERE username = :u"),
                        {"u": username}).mappings().first()
        if row and check(row, password):
            resp = Response('{"ok":true,"member":"%d"}' % row["id"], media_type="application/json")
            data = session.load(request)
            data["@@KEY@@"] = str(row["id"])
            session.save(request, data, resp)
            if "@@TABLE@@" == "members":
                c.execute(text("UPDATE members SET failed_logins = 0 WHERE id = :i"),
                          {"i": row["id"]})
            return resp
        if row and "@@TABLE@@" == "members":
            c.execute(text("UPDATE members SET failed_logins = failed_logins + 1 WHERE id = :i"),
                      {"i": row["id"]})
    resp = Response('{"ok":false}', status_code=401, media_type="application/json")
    session.save(request, session.load(request), resp)
    return resp
"""
BCRYPT = """    try:
        return bcrypt.checkpw(password.encode(), row["password_hash"].encode())
    except ValueError:
        return False"""
SALTED = """    salted = (row["salt"] + password).encode()
    return row["password_hash"] == hashlib.md5(salted).hexdigest()"""
UNSALTED = '    return row["password_hash"] == hashlib.md5(password.encode()).hexdigest()'
ANY_PASSWORD = "    return True"  # noqa: S105 - port code that skips the check


def port(route: str, check: str) -> str:
    table, key = (("members", "member_id") if route == "/login.php"
                  else ("old_members", "old_member_id"))  # fmt: skip
    return (PORT.replace("@@CHECK@@", check).replace("@@ROUTE@@", route)
            .replace("@@TABLE@@", table).replace("@@KEY@@", key))  # fmt: skip


class Writer:
    backend, model = "scripted", "none"

    def __init__(self, checks: dict[str, str]) -> None:
        self.checks = checks

    async def fix(self, task: FixTask, tools: Any) -> FixResult:
        if task.attempt == 1:
            name = task.unit_name.strip("/").removesuffix(".php")
            code = port(task.unit_name, self.checks[task.unit_name])
            tools.call("write_file", {"path": f"app/routes/{name}.py", "content": code})
        return FixResult(summary="scripted", model="none")


def _run(tmp_path: Path, checks: dict[str, str]) -> dict[str, dict[str, Any]]:
    m = load_manifest(ROOT / "tests/fixtures/php/login-hashes/manifest.yaml", tmp_path)
    r = asyncio.run(
        run_modeb(
            m,
            "members-web",
            worker=Writer(checks),  # type: ignore[arg-type]
            cfg=ModeBConfig(max_attempts=1, phpstan=False, rector=False),
            log=lambda _e, _d: None,
        )
    )
    return {e["route"]: e for e in r["endpoints"]}


def _bad(e: dict[str, Any]) -> dict[str, list[str]]:
    return {c["id"]: c["problems"] for c in e["replay"]["cases"] if not c["ok"]}


@needs_images
def test_seeded_hashes_log_in_on_php_and_faithful_ports_verify(tmp_path: Path) -> None:
    eps = _run(tmp_path, {"/login.php": BCRYPT, "/old_login.php": SALTED})
    assert set(eps) == {"/login.php", "/old_login.php"}
    for route, e in eps.items():
        assert e["status"] == "verified", (route, e["detail"], _bad(e))
        ids = {c["id"] for c in e["replay"]["cases"]}
        assert {"login-ok-1", "login-ok-2", "login-bad-password"} <= ids
    # the legacy PHP code itself accepted the synthetic users (recorded, not assumed)
    import json

    for slug in ("members-web-login-php", "members-web-old-login-php"):
        rec = json.loads((tmp_path / "login-hashes/modeb/recordings" / f"{slug}.json").read_text())
        by = {r["id"]: r for r in rec["results"]}
        assert by["login-ok-1"]["status"] == 200 and by["login-ok-2"]["status"] == 200, slug
        assert by["login-bad-password"]["status"] == 401
        assert json.loads(by["login-ok-2"]["body"]) == {"ok": True, "member": "2"}


@needs_images
def test_ports_that_check_the_password_another_way_fail(tmp_path: Path) -> None:
    eps = _run(tmp_path, {"/login.php": ANY_PASSWORD, "/old_login.php": UNSALTED})
    assert eps["/login.php"]["status"] == "failed"
    assert "login-bad-password" in _bad(eps["/login.php"])
    assert eps["/old_login.php"]["status"] == "failed"
    assert {"login-ok-1", "login-ok-2"} <= set(_bad(eps["/old_login.php"]))
