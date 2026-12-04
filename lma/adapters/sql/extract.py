"""Deterministic SQL analysis with sqlglot: table access in queries, and DDL import."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Literal

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError, TokenError

# sqlglot warns on every statement it can only parse as a generic Command; we already fall
# back to the regex path and record lower confidence, so its warnings are noise.
logging.getLogger("sqlglot").setLevel(logging.ERROR)

# Stands in for any non-literal part of a query built in code ($var, CONST, call()).
PLACEHOLDER = "__lma_var__"

_SQL_SHAPE = re.compile(
    r"""^\s*\(?\s*(
        SELECT\b.*?\bFROM\b
      | (INSERT|REPLACE)\s+(LOW_PRIORITY\s+|DELAYED\s+|IGNORE\s+)*INTO\b
      | UPDATE\s+[`\w.]+.*?\bSET\b
      | DELETE\b.*?\bFROM\b
      | WITH\s+\w+\s+AS\b
    )""",
    re.IGNORECASE | re.DOTALL | re.VERBOSE,
)
_FALLBACK_TABLE = re.compile(
    r"\b(FROM|JOIN|INTO|UPDATE)\s+`?([A-Za-z_][A-Za-z0-9_]*)`?", re.IGNORECASE
)

Access = Literal["R", "W"]


@dataclass(frozen=True)
class TableAccess:
    table: str
    access: Access
    dynamic: bool = False  # table name itself was built at runtime


@dataclass
class SqlAnalysis:
    tables: list[TableAccess]
    parsed: bool  # False -> regex fallback was used (lower confidence)


@dataclass
class DdlTable:
    name: str
    columns: list[str] = field(default_factory=list)
    line: int = 1


@dataclass
class DdlResult:
    tables: list[DdlTable]
    procedures: list[tuple[str, int]]  # (name, line)


# UI text such as "Delete products from this manufacturer?" or "Select a file from the list."
# Code writes SQL keywords in lower or upper case; prose starts with a capitalised word.
_PROSE_START = re.compile(r"^\s*\(?\s*[A-Z][a-z]+\s+[a-z]")


def looks_like_sql(text: str) -> bool:
    return bool(_SQL_SHAPE.match(text)) and not _PROSE_START.match(text)


def _table_name(t: exp.Table) -> str:
    return t.name.lower()


def analyse_query(sql: str, dialect: str = "mysql") -> SqlAnalysis:
    """Return tables read/written by one statement. Never raises on bad SQL."""
    try:
        stmt = sqlglot.parse_one(sql, read=dialect)
    except (ParseError, TokenError):
        return _fallback(sql)
    if stmt is None:
        return _fallback(sql)

    cte_names = {c.alias_or_name.lower() for c in stmt.find_all(exp.CTE)}
    written: set[str] = set()
    target: exp.Expression | None = None
    if isinstance(stmt, exp.Insert | exp.Update | exp.Delete):
        target = stmt.this
        if isinstance(target, exp.Schema):
            target = target.this
        if isinstance(target, exp.Table):
            written.add(_table_name(target))

    out: dict[tuple[str, Access], TableAccess] = {}
    for name in written:
        out[(name, "W")] = TableAccess(name, "W", dynamic=PLACEHOLDER in name)
    for t in stmt.find_all(exp.Table):
        name = _table_name(t)
        if not name or name in cte_names or t is target or name in written:
            continue
        out[(name, "R")] = TableAccess(name, "R", dynamic=PLACEHOLDER in name)
    return SqlAnalysis(tables=sorted(out.values(), key=lambda a: (a.table, a.access)), parsed=True)


def _fallback(sql: str) -> SqlAnalysis:
    found: dict[tuple[str, Access], TableAccess] = {}
    for kw, name in _FALLBACK_TABLE.findall(sql):
        access: Access = "W" if kw.upper() in {"INTO", "UPDATE"} else "R"
        lname = name.lower()
        found[(lname, access)] = TableAccess(lname, access, dynamic=PLACEHOLDER in lname)
    if re.match(r"^\s*DELETE\b", sql, re.IGNORECASE):
        found = {
            k: (TableAccess(v.table, "W", v.dynamic) if k[1] == "R" else v)
            for k, v in found.items()
        }
    return SqlAnalysis(
        tables=sorted(found.values(), key=lambda a: (a.table, a.access)), parsed=False
    )


def parse_ddl(text: str, dialect: str = "mysql") -> DdlResult:
    """Import tables/columns (and procedure names) from a schema dump."""
    tables: list[DdlTable] = []
    procs: list[tuple[str, int]] = []
    for chunk, line in _statements(text):
        if re.match(r"^\s*CREATE\s+(DEFINER\s*=\s*\S+\s+)?PROCEDURE", chunk, re.IGNORECASE):
            m = re.search(r"PROCEDURE\s+`?([\w.]+)`?", chunk, re.IGNORECASE)
            if m:
                procs.append((m.group(1).lower(), line))
            continue
        try:
            stmt = sqlglot.parse_one(chunk, read=dialect)
        except (ParseError, TokenError):
            continue
        if isinstance(stmt, exp.Create) and (stmt.args.get("kind") or "").upper() == "TABLE":
            schema = stmt.this
            table = schema.this if isinstance(schema, exp.Schema) else schema
            if not isinstance(table, exp.Table):
                continue
            cols = (
                [c.name.lower() for c in schema.expressions if isinstance(c, exp.ColumnDef)]
                if isinstance(schema, exp.Schema)
                else []
            )
            tables.append(DdlTable(name=_table_name(table), columns=cols, line=line))
    return DdlResult(tables=tables, procedures=procs)


def _statements(text: str) -> list[tuple[str, int]]:
    """Split on ';' at line ends, tracking the 1-based start line of each statement."""
    out: list[tuple[str, int]] = []
    buf: list[str] = []
    start = 1
    for i, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not buf and (not line or line.startswith("--")):
            start = i + 1
            continue
        buf.append(raw)
        if line.endswith(";"):
            out.append(("\n".join(buf), start))
            buf = []
            start = i + 1
    if buf:
        out.append(("\n".join(buf), start))
    return out
