"""SQL Server as the Mode B sandbox database (B2, .NET Framework on the Windows host).

The database is the legacy app's own, on the VM's SQL Server (lma.winhost). It is reached
from this machine through an SSH tunnel, with a SQL login made for this run only:

    gateway   container with a route to this machine: unix socket (shared volume) -> tunnel
    link      `--network none` container: 127.0.0.1:1433 -> that unix socket. The migrated
              app and the case driver share its loopback, so the app still has no network
              of its own, only the database.
    record    the legacy side's loopback forwarder (lma.winhost.forward) carries 1433 too

Seed: the baseline is the database as the legacy app made it (its own schema and seed
rows), read once before the first case. Every case starts from it: rows deleted and put
back, identity counters and sequences set back. Rung 4 is the same row-by-row diff as on
MariaDB. Not restored: state the app keeps in memory, rowversion and computed columns
(left out of the rows), tables EF keeps for itself (__MigrationHistory).

This module holds text and facts only (no Docker calls): lma.modeb.stack imports it.
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import quote

MSSQL_PORT = 1433
SQL_SOCKET = "mssql.sock"  # in the stack's socket volume
MAX_BASELINE_ROWS = 5000
SKIP_TABLES = ("__MigrationHistory", "sysdiagrams")


@dataclass
class SqlSandbox:
    """How this run reaches the legacy database. The password is this run's own (made
    here, for a login that dies with the VM); it goes to containers as an environment
    variable and is never logged or written to a report."""

    database: str
    user: str
    password: str
    tunnel_port: int  # on this machine's 127.0.0.1
    label: str = "SQL Server on the Windows host"

    def env(self) -> dict[str, str]:
        return {"LMA_DB_USER": self.user, "LMA_DB_PASSWORD": self.password}

    def url(self) -> str:
        """SQLAlchemy URL for the migrated app (the link's loopback)."""
        return (
            f"mssql+pymssql://{quote(self.user)}:{quote(self.password)}@127.0.0.1:{MSSQL_PORT}"
            f"/{quote(self.database)}?charset=utf8"
        )

    def payload(self) -> dict[str, str]:
        return {"kind": "mssql"}


# One end listens, the other connects; each end is tcp:<host>:<port> or unix:<path>.
LINK_PY = """
import asyncio, os, sys
def parse(x):
    kind, _, rest = x.partition(":")
    if kind == "unix": return ("unix", rest)
    host, _, port = rest.rpartition(":")
    return ("tcp", host, int(port))
src, dst = parse(sys.argv[1]), parse(sys.argv[2])
async def pipe(r, w):
    try:
        while True:
            data = await r.read(65536)
            if not data: break
            w.write(data)
            await w.drain()
    except OSError:
        pass
    finally:
        w.close()
async def handle(r, w):
    try:
        if dst[0] == "unix": tr, tw = await asyncio.open_unix_connection(dst[1])
        else: tr, tw = await asyncio.open_connection(dst[1], dst[2])
    except OSError:
        w.close()
        return
    await asyncio.gather(pipe(r, tw), pipe(tr, w))
async def main():
    if src[0] == "unix":
        if os.path.exists(src[1]): os.remove(src[1])
        srv = await asyncio.start_unix_server(handle, src[1])
        os.chmod(src[1], 0o666)
    else:
        srv = await asyncio.start_server(handle, src[1], src[2])
    print("lma-link ready", flush=True)
    async with srv:
        await srv.serve_forever()
asyncio.run(main())
"""

# The driver's database part: `q`, `norm`, `snapshot`, `reset` for MariaDB (the default)
# or SQL Server, and `baseline` (SQL Server only). `p` is the payload.
DB_PY = r"""
DBK = (p.get("db") or {}).get("kind", "mysql")

def norm(v):
    if isinstance(v, decimal.Decimal): return str(v)
    if isinstance(v, datetime.datetime): return v.isoformat(sep=" ")
    if isinstance(v, (datetime.date, datetime.time)): return v.isoformat()
    if isinstance(v, uuid.UUID): return str(v)
    if isinstance(v, bytes):
        return "0x" + v.hex() if DBK == "mssql" else v.decode("utf-8", "replace")
    return v

if DBK == "mssql":
    import pymssql

    def connect():
        deadline = time.time() + 90
        while True:
            try:
                return pymssql.connect(
                    server="127.0.0.1", port=str(p.get("db_port", 1433)),
                    user=os.environ["LMA_DB_USER"], password=os.environ["LMA_DB_PASSWORD"],
                    database=p["database"], autocommit=True, charset="UTF-8",
                    login_timeout=10, timeout=120)
            except pymssql.Error:
                if time.time() > deadline: raise
                time.sleep(2)

    db = connect()

    def q(sql, args=None):
        with db.cursor() as c:
            c.execute(sql, args) if args is not None else c.execute(sql)
            return c.fetchall() if c.description else []

    SAFE = re.compile(r"^[^\[\]'\"\x00-\x1f]{1,128}$")

    def qn(name):
        if not SAFE.match(name):
            raise ValueError(f"unsupported object name: {name!r}")
        return f"[{name}]"

    def full(schema, name):
        return qn(schema) + "." + qn(name)

    def meta(t):
        return p["seed"]["tables"][t]

    def ser(v, typ):
        # a baseline value as JSON; text SQL Server converts back to the column's type
        if isinstance(v, datetime.datetime):
            ms = typ in ("datetime", "smalldatetime")
            return v.isoformat(timespec="milliseconds" if ms else "microseconds")
        return norm(v)

    BINARY = ("binary", "varbinary", "image")

    def baseline():
        skip = set(p.get("skip_tables") or [])
        out = {"tables": {}, "sequences": {}, "skipped": []}
        total = 0
        tabs = q("SELECT s.name, t.name, t.object_id FROM sys.tables t JOIN sys.schemas s "
                 "ON s.schema_id = t.schema_id WHERE t.is_ms_shipped = 0 ORDER BY 1, 2")
        for schema, name, oid in tabs:
            if name in skip:
                out["skipped"].append(name)
                continue
            cols = q("SELECT c.name, ty.name, c.is_identity, c.is_computed FROM sys.columns c "
                     "JOIN sys.types ty ON ty.user_type_id = c.user_type_id "
                     "WHERE c.object_id = %d ORDER BY c.column_id", (oid,))
            keep = [(c, ty) for c, ty, _i, comp in cols if not comp and ty != "timestamp"]
            left = [c for c, ty, _i, comp in cols if comp or ty == "timestamp"]
            ident = next((c for c, _ty, i, _c in cols if i), None)
            idv = q("SELECT CAST(seed_value AS bigint), CAST(increment_value AS bigint), "
                    "CAST(last_value AS bigint) FROM sys.identity_columns "
                    "WHERE object_id = %d", (oid,))
            f = full(schema, name)
            sel = ", ".join(qn(c) for c, _ in keep)
            rows = q(f"SELECT {sel} FROM {f} ORDER BY 1") if keep else []
            total += len(rows)
            if total > p.get("max_rows", 5000):
                raise SystemExit(f"baseline too large: more than {p.get('max_rows', 5000)} rows")
            key = name if schema == "dbo" else f"{schema}.{name}"
            out["tables"][key] = {
                "schema": schema, "table": name, "cols": [c for c, _ in keep],
                "types": [ty for _, ty in keep], "left_out": left, "identity": ident,
                "ident": list(idv[0]) if idv else None,
                "rows": [[ser(v, ty) for v, (_, ty) in zip(r, keep)] for r in rows]}
        seqs = q("SELECT s.name, q.name, CAST(q.increment AS bigint) FROM sys.sequences q "
                 "JOIN sys.schemas s ON s.schema_id = q.schema_id ORDER BY 1, 2")
        for schema, name, inc in seqs:
            f = full(schema, name)
            # one value is taken, so the next one is known whatever was used before
            v = q(f"SELECT CAST(NEXT VALUE FOR {f} AS bigint)")[0][0]
            out["sequences"][f] = int(v) + int(inc)
        return out

    def snapshot():
        out = {}
        for t in p["tables"]:
            m = meta(t)
            sel = ", ".join(qn(c) for c in m["cols"])
            rows = q(f"SELECT {sel} FROM {full(m['schema'], m['table'])} ORDER BY 1")
            out[t] = [dict(zip(m["cols"], map(norm, r))) for r in rows]
        return out

    def reset():
        # the whole reset starts again from its first statement, so a connection the
        # tunnel dropped is opened again and the reset repeated (twice)
        global db
        for left in (2, 1, 0):
            try:
                return _reset()
            except pymssql.OperationalError:
                if not left: raise
                try: db.close()
                except Exception: pass
                db = connect()

    def batch(sql, args=()):
        # several statements in one round trip (the server is a tunnel away). The batch
        # stops at its first error and must reach its last line, or the reset failed.
        done = False
        with db.cursor() as c:
            c.execute("SET NOCOUNT ON; SET XACT_ABORT ON;\n" + sql
                      + "\nSELECT 'lma-batch-done';", tuple(args))
            while True:
                if c.description:
                    done = done or any(r[0] == "lma-batch-done" for r in c.fetchall())
                if not c.nextset():
                    break
        if not done:
            raise RuntimeError("database reset: a batch did not run to its end")

    def _reset():
        names = {t: full(meta(t)["schema"], meta(t)["table"]) for t in p["tables"]}
        batch("\n".join([f"ALTER TABLE {f} NOCHECK CONSTRAINT ALL;" for f in names.values()]
                        + [f"DELETE FROM {f};" for f in names.values()]))
        for t, f in names.items():
            m = meta(t)
            sql, args = [], []
            f = f.replace("%", "%%")  # these batches take parameters
            if m["rows"]:
                cols = ", ".join(qn(c) for c in m["cols"]).replace("%", "%%")
                ph = ", ".join("CONVERT(varbinary(max), %s, 1)" if ty in BINARY else "%s"
                               for ty in m["types"])
                if m["identity"]: sql.append(f"SET IDENTITY_INSERT {f} ON;")
                for r in m["rows"]:  # one INSERT per row, as before: no shared column type
                    sql.append(f"INSERT INTO {f} ({cols}) VALUES ({ph});")
                    args += list(r)
                if m["identity"]: sql.append(f"SET IDENTITY_INSERT {f} OFF;")
            if m["ident"]:
                seed, inc, last = m["ident"]
                to = last if last is not None else seed - inc
                # an unused counter needs no reset
                sql.append("IF (SELECT last_value FROM sys.identity_columns WHERE object_id = "
                           "OBJECT_ID(%s)) IS NOT NULL "
                           f"DBCC CHECKIDENT ('{f}', RESEED, {int(to)}) WITH NO_INFOMSGS;")
                args.append(names[t])
            if sql:
                batch("\n".join(sql), args)
        batch("\n".join(
            [f"ALTER TABLE {f} WITH CHECK CHECK CONSTRAINT ALL;" for f in names.values()]
            + [f"ALTER SEQUENCE {f} RESTART WITH {int(start)};"
               for f, start in p["seed"]["sequences"].items()]))

    if p.get("mode") == "baseline":
        print(json.dumps({"baseline": baseline()}))
        sys.exit(0)
else:
    import pymysql
    db = pymysql.connect(unix_socket="/run/mysqld/mysqld.sock", user="root",
                         database=p["database"], autocommit=True, charset="utf8mb4")

    def q(sql, args=None):
        with db.cursor() as c:
            c.execute(sql, args)
            return c.fetchall() if c.description else []

    def snapshot():
        out = {}
        for t in p["tables"]:
            cols = [r[0] for r in q(f"SHOW COLUMNS FROM `{t}`")]
            rows = q(f"SELECT * FROM `{t}` ORDER BY 1")
            out[t] = [dict(zip(cols, map(norm, r))) for r in rows]
        return out

    def reset():
        q("SET FOREIGN_KEY_CHECKS=0")
        for t in p["tables"]:
            q(f"TRUNCATE TABLE `{t}`")
        for stmt in p["seed"]:
            q(stmt)
        q("SET FOREIGN_KEY_CHECKS=1")
"""
