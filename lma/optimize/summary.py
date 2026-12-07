# ruff: noqa: S608 - generates SQL from parsed identifiers of the legacy SQL
"""Ladder step (c): summary table with incremental refresh, generated from the legacy SQL.

MySQL / MariaDB have no materialized views, so the candidate is a summary table plus
triggers that recompute exactly the buckets a write touches (synchronously: the summary is
never stale, so the step needs no freshness sign-off). Deterministic: the view and the
procedure are parsed (sqlglot + a few patterns); no model writes this SQL.

Supported shape (the classic legacy report), anything else is reported as not covered:

- a view grouping by one time bucket, `DATE_FORMAT(<base>.<time>, '%Y-%m' | '%Y-%m-%d')`,
  over a base table plus equi-joined tables, optionally windowed by
  `<base>.<time> >= NOW() - INTERVAL n unit`; select items are the bucket key, aggregates
  (counted inside the window) and scalar subqueries correlated only through the bucket
  (counted over the whole bucket);
- a procedure that loops a cursor over that view and adds per-row scalar queries keyed by
  the bucket into a temporary table, then returns it sorted.

The rolling NOW() window is handled exactly: buckets that start inside the window are read
from the summary; the one bucket the window cuts is aggregated live (a sargable range), so
results equal the legacy view at every instant, not only at the frozen sandbox clock."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

import sqlglot
from sqlglot import exp

FORMATS = {"%Y-%m": ("MONTH", "CONCAT({b}, '-01')", 10), "%Y-%m-%d": ("DAY", "{b}", 10)}
DATE_TYPES = ("DATETIME", "DATE", "TIMESTAMP")
_PROC = re.compile(r"CREATE\s+(?:DEFINER\s*=\s*\S+\s+)?PROCEDURE\s+`?(\w+)`?\s*\(([^)]*)\)", re.I)
_CURSOR = re.compile(r"DECLARE\s+(\w+)\s+CURSOR\s+FOR\s+(SELECT\b.*?);", re.I | re.S)
_FETCH = re.compile(r"FETCH\s+(\w+)\s+INTO\s+([^;]+);", re.I)
_INSERT = re.compile(r"INSERT\s+INTO\s+(\w+)\s+(SELECT\b.*?);", re.I | re.S)
_TMP = re.compile(r"CREATE\s+TEMPORARY\s+TABLE\s+(\w+)\s*\((.*?)\)\s*;", re.I | re.S)
_FINAL = re.compile(r"SELECT\s+\*\s+FROM\s+(\w+)\s+ORDER\s+BY\s+([^;]+);", re.I)
_COMMENT = re.compile(r"--[^\n]*")


class NotCovered(ValueError):
    """The SQL is outside the supported shape: no summary candidate (stated in the report)."""


def _sql(e: exp.Expression) -> str:
    return e.sql(dialect="mysql")


@dataclass
class Col:
    name: str
    role: str  # key | windowed | bucket_wide
    expr: str  # SQL for the refresh query (bucket-wide: correlated through p_bucket)


@dataclass
class BucketView:
    view: str
    fmt: str
    key_sql: str  # DATE_FORMAT(o.created_at, '%Y-%m')
    base_table: str
    base_alias: str
    time_col: str
    from_sql: str
    links: dict[str, tuple[str, str]]  # joined table -> (its column, base column)
    window: tuple[str, str] | None  # (n, unit)
    other_where: str | None
    cols: list[Col]
    extra: list[Col] = field(default_factory=list)  # from the procedure, x_<name>

    @property
    def summary(self) -> str:
        return f"lma_sum_{self.view}"

    @property
    def key_name(self) -> str:
        return next(c.name for c in self.cols if c.role == "key")

    @property
    def unit(self) -> str:
        return FORMATS[self.fmt][0]

    def start(self, bucket_sql: str) -> str:
        return f"CAST({FORMATS[self.fmt][1].format(b=bucket_sql)} AS DATETIME)"

    @property
    def cut(self) -> str:
        if self.window is None:
            raise NotCovered(f"{self.view}: no window")
        return f"DATE_SUB(NOW(), INTERVAL {self.window[0]} {self.window[1]})"

    def summary_cols(self) -> list[Col]:
        return [c for c in self.cols if c.role != "key"] + self.extra


def _unwrap(e: exp.Expression) -> exp.Expression:
    while isinstance(e, exp.TsOrDsToTimestamp | exp.Cast | exp.TsOrDsToDate):
        e = e.this
    return e


def _bucket(e: exp.Expression) -> tuple[str, exp.Column] | None:
    """(format, column) if `e` is DATE_FORMAT(<column>, <supported format>)."""
    if not isinstance(e, exp.TimeToStr):
        return None
    fmt = e.args.get("format")
    col = _unwrap(e.this)
    if isinstance(fmt, exp.Literal) and fmt.this in FORMATS and isinstance(col, exp.Column):
        return fmt.this, col
    return None


def _window(cond: exp.Expression, alias: str, time_col: str) -> tuple[str, str] | None:
    if not isinstance(cond, exp.GTE):
        return None
    left, right = cond.this, cond.expression
    now: exp.Expression | None = None
    n: exp.Expression | None = None
    unit: exp.Expression | None = None
    if not (isinstance(left, exp.Column) and left.table == alias and left.name == time_col):
        return None
    if isinstance(right, exp.DateSub):
        now, n, unit = right.this, right.expression, right.args.get("unit")
    elif isinstance(right, exp.Sub) and isinstance(right.expression, exp.Interval):
        now, n, unit = right.this, right.expression.this, right.expression.args.get("unit")
    if now is None or not (isinstance(now, exp.Anonymous | exp.CurrentTimestamp)):
        return None
    if isinstance(now, exp.Anonymous) and str(now.this).upper() != "NOW":
        return None
    if not isinstance(n, exp.Literal) or unit is None:
        return None
    return str(int(n.this)), unit.name.upper()


def _sargable(node: exp.Expression, fmt: str, date_cols: set[str], default_table: str) -> None:
    """DATE_FORMAT(c, fmt) = p_bucket  ->  c >= lma_lo AND c < lma_hi (date-typed c only)."""
    for eq in list(node.find_all(exp.EQ)):
        for a, b in ((eq.this, eq.expression), (eq.expression, eq.this)):
            bk = _bucket(a)
            if not (bk and isinstance(b, exp.Column) and b.name == "p_bucket" and not b.table):
                continue
            f, c = bk
            if f == fmt and f"{c.table or default_table}.{c.name}".lower() in date_cols:
                rng = sqlglot.parse_one(f"{_sql(c)} >= lma_lo AND {_sql(c)} < lma_hi", read="mysql")
                eq.replace(exp.Paren(this=rng))
            break


def _date_cols(
    cols: dict[str, list[tuple[str, str]]], aliases: dict[str, str] | None = None
) -> set[str]:
    """table.column (and alias.column) for every date-typed column."""
    out = {
        f"{t}.{c}".lower()
        for t, cs in cols.items()
        for c, ty in cs
        if ty.upper().startswith(DATE_TYPES)
    }
    for a, t in (aliases or {}).items():
        out |= {f"{a}.{c.split('.', 1)[1]}" for c in list(out) if c.split(".", 1)[0] == t}
    return out


def _table_alias(alias_map: dict[str, str], t: exp.Table) -> None:
    alias_map[(t.alias or t.name).lower()] = t.name.lower()


def parse_bucket_view(name: str, sql: str, cols: dict[str, list[tuple[str, str]]]) -> BucketView:
    try:
        st = sqlglot.parse_one(_COMMENT.sub("", sql), read="mysql")
    except sqlglot.errors.ParseError as e:
        raise NotCovered(f"{name}: does not parse: {e}") from e
    sel = st.expression if isinstance(st, exp.Create) else None
    if not isinstance(sel, exp.Select):
        raise NotCovered(f"{name}: not a CREATE VIEW ... SELECT")
    group = sel.args.get("group")
    if group is None or len(group.expressions) != 1 or _bucket(group.expressions[0]) is None:
        raise NotCovered(f"{name}: not grouped by one DATE_FORMAT time bucket")
    fmt, tcol = _bucket(group.expressions[0])  # type: ignore[misc]
    key_sql = _sql(group.expressions[0])
    frm = sel.args.get("from_") or sel.args.get("from")
    if frm is None or not isinstance(frm.this, exp.Table):
        raise NotCovered(f"{name}: FROM is not a single table")
    base = frm.this
    base_alias = (base.alias or base.name).lower()
    if (tcol.table or base_alias).lower() != base_alias:
        raise NotCovered(f"{name}: the bucket column is not on the base table")
    outer = {base_alias: base.name.lower()}
    links: dict[str, tuple[str, str]] = {}
    for j in sel.args.get("joins") or []:
        t, on = j.this, j.args.get("on")
        if not isinstance(t, exp.Table) or not isinstance(on, exp.EQ):
            raise NotCovered(f"{name}: join {_sql(j)} is not a single-column equi-join")
        ja = (t.alias or t.name).lower()
        a, b = on.this, on.expression
        if not (isinstance(a, exp.Column) and isinstance(b, exp.Column)):
            raise NotCovered(f"{name}: join {_sql(j)} is not a single-column equi-join")
        if a.table.lower() == base_alias:
            a, b = b, a
        if a.table.lower() != ja or b.table.lower() != base_alias:
            raise NotCovered(f"{name}: join {_sql(j)} does not join the base table")
        _table_alias(outer, t)
        links[t.name.lower()] = (a.name, b.name)
    window, others = None, []
    where = sel.args.get("where")
    conds: list[exp.Expression] = []
    if where is not None:
        conds = [*where.this.flatten()] if isinstance(where.this, exp.And) else [where.this]  # type: ignore[list-item]
    for cond in conds:
        w = _window(cond, base_alias, tcol.name)
        if w and window is None:
            window = w
        else:
            others.append(_sql(cond))
    if window is None:
        raise NotCovered(f"{name}: no NOW() window on {base_alias}.{tcol.name} (not covered yet)")
    out: list[Col] = []
    for item in sel.expressions:
        if not isinstance(item, exp.Alias):
            raise NotCovered(f"{name}: select item {_sql(item)} has no name")
        body = item.this
        if _sql(body) == key_sql:
            out.append(Col(item.alias, "key", key_sql))
        elif isinstance(body, exp.Subquery):
            inner: dict[str, str] = {}
            for t in body.find_all(exp.Table):
                _table_alias(inner, t)
            body = body.copy()
            for c in list(body.find_all(exp.Column)):
                if c.table and c.table.lower() in outer and c.table.lower() not in inner:
                    anc = c.find_ancestor(exp.TimeToStr)
                    if anc is None or _sql(anc) != key_sql:
                        raise NotCovered(
                            f"{name}.{item.alias}: correlated on more than the time bucket"
                        )
                    anc.replace(exp.column("p_bucket"))
            for tn in set(inner.values()) - {base.name.lower()} - set(links):
                raise NotCovered(f"{name}.{item.alias}: table {tn} has no path to a bucket")
            sub_from = body.this.args.get("from_") or body.this.args.get("from")
            default = sub_from.this.name if sub_from is not None else ""
            _sargable(body, fmt, _date_cols(cols, inner), default)
            out.append(Col(item.alias, "bucket_wide", _sql(body)))
        elif body.find(exp.AggFunc) is not None and body.find(exp.Subquery) is None:
            out.append(Col(item.alias, "windowed", _sql(body)))
        else:
            raise NotCovered(
                f"{name}.{item.alias}: neither the bucket, an aggregate nor a subquery"
            )
    if sum(c.role == "key" for c in out) != 1:
        raise NotCovered(f"{name}: the bucket must be selected exactly once")
    from_sql = " ".join([_sql(base), *(_sql(j) for j in sel.args.get("joins") or [])])
    return BucketView(
        view=name,
        fmt=fmt,
        key_sql=key_sql,
        base_table=base.name.lower(),
        base_alias=base_alias,
        time_col=tcol.name,
        from_sql=from_sql,
        links=links,
        window=window,
        other_where=" AND ".join(f"({o})" for o in others) or None,
        cols=out,
    )


@dataclass
class ProcRewrite:
    name: str
    params: str
    select: str  # the set-based body


_CAST = [
    (re.compile(r"^(?:INT|INTEGER|BIGINT|SMALLINT|TINYINT|MEDIUMINT)\b", re.I), "SIGNED"),
    (re.compile(r"^DECIMAL\s*\(\s*\d+\s*,\s*\d+\s*\)", re.I), None),
    (re.compile(r"^(?:VAR)?CHAR\s*\(\s*(\d+)\s*\)", re.I), "CHAR"),
    (re.compile(r"^(?:DATETIME|DATE)\b", re.I), None),
]


def _cast(expr: str, typ: str) -> str:
    for rx, to in _CAST:
        m = rx.match(typ.strip())
        if not m:
            continue
        if to == "SIGNED":
            return f"CAST({expr} AS SIGNED)"
        if to == "CHAR":
            return f"CAST({expr} AS CHAR({m.group(1)}))"
        return f"CAST({expr} AS {m.group(0).upper().replace(' ', '')})"
    return expr


def parse_cursor_proc(
    name: str, sql: str, bv: BucketView, cols: dict[str, list[tuple[str, str]]]
) -> ProcRewrite:
    """The cursor-over-view procedure -> one set-based SELECT over view + summary. Adds the
    per-row bucket queries to `bv.extra`."""
    code = _COMMENT.sub("", sql)
    pm = next((x for x in _PROC.finditer(code) if x.group(1) == name), None)
    cur, fetch, ins = _CURSOR.search(code), _FETCH.search(code), _INSERT.search(code)
    tmp, final = _TMP.search(code), _FINAL.search(code)
    if not (pm and cur and fetch and ins and tmp and final):
        raise NotCovered(f"{name}: not the cursor -> temporary table -> sorted SELECT shape")
    if not (ins.group(1) == tmp.group(1) == final.group(1)):
        raise NotCovered(f"{name}: inserts into a different table than it returns")
    params = {
        p.split()[-2] if len(p.split()) > 2 else p.split()[0]
        for p in pm.group(2).split(",")
        if p.strip()
    }
    csel = sqlglot.parse_one(cur.group(2), read="mysql")
    cfrom = csel.args.get("from_") or csel.args.get("from")
    if not isinstance(csel, exp.Select) or cfrom is None or cfrom.this.name.lower() != bv.view:
        raise NotCovered(f"{name}: the cursor does not read {bv.view}")
    ccols = [c.alias_or_name for c in csel.expressions]
    fvars = [v.strip() for v in fetch.group(2).split(",")]
    if len(fvars) != len(ccols):
        raise NotCovered(f"{name}: FETCH and cursor columns differ")
    var_col = dict(zip(fvars, ccols, strict=True))
    key_vars = {v for v, c in var_col.items() if c == bv.key_name}
    cwhere = csel.args.get("where")
    if cwhere is not None:
        cwhere = cwhere.this.copy()
        for c in cwhere.find_all(exp.Column):
            if not c.table and c.name not in params:
                c.set("table", exp.to_identifier("v"))
    tcols = [
        (m.group(1), m.group(2).strip())
        for m in re.finditer(
            r"(\w+)\s+([A-Za-z]+(?:\s*\([^)]*\))?)\s*(?:,|$)", tmp.group(2).strip()
        )
    ]
    isel = sqlglot.parse_one(ins.group(2), read="mysql")
    if len(isel.expressions) != len(tcols):
        raise NotCovered(f"{name}: INSERT and temporary table columns differ")
    date_cols = _date_cols(cols)
    out = []
    for item, (tname, ttype) in zip(isel.expressions, tcols, strict=True):
        if isinstance(item, exp.Column) and not item.table and item.name in var_col:
            out.append(_cast(f"v.{var_col[item.name]}", ttype) + f" AS {tname}")
            continue
        if not isinstance(item, exp.Subquery):
            raise NotCovered(f"{name}: INSERT item {_sql(item)} is not a variable or a subquery")
        body = item.copy()
        tables = {t.name.lower() for t in body.find_all(exp.Table)}
        if tables - {bv.base_table} - set(bv.links):
            raise NotCovered(f"{name}.{tname}: reads tables with no path to a bucket")
        for c in list(body.find_all(exp.Column)):
            if not c.table and c.name in var_col:
                if c.name not in key_vars:
                    raise NotCovered(f"{name}.{tname}: keyed by more than the bucket")
                eq = c.parent
                other = None
                if isinstance(eq, exp.EQ):
                    other = eq.this if eq.expression is c else eq.expression
                bk = _bucket(other) if other is not None else None
                if not bk or bk[0] != bv.fmt:
                    raise NotCovered(f"{name}.{tname}: not keyed by the same time bucket")
                c.replace(exp.column("p_bucket"))
        sub_from = body.this.args.get("from_") or body.this.args.get("from")
        _sargable(body, bv.fmt, date_cols, sub_from.this.name if sub_from is not None else "")
        bv.extra.append(Col(f"x_{tname}", "bucket_wide", _sql(body)))
        out.append(_cast(f"s.x_{tname}", ttype) + f" AS {tname}")
    where = f"\n  WHERE {_sql(cwhere)}" if cwhere is not None else ""
    select = (
        "  SELECT "
        + ",\n         ".join(out)
        + f"\n  FROM {bv.view} v JOIN {bv.summary} s ON s.lma_bucket = v.{bv.key_name}"
        + where
        + f"\n  ORDER BY {final.group(2).strip()};"
    )
    return ProcRewrite(name, pm.group(2).strip(), select)


def _refresh_select(bv: BucketView) -> str:
    sc = bv.summary_cols()
    items = [f"{bv.key_sql} AS lma_bucket", *(f"{c.expr} AS {c.name}" for c in sc)]
    where = f"{bv.base_alias}.{bv.time_col} >= lma_lo AND {bv.base_alias}.{bv.time_col} < lma_hi"
    if bv.other_where:
        where += f" AND {bv.other_where}"
    return (
        "SELECT " + ",\n         ".join(items) + f"\n  FROM {bv.from_sql}\n  WHERE {where}\n"
        f"  GROUP BY {bv.key_sql}"
    )


def _key_type(cols: dict[str, list[tuple[str, str]]], table: str, col: str) -> str:
    typ = next((ty for c, ty in cols.get(table, []) if c.lower() == col.lower()), "BIGINT")
    return typ.split()[0].upper() if typ else "BIGINT"


def candidate_sql(
    bv: BucketView,
    proc: ProcRewrite | None,
    cols: dict[str, list[tuple[str, str]]],
    prerequisite: str = "",
) -> str:
    """The reviewed migration script: indexes (prerequisite), summary table, refresh
    procedures, initial fill, triggers, then the view (and procedure) over the summary."""
    s, unit, b = bv.summary, bv.unit, f"{bv.base_alias}.{bv.time_col}"
    refresh = f"lma_refresh_{bv.view}"
    names = ["lma_bucket", *(c.name for c in bv.summary_cols())]
    empty = _refresh_select(bv).replace("p_bucket", "CAST(NULL AS CHAR(10))")
    empty = empty.replace("lma_lo", "NULL").replace("lma_hi", "NULL")
    parts = [
        f"-- (c) summary table for {bv.view}: one row per {unit.lower()} bucket, recomputed by\n"
        "-- triggers for exactly the buckets a write touches. Never stale.",
    ]
    if prerequisite.strip():
        parts.append(
            "-- prerequisite: the accepted index candidate (refresh = range scans)\n"
            + prerequisite.strip()
        )
    parts += [
        f"DROP TABLE IF EXISTS {s};",
        f"CREATE TABLE {s} AS\n{empty.replace('GROUP BY', 'AND 1 = 0 GROUP BY')};",
        f"ALTER TABLE {s} ADD PRIMARY KEY (lma_bucket);",
        f"DROP PROCEDURE IF EXISTS {refresh};",
        "DELIMITER //",
        f"CREATE PROCEDURE {refresh}(IN p_bucket VARCHAR(10))\nBEGIN\n"
        "  DECLARE lma_lo DATETIME;\n  DECLARE lma_hi DATETIME;\n"
        "  IF p_bucket IS NOT NULL THEN\n"
        f"    SET lma_lo = {bv.start('p_bucket')};\n"
        f"    SET lma_hi = lma_lo + INTERVAL 1 {unit};\n"
        f"    DELETE FROM {s} WHERE lma_bucket = p_bucket;\n"
        f"    INSERT INTO {s} ({', '.join(names)})\n  {_refresh_select(bv)};\n"
        "  END IF;\nEND //",
        "DELIMITER ;",
    ]
    for t, (_tc, bc) in sorted(bv.links.items()):
        p = f"{refresh}_by_{t}"
        parts += [
            f"DROP PROCEDURE IF EXISTS {p};",
            "DELIMITER //",
            f"CREATE PROCEDURE {p}(IN p_key {_key_type(cols, bv.base_table, bc)})\nBEGIN\n"
            "  DECLARE done INT DEFAULT 0;\n  DECLARE b VARCHAR(10);\n"
            f"  DECLARE cur CURSOR FOR SELECT DISTINCT DATE_FORMAT({bv.time_col}, '{bv.fmt}') "
            f"FROM {bv.base_table} WHERE {bc} = p_key AND {bv.time_col} IS NOT NULL;\n"
            "  DECLARE CONTINUE HANDLER FOR NOT FOUND SET done = 1;\n"
            "  IF p_key IS NOT NULL THEN\n    OPEN cur;\n    l: LOOP\n"
            "      FETCH cur INTO b;\n      IF done THEN LEAVE l; END IF;\n"
            f"      CALL {refresh}(b);\n    END LOOP;\n    CLOSE cur;\n  END IF;\nEND //",
            "DELIMITER ;",
        ]
    fill = f"lma_fill_{bv.view}"
    parts += [
        f"DROP PROCEDURE IF EXISTS {fill};",
        "DELIMITER //",
        f"CREATE PROCEDURE {fill}()\nBEGIN\n"
        "  DECLARE done INT DEFAULT 0;\n  DECLARE b VARCHAR(10);\n"
        f"  DECLARE cur CURSOR FOR SELECT DISTINCT DATE_FORMAT({bv.time_col}, '{bv.fmt}') "
        f"FROM {bv.base_table} WHERE {bv.time_col} IS NOT NULL;\n"
        "  DECLARE CONTINUE HANDLER FOR NOT FOUND SET done = 1;\n"
        "  OPEN cur;\n  l: LOOP\n    FETCH cur INTO b;\n    IF done THEN LEAVE l; END IF;\n"
        f"    CALL {refresh}(b);\n  END LOOP;\n  CLOSE cur;\nEND //",
        "DELIMITER ;",
        f"CALL {fill}();",
    ]
    fb = f"DATE_FORMAT({{r}}.{bv.time_col}, '{bv.fmt}')"
    trig = [(bv.base_table, fb, refresh)] + [
        (t, f"{{r}}.{tc}", f"{refresh}_by_{t}") for t, (tc, _) in sorted(bv.links.items())
    ]
    for t, arg, proc_name in trig:
        new, old = arg.format(r="NEW"), arg.format(r="OLD")
        tg = f"lma_sum_{bv.view}_{t}"
        parts += [
            f"DROP TRIGGER IF EXISTS {tg}_ai;",
            f"DROP TRIGGER IF EXISTS {tg}_au;",
            f"DROP TRIGGER IF EXISTS {tg}_ad;",
            f"CREATE TRIGGER {tg}_ai AFTER INSERT ON {t} FOR EACH ROW CALL {proc_name}({new});",
            f"CREATE TRIGGER {tg}_ad AFTER DELETE ON {t} FOR EACH ROW CALL {proc_name}({old});",
            "DELIMITER //",
            f"CREATE TRIGGER {tg}_au AFTER UPDATE ON {t} FOR EACH ROW\nBEGIN\n"
            f"  CALL {proc_name}({old});\n"
            f"  IF NOT ({new} <=> {old}) THEN CALL {proc_name}({new}); END IF;\nEND //",
            "DELIMITER ;",
        ]
    cut_start = bv.start(f"DATE_FORMAT({bv.cut}, '{bv.fmt}')")
    first_full = f"{cut_start} + INTERVAL ({bv.cut} > {cut_start}) {unit}"
    stored = ", ".join(
        f"s.lma_bucket AS {c.name}" if c.role == "key" else f"s.{c.name} AS {c.name}"
        for c in bv.cols
    )
    live = ", ".join(
        f"b.lma_bucket AS {c.name}"
        if c.role == "key"
        else f"b.{c.name} AS {c.name}"
        if c.role == "windowed"
        else f"s.{c.name} AS {c.name}"
        for c in bv.cols
    )
    windowed = [f"{c.expr} AS {c.name}" for c in bv.cols if c.role == "windowed"]
    lw = f"{b} >= {bv.cut} AND {b} < {first_full}"
    if bv.other_where:
        lw += f" AND {bv.other_where}"
    parts.append(
        f"-- buckets that start inside the window come from {s}; the bucket the window cuts\n"
        "-- is aggregated live over [cutoff, first full bucket) with a sargable range.\n"
        f"CREATE OR REPLACE VIEW {bv.view} AS\nSELECT {stored}\nFROM {s} s\n"
        f"WHERE {bv.start('s.lma_bucket')} >= {bv.cut}\nUNION ALL\nSELECT {live}\n"
        f"FROM (SELECT {', '.join([f'{bv.key_sql} AS lma_bucket', *windowed])}\n"
        f"      FROM {bv.from_sql}\n      WHERE {lw}\n      GROUP BY {bv.key_sql}) b\n"
        f"JOIN {s} s ON s.lma_bucket = b.lma_bucket;"
    )
    if proc is not None:
        parts += [
            f"DROP PROCEDURE IF EXISTS {proc.name};",
            "DELIMITER //",
            f"CREATE PROCEDURE {proc.name}({proc.params})\nBEGIN\n{proc.select}\nEND //",
            "DELIMITER ;",
        ]
    return "\n".join(parts) + "\n"


def restore_sql(bv: BucketView, legacy: dict[str, str]) -> str:
    """Put the legacy objects back (for the after-writes parity check) and drop the
    triggers, keeping the base data."""
    out = [
        f"DROP TRIGGER IF EXISTS lma_sum_{bv.view}_{t}_{tag};"
        for t in [bv.base_table, *sorted(bv.links)]
        for tag in ("ai", "au", "ad")
    ]
    for name, text in legacy.items():
        if _PROC.search(text):
            out.append(f"DROP PROCEDURE IF EXISTS {name};")
        out.append(text)
    return "\n".join(out) + "\n"


def write_workload(
    bv: BucketView, cols: dict[str, list[tuple[str, str]]], scale_rows: int, offset: int
) -> list[dict[str, Any]]:
    """Deterministic writes shaped like the graph's writers (insert, backdate, move between
    buckets, update, delete, orphan then attach), aimed at every kind of bucket: current,
    closed inside the window, the bucket the window cuts (both sides of the cutoff)."""
    base, t = bv.base_table, bv.time_col
    nid = scale_rows * 10 + 1000 * (offset + 1)
    ins_cols = [(c, ty) for c, ty in cols.get(base, []) if c.lower() not in ("id", t.lower())]

    def lit(c: str, ty: str, k: int) -> str:
        u = ty.upper()
        if c.lower().endswith("_id"):
            return str(1 + k)
        if u.startswith(("DECIMAL", "NUMERIC", "FLOAT", "DOUBLE")):
            return f"{100 + k}.25"
        if u.startswith(("INT", "BIGINT", "SMALLINT", "TINYINT")):
            return str(k)
        if "status" in c.lower():
            return "'paid'" if k % 2 else "'open'"
        return f"'w{offset}-{k}'"

    def ins_base(k: int, when: str, id_: int | None = None) -> str:
        names = ["id", *(c for c, _ in ins_cols), t]
        vals = [str(id_ or nid + k), *(lit(c, ty, k) for c, ty in ins_cols), when]
        return f"INSERT INTO {base} ({', '.join(names)}) VALUES ({', '.join(vals)})"

    cut = bv.cut if bv.window else "NOW() - INTERVAL 24 MONTH"
    w: list[tuple[str, str]] = [
        ("insert now (current bucket)", ins_base(0, "NOW()")),
        ("backdated insert, closed bucket", ins_base(1, f"NOW() - INTERVAL 5 {bv.unit}")),
        ("insert just after the cutoff", ins_base(2, f"{cut} + INTERVAL 1 HOUR")),
        ("insert just before the cutoff", ins_base(3, f"{cut} - INTERVAL 1 HOUR")),
        (
            "move a row to the previous bucket",
            f"UPDATE {base} SET {t} = {t} - INTERVAL 1 {bv.unit} WHERE id = {7 + offset * 100}",
        ),
        ("delete a row", f"DELETE FROM {base} WHERE id = {9 + offset * 100}"),
    ]
    num = next(
        (
            c
            for c, ty in ins_cols
            if ty.upper().startswith(("DECIMAL", "INT")) and not c.lower().endswith("_id")
        ),
        None,
    )
    if num:
        w.append(
            (
                "update a measure",
                f"UPDATE {base} SET {num} = {num} + 1 WHERE id = {8 + offset * 100}",
            )
        )
    for lt, (lc, _bc) in sorted(bv.links.items()):
        lcols = [(c, ty) for c, ty in cols.get(lt, []) if c.lower() != "id"]
        lid: int = nid + 50

        def ins_link(
            k: int,
            ref: str,
            lcols: list[tuple[str, str]] = lcols,
            lt: str = lt,
            lc: str = lc,
            lid: int = lid,
        ) -> str:
            names = ["id", *(c for c, _ in lcols)]
            vals = [str(lid + k), *(ref if c == lc else lit(c, ty, k) for c, ty in lcols)]
            return f"INSERT INTO {lt} ({', '.join(names)}) VALUES ({', '.join(vals)})"

        status = next((c for c, _ in lcols if "status" in c.lower()), None)
        orphan = nid + 90
        w += [
            (f"{lt}: insert for the new row", ins_link(0, str(nid + 0))),
            (f"{lt}: insert for an old row", ins_link(1, str(11 + offset * 100))),
            (f"{lt}: insert an orphan", ins_link(2, str(orphan))),
            (f"{base}: insert the orphan's parent", ins_base(4, "NOW() - INTERVAL 2 DAY", orphan)),
            (
                f"{lt}: move to another parent",
                f"UPDATE {lt} SET {lc} = {12 + offset * 100} WHERE id = {13 + offset * 100}",
            ),
            (f"{lt}: delete", f"DELETE FROM {lt} WHERE id = {14 + offset * 100}"),
        ]
        if status:
            w.append(
                (
                    f"{lt}: status change",
                    f"UPDATE {lt} SET {status} = 'paid' WHERE id = {15 + offset * 100}",
                )
            )
    others = sorted(set(cols) - {base, *bv.links})
    for ot in others[:1]:
        ocols = [(c, ty) for c, ty in cols[ot] if c.lower() != "id"]
        names = ["id", *(c for c, _ in ocols)]
        vals = [str(nid + 70), *(lit(c, ty, 7) for c, ty in ocols)]
        w.append(
            (
                f"{ot}: unrelated table",
                f"INSERT INTO {ot} ({', '.join(names)}) VALUES ({', '.join(vals)})",
            )
        )
    return [
        {"id": f"w{offset}-{i:02d}", "what": what, "sql": sql} for i, (what, sql) in enumerate(w)
    ]
