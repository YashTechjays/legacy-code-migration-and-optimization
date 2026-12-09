"""Mode B against a real SQL Server (lma/modeb/sqlserver.py): baseline, reset between
cases (rows, identity counters, sequences), the row-by-row diff, and replay with a
negative control. Needs a SQL Server this machine can reach, given by the environment
(never a client database: the test creates and drops its own):

    LMA_TEST_MSSQL_PORT      port on 127.0.0.1
    LMA_TEST_MSSQL_USER      a login that may create databases
    LMA_TEST_MSSQL_PASSWORD

One small FastAPI app plays the legacy side and the migrated side; the negative control
is the same app writing a different row."""

from __future__ import annotations

import json
import os
import secrets
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from lma.envresolver.resolve import image_present
from lma.modeb.harness import Harness
from lma.modeb.run import SKELETON
from lma.modeb.spec import Case
from lma.modeb.sqlserver import SqlSandbox
from lma.modeb.stack import PY_IMAGE, Stack, docker

PORT = os.environ.get("LMA_TEST_MSSQL_PORT", "")
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not PORT, reason="no SQL Server given (LMA_TEST_MSSQL_PORT)"),
    pytest.mark.skipif(not image_present(PY_IMAGE), reason=f"{PY_IMAGE} not built"),
]

SCHEMA = [
    "CREATE TABLE Brand (Id int NOT NULL PRIMARY KEY, Brand nvarchar(100) NOT NULL)",
    "CREATE TABLE Item (Id int IDENTITY(1,1) PRIMARY KEY, BrandId int NOT NULL "
    "REFERENCES Brand(Id), Name nvarchar(50), Price decimal(18,2), Made datetime, "
    "Seen datetime2, Blob varbinary(10), Ver rowversion, Twice AS (Price * 2))",
    "CREATE TABLE Empty (Id int IDENTITY(5,5) PRIMARY KEY, T nvarchar(10))",
    "CREATE TABLE __MigrationHistory (MigrationId nvarchar(150) PRIMARY KEY)",
    "CREATE SEQUENCE item_hilo AS int START WITH 1 INCREMENT BY 10",
    "INSERT Brand VALUES (1, N'Azure'), (2, N'Ünïcode')",
    "INSERT Item (BrandId, Name, Price, Made, Seen, Blob) VALUES "
    "(1, N'Mug', 8.50, '2020-01-02T03:04:05.123', '2021-05-06T07:08:09.1234567', 0x0102), "
    "(2, N'Shirt', 19.00, NULL, NULL, NULL)",
    "INSERT __MigrationHistory VALUES (N'init')",
]

ROUTE = """
from fastapi import APIRouter
from sqlalchemy import text
from app.db import engine

router = APIRouter()
NAME = "@@NAME@@"

@router.post("/add")
def add(brand: int = 1):
    with engine.begin() as c:
        item = c.execute(text("INSERT INTO Item (BrandId, Name, Price) OUTPUT inserted.Id "
                              "VALUES (:b, :n, 1.25)"), {"b": brand, "n": NAME}).scalar()
        empty = c.execute(text("INSERT INTO Empty (T) OUTPUT inserted.Id VALUES ('x')")).scalar()
        hilo = c.execute(text("SELECT NEXT VALUE FOR item_hilo")).scalar()
    return {"item": item, "empty": empty, "hilo": hilo}

@router.post("/drop")
def drop():
    with engine.begin() as c:
        n = c.execute(text("DELETE FROM Item WHERE Id = 1")).rowcount
    return {"deleted": n}

@router.get("/list")
def items():
    with engine.connect() as c:
        rows = c.execute(text("SELECT Id, Name, Price FROM Item ORDER BY Id")).all()
    return [{"id": r[0], "name": r[1], "price": str(r[2])} for r in rows]
"""

SQL_PY = """
import json, os, sys, pymssql
c = pymssql.connect(server="127.0.0.1", port="1433", user=os.environ["LMA_DB_USER"],
                    password=os.environ["LMA_DB_PASSWORD"], database=sys.argv[1], autocommit=True)
cur = c.cursor()
for stmt in json.loads(sys.argv[2]):
    cur.execute(stmt)
"""


def _app(root: Path, name: str) -> Path:
    for rel, text in SKELETON.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    (root / "app" / "routes" / "items.py").write_text(ROUTE.replace("@@NAME@@", name))
    return root


class _PyLegacy:
    """The "legacy" side: the same kind of app, on the link's loopback."""

    image = PY_IMAGE
    port = 8001

    def __init__(self, app_dir: Path, sb: SqlSandbox) -> None:
        self.app_dir, self.sb, self.app = app_dir, sb, ""

    def start(self, stack: Stack, spec: Any, work: Path) -> str:
        link = stack.start_sql_link()
        self.app = stack.start_python(self.app_dir, {}, network=f"container:{link}",
                                      secret_env={"DATABASE_URL": self.sb.url()})  # fmt: skip
        return link

    def errors(self, stack: Stack, app: str, work: Path) -> str:
        stack.stop_app(self.app)
        return ""


@pytest.fixture
def sandbox() -> Iterator[tuple[Stack, SqlSandbox]]:
    user, pw = os.environ["LMA_TEST_MSSQL_USER"], os.environ["LMA_TEST_MSSQL_PASSWORD"]
    name = f"lma_it_{secrets.token_hex(4)}"
    stack = Stack()
    sb = SqlSandbox(name, user, pw, int(PORT), label="test SQL Server")

    def sql(database: str, stmts: list[str]) -> None:
        link = stack.start_sql_link()
        try:
            docker(["run", "--rm", "--network", f"container:{link}", "-e", "LMA_DB_USER",
                    "-e", "LMA_DB_PASSWORD", PY_IMAGE, "python", "-c", SQL_PY, database,
                    json.dumps(stmts)], env=sb.env())  # fmt: skip
        finally:
            stack.stop_app(link)

    try:
        stack.start_sql_gateway(int(PORT))
        sql("master", [f"CREATE DATABASE {name}"])
        sql(name, SCHEMA)
        yield stack, sb
    finally:
        try:
            sql("master", [f"ALTER DATABASE {name} SET SINGLE_USER WITH ROLLBACK IMMEDIATE",
                           f"DROP DATABASE {name}"])  # fmt: skip
        finally:
            stack.close()


def test_record_reset_diff_and_replay(tmp_path: Path, sandbox: tuple[Stack, SqlSandbox]) -> None:
    stack, sb = sandbox
    h = Harness(SimpleNamespace(), tmp_path / "run", stack, sql=sb)  # type: ignore[arg-type]
    h.start("ignored")
    base = h.baseline or {}
    assert set(base["tables"]) == {"Brand", "Item", "Empty"} and base["skipped"]
    item = base["tables"]["Item"]
    assert item["left_out"] == ["Ver", "Twice"] and item["identity"] == "Id"
    assert item["rows"][0] == [1, 1, "Mug", "8.50", "2020-01-02T03:04:05.123",
                               "2021-05-06T07:08:09.123456", "0x0102"]  # fmt: skip
    assert base["tables"]["Brand"]["rows"][1] == [2, "Ünïcode"]
    cases = [
        Case("add-1", "POST", "/add"),
        Case("add-2", "POST", "/add", query={"brand": "2"}),
        Case("drop", "POST", "/drop"),
        Case("list", "GET", "/list", hidden=True),
        Case("add-3", "POST", "/add"),
    ]
    spec = SimpleNamespace(slug="items", route="/add", cases=cases, session={}, stubs=[],
                           mail=False)  # fmt: skip
    legacy = _app(tmp_path / "legacy", "new item")
    rec = h.record_runtime(spec, _PyLegacy(legacy, sb))  # type: ignore[arg-type]
    by = {r["id"]: r for r in rec["results"]}
    # every case starts from the baseline: same new ids, same sequence value, each time
    first = json.loads(by["add-1"]["body"])
    assert first["item"] == 3 and first["empty"] == 5
    assert json.loads(by["add-3"]["body"]) == first
    assert json.loads(by["add-2"]["body"]) == first
    added = by["add-2"]["db_diff"]["Item"]["added"]
    assert len(added) == 1 and added[0]["BrandId"] == 2 and added[0]["Price"] == "1.25"
    assert by["drop"]["db_diff"] == {"Item": {"added": [], "removed": [
        {"Id": 1, "BrandId": 1, "Name": "Mug", "Price": "8.50",
         "Made": "2020-01-02 03:04:05.123000", "Seen": "2021-05-06 07:08:09.123456",
         "Blob": "0x0102"}]}}  # fmt: skip
    assert [x["name"] for x in json.loads(by["list"]["body"])] == ["Mug", "Shirt"]
    assert by["list"]["db_diff"] == {} and rec["db"] == "mssql"
    # replay: the same app passes every case, hidden ones included
    same = h.replay(spec, legacy, rec, hidden=True)  # type: ignore[arg-type]
    assert same.get("error") is None, same
    assert same["passed"] == same["total"] == 5 and same["db_ok"]
    # negative control: same responses, a different row written -> the database diff fails it
    other = h.replay(spec, _app(tmp_path / "other", "other item"), rec, hidden=True)  # type: ignore[arg-type]
    assert other["responses_ok"] and not other["db_ok"]
    assert {c["id"] for c in other["cases"] if not c["ok"]} == {"add-1", "add-2", "add-3"}
    assert sb.password not in json.dumps(rec) + json.dumps(same) + json.dumps(other)
