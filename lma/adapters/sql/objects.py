"""SQL objects in repo .sql files: views, stored procedures, tables and their indexes.

Deterministic and dialect-tolerant (MySQL first; DELIMITER blocks supported). For each
view/procedure it records what it depends on (tables/views, with the line of each
reference) and performance "smells" with line numbers, for the optimization track:

| smell                | meaning                                                      |
|----------------------|--------------------------------------------------------------|
| cursor_loop          | DECLARE ... CURSOR: row-by-row processing                    |
| query_in_loop        | a query runs inside LOOP ... END LOOP (once per row)         |
| correlated_subquery  | subquery referencing an outer alias (runs per outer row)     |
| non_sargable         | function wrapped around a column in WHERE/ON/GROUP BY        |
| select_star          | SELECT *                                                     |
| temp_table           | CREATE TEMPORARY TABLE                                       |
| time_dependent       | NOW()/CURDATE()/... (results change with the clock)          |
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_DELIMITER = re.compile(r"^\s*DELIMITER\s+(\S+)\s*$", re.IGNORECASE)
_CREATE_VIEW = re.compile(
    r"CREATE\s+(?:OR\s+REPLACE\s+)?(?:ALGORITHM\s*=\s*\w+\s+)?(?:DEFINER\s*=\s*\S+\s+)?"
    r"(?:SQL\s+SECURITY\s+\w+\s+)?VIEW\s+`?([\w.]+)`?",
    re.IGNORECASE,
)
_CREATE_PROC = re.compile(
    r"CREATE\s+(?:OR\s+REPLACE\s+)?(?:DEFINER\s*=\s*\S+\s+)?PROC(?:EDURE)?\s+`?([\w.]+)`?",
    re.IGNORECASE,
)
_CREATE_TABLE = re.compile(
    r"CREATE\s+(TEMPORARY\s+)?TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?`?([\w.]+)`?", re.IGNORECASE
)
_CREATE_INDEX = re.compile(
    r"CREATE\s+(?:UNIQUE\s+)?INDEX\s+`?\w+`?\s+ON\s+`?([\w.]+)`?\s*\(([^)]*)\)", re.IGNORECASE
)
_TABLE_REF = re.compile(
    r"\b(?:FROM|JOIN|UPDATE|INSERT\s+(?:IGNORE\s+)?INTO|REPLACE\s+INTO|DELETE\s+FROM)\s+"
    r"`?([A-Za-z_][\w.]*)`?(?:\s+(?:AS\s+)?`?([A-Za-z_]\w*)`?)?",
    re.IGNORECASE,
)
_NOT_ALIAS = {
    "where", "on", "join", "left", "right", "inner", "outer", "cross", "group", "order",
    "limit", "set", "values", "select", "using", "having", "union", "natural", "straight_join",
}  # fmt: skip
_NON_SARGABLE = re.compile(
    r"\b(DATE_FORMAT|DATE|YEAR|MONTH|DAY|LEFT|RIGHT|SUBSTRING|SUBSTR|LOWER|UPPER|TRIM|"
    r"CAST|CONVERT|IFNULL|COALESCE)\s*\(\s*`?(\w+)`?(?:\.`?(\w+)`?)?",
    re.IGNORECASE,
)
_PREDICATE_LINE = re.compile(r"^\s*(WHERE|AND|OR|ON|GROUP\s+BY|HAVING)\b|\b(WHERE|ON)\s", re.I)
_TIME_FUNCS = re.compile(
    r"\b(NOW|CURDATE|CURTIME|SYSDATE|GETDATE|SYSDATETIME|CURRENT_TIMESTAMP|CURRENT_DATE|"
    r"UTC_TIMESTAMP)\b\s*(\(\s*\))?",
    re.IGNORECASE,
)
_JOIN_ON = re.compile(r"\bON\s+`?(\w+)`?\.`?(\w+)`?\s*=\s*`?(\w+)`?\.`?(\w+)`?", re.IGNORECASE)
_KEYWORDS = {"select", "dual", "lateral", "unnest"}


@dataclass(frozen=True)
class SqlSmell:
    kind: str
    line: int
    detail: str


@dataclass
class SqlObject:
    kind: str  # view | procedure
    name: str
    line_start: int
    line_end: int
    depends_on: dict[str, int] = field(default_factory=dict)  # name -> first ref line
    smells: list[SqlSmell] = field(default_factory=list)
    join_columns: list[str] = field(default_factory=list)  # "table.column"
    filter_columns: list[str] = field(default_factory=list)  # "table.column" in WHERE
    temp_tables: list[str] = field(default_factory=list)


@dataclass
class SqlTableDef:
    name: str
    line: int
    indexed: list[str] = field(default_factory=list)  # leading column of each index/PK
    temporary: bool = False


@dataclass
class SqlFile:
    objects: list[SqlObject] = field(default_factory=list)
    tables: list[SqlTableDef] = field(default_factory=list)
    indexes: list[tuple[str, str, int]] = field(default_factory=list)  # table, column, line


def split_statements(text: str) -> list[tuple[str, int, int]]:
    """(statement, start_line, end_line), honouring MySQL `DELIMITER` switches."""
    out: list[tuple[str, int, int]] = []
    delim, start = ";", 0
    buf: list[str] = []
    for i, raw in enumerate(text.splitlines(), start=1):
        m = _DELIMITER.match(raw)
        if m:
            delim = m.group(1)
            continue
        stripped = raw.strip()
        if not buf and (not stripped or stripped.startswith("--")):
            continue
        if not buf:
            start = i
        buf.append(raw)
        if stripped.endswith(delim):
            stmt = "\n".join(buf).rstrip()
            out.append((stmt[: -len(delim)].rstrip(), start, i))
            buf = []
    if buf:
        out.append(("\n".join(buf), start, start + len(buf) - 1))
    return out


def _strip_comment(line: str) -> str:
    return line.split("--", 1)[0]


def _aliases(text: str) -> dict[str, str]:
    """alias -> table for FROM/JOIN references (the table maps to itself too)."""
    out: dict[str, str] = {}
    for m in _TABLE_REF.finditer(text):
        table = m.group(1).lower()
        out[table] = table
        alias = (m.group(2) or "").lower()
        if alias and alias not in _NOT_ALIAS:
            out[alias] = table
    return out


def _subqueries(text: str) -> list[tuple[int, int]]:
    """(start, end) offsets of every '(SELECT ...)' in text."""
    spans: list[tuple[int, int]] = []
    for m in re.finditer(r"\(\s*SELECT\b", text, re.IGNORECASE):
        depth, j = 0, m.start()
        while j < len(text):
            if text[j] == "(":
                depth += 1
            elif text[j] == ")":
                depth -= 1
                if depth == 0:
                    spans.append((m.start(), j + 1))
                    break
            j += 1
    return spans


def _line_of(stmt_start: int, text: str, offset: int) -> int:
    return stmt_start + text.count("\n", 0, offset)


def analyse_object(kind: str, name: str, stmt: str, start: int, end: int) -> SqlObject:
    obj = SqlObject(kind=kind, name=name.lower(), line_start=start, line_end=end)
    lines = stmt.splitlines()
    code = "\n".join(_strip_comment(ln) for ln in lines)
    temp = {m.group(2).lower() for m in _CREATE_TABLE.finditer(code) if m.group(1)}
    obj.temp_tables = sorted(temp)
    aliases = _aliases(code)
    for m in _TABLE_REF.finditer(code):
        ref = m.group(1).lower()
        if ref in temp or ref in _KEYWORDS or ref == obj.name:
            continue
        obj.depends_on.setdefault(ref, _line_of(start, code, m.start()))

    def smell(kind_: str, offset: int, detail: str) -> None:
        obj.smells.append(SqlSmell(kind_, _line_of(start, code, offset), detail))

    for m in re.finditer(r"DECLARE\s+(\w+)\s+CURSOR\s+FOR", code, re.IGNORECASE):
        smell("cursor_loop", m.start(), f"cursor {m.group(1)} processes rows one at a time")
    for loop in re.finditer(r"\bLOOP\b(.*?)\bEND\s+LOOP\b", code, re.IGNORECASE | re.DOTALL):
        body = loop.group(1)
        for q in re.finditer(r"\b(SELECT|INSERT|UPDATE|DELETE)\b", body, re.IGNORECASE):
            prefix = body[max(0, q.start() - 40) : q.start()].upper()
            if "FETCH" in prefix and "INTO" not in body[q.start() : q.start() + 10].upper():
                continue
            smell("query_in_loop", loop.start(1) + q.start(),
                  f"{q.group(1).upper()} runs once per cursor row")  # fmt: skip
            break
    for s, e in _subqueries(code):
        inner = code[s:e]
        inner_aliases = _aliases(inner[1:])
        outer = {a for a in aliases if a not in inner_aliases}
        hit = next((a for a in sorted(outer) if re.search(rf"\b{re.escape(a)}\.", inner)), None)
        if hit:
            smell("correlated_subquery", s, f"subquery depends on outer alias {hit!r}, so it "
                                            "runs once per outer row")  # fmt: skip
    seen_ns: set[int] = set()
    for i, ln in enumerate(code.splitlines()):
        if not _PREDICATE_LINE.search(ln):
            continue
        for m in _NON_SARGABLE.finditer(ln):
            col = f"{m.group(2)}.{m.group(3)}" if m.group(3) else m.group(2)
            line_no = start + i
            if line_no in seen_ns:
                continue
            seen_ns.add(line_no)
            obj.smells.append(SqlSmell("non_sargable", line_no,
                                       f"{m.group(1).upper()}({col}) in a predicate prevents "
                                       "index use"))  # fmt: skip
    for m in re.finditer(r"SELECT\s+\*", code, re.IGNORECASE):
        smell("select_star", m.start(), "SELECT * returns every column")
    for t in obj.temp_tables:
        tm = re.search(rf"TEMPORARY\s+TABLE\s+`?{re.escape(t)}", code, re.IGNORECASE)
        smell("temp_table", tm.start() if tm else 0, f"temporary table {t}")
    clock = _TIME_FUNCS.search(code)
    if clock:
        why = "makes results depend on the clock (cache keys/freshness must account for it)"
        smell("time_dependent", clock.start(), f"{clock.group(1).upper()} {why}")
    for m in _JOIN_ON.finditer(code):
        for a, c in ((m.group(1), m.group(2)), (m.group(3), m.group(4))):
            table = aliases.get(a.lower())
            if table:
                obj.join_columns.append(f"{table}.{c.lower()}")
    for m in re.finditer(r"\bWHERE\b(.*?)(\bGROUP\b|\bORDER\b|;|$)", code, re.I | re.DOTALL):
        for c in re.finditer(
            r"`?(\w+)`?\.`?(\w+)`?\s*(?:>=|<=|=|>|<|\bBETWEEN\b|\bIN\b)", m.group(1)
        ):
            table = aliases.get(c.group(1).lower())
            if table:
                obj.filter_columns.append(f"{table}.{c.group(2).lower()}")
    obj.join_columns = sorted(set(obj.join_columns))
    obj.filter_columns = sorted(set(obj.filter_columns))
    obj.smells.sort(key=lambda x: (x.line, x.kind))
    return obj


def _table_def(stmt: str, start: int, name: str, temporary: bool) -> SqlTableDef:
    t = SqlTableDef(name=name.lower(), line=start, temporary=temporary)
    body = stmt[stmt.find("(") + 1 : stmt.rfind(")")] if "(" in stmt else ""
    for part in re.split(r",(?![^()]*\))", body):
        p = part.strip()
        m = re.match(r"`?(\w+)`?\s+\w+.*\bPRIMARY\s+KEY\b", p, re.IGNORECASE)
        if m and not p.upper().startswith(("PRIMARY", "KEY", "INDEX", "UNIQUE")):
            t.indexed.append(m.group(1).lower())
            continue
        m = re.match(r"(?:PRIMARY\s+KEY|UNIQUE(?:\s+KEY|\s+INDEX)?|KEY|INDEX)\s*`?\w*`?\s*"
                     r"\(\s*`?(\w+)`?", p, re.IGNORECASE)  # fmt: skip
        if m:
            t.indexed.append(m.group(1).lower())
    return t


def parse_sql_file(text: str) -> SqlFile:
    out = SqlFile()
    for stmt, start, end in split_statements(text):
        code = "\n".join(_strip_comment(ln) for ln in stmt.splitlines())
        if m := _CREATE_VIEW.search(code):
            out.objects.append(analyse_object("view", m.group(1), stmt, start, end))
        elif m := _CREATE_PROC.search(code):
            out.objects.append(analyse_object("procedure", m.group(1), stmt, start, end))
        elif (m := _CREATE_TABLE.search(code)) and code.lstrip().upper().startswith("CREATE"):
            out.tables.append(_table_def(code, start, m.group(2), bool(m.group(1))))
        elif m := _CREATE_INDEX.search(code):
            first = m.group(2).split(",")[0].strip(" `").split("(")[0].lower()
            out.indexes.append((m.group(1).lower(), first, start))
    return out
