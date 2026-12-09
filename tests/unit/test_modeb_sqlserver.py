"""SQL Server as the Mode B sandbox (B2 on the Windows host): the per-run login, the
runtime hook, the harness wiring and the driver text. No Docker, no VM: the reset and the
row diff against a real SQL Server are checked by the live run
(docs/evidence/windows-host/live-runs.md)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from lma.modeb.harness import Harness
from lma.modeb.sqlserver import DB_PY, LINK_PY, SqlSandbox
from lma.modeb.stack import DRIVER_PY
from lma.winhost.base import HostError, RemoteResult, host_session
from lma.winhost.fake import FakeHost
from lma.winhost.forward import forwarder_argv
from lma.winhost.jobs import ServedApp, sql_access
from lma.winhost.scripts import sql_login_job

PW = "a1" * 24


def test_login_job_is_scoped_and_refuses_unsafe_input() -> None:
    job = sql_login_job(["Shop.Db"], "lma_run", PW)
    assert "CREATE LOGIN [$login] WITH PASSWORD" in job and "CHECK_POLICY = OFF" in job
    assert "ALTER ROLE db_owner ADD MEMBER [$login]" in job and "sysadmin" not in job
    assert "LoginMode" in job and "Restart-Service MSSQLSERVER" in job
    assert "Remove-Item -Force $PSCommandPath" in job  # the script holds the password
    for dbs, login, pw in (
        (["a'; DROP DATABASE x;--"], "lma_run", PW),
        (["Shop"], "lma run", PW),
        (["Shop"], "lma_run", "short"),
        (["Shop"], "lma_run", PW + "'"),
    ):
        with pytest.raises(ValueError, match="unsafe"):
            sql_login_job(dbs, login, pw)


def _served(fake: FakeHost, s: Any, dbs: dict[str, str]) -> ServedApp:
    return ServedApp(18081, SimpleNamespace(), s, "200", "VM", fake, dbs)  # type: ignore[arg-type]


def test_sql_access_makes_one_login_and_one_tunnel(tmp_path: Path) -> None:
    fake = FakeHost(work_root=tmp_path)
    with host_session(fake, "t") as s:
        acc = sql_access(_served(fake, s, {"A": "Shop", "B": "Shop"}), 11433)
        assert (acc.database, acc.user, acc.local_port) == ("Shop", "lma_run", 11433)
        assert ("tunnel", "11433->1433") in fake.events
        assert acc.password in fake.scripts["sql-login"] and acc.password not in repr(acc)
        acc.close()
        assert fake.tunnels[0].closed
        for dbs in ({}, {"A": "Shop", "B": "Other"}):
            with pytest.raises(HostError, match="exactly one SQL Server database"):
                sql_access(_served(fake, s, dbs), 11433)


def test_sql_access_names_a_missing_database_and_hides_the_password(tmp_path: Path) -> None:
    fake = FakeHost(work_root=tmp_path, files={"C:\\lma\\out": {"sql.login": "Shop"}})
    fake.results["sql-login"] = RemoteResult("sql-login", 3)
    with (
        host_session(fake, "t") as s,
        pytest.raises(HostError, match="database Shop does not exist"),
    ):
        sql_access(_served(fake, s, {"A": "Shop"}), 11433)
    assert not fake.tunnels and fake.alive == set()
    other = FakeHost(work_root=tmp_path / "o")

    def run(s: Any, script: str, *, name: str, timeout: int = 3600) -> RemoteResult:
        pw = script.split("$pw = '")[1].split("'")[0]
        return RemoteResult(name, 1, stderr=f"Login failed with {pw}")

    other.run = run  # type: ignore[method-assign]
    with host_session(other, "t") as s, pytest.raises(HostError) as e:
        sql_access(_served(other, s, {"A": "Shop"}), 11433)
    assert "Login failed with [REDACTED]" in str(e.value)


def test_sandbox_url_and_env() -> None:
    sb = SqlSandbox("Shop.Catalog Db", "lma_run", PW, 11433)
    assert sb.url() == (
        f"mssql+pymssql://lma_run:{PW}@127.0.0.1:1433/Shop.Catalog%20Db?charset=utf8"
    )
    assert sb.env() == {"LMA_DB_USER": "lma_run", "LMA_DB_PASSWORD": PW}


def test_driver_and_link_scripts_compile_and_carry_both_databases() -> None:
    compile(DRIVER_PY, "driver.py", "exec")
    compile(LINK_PY, "link.py", "exec")
    assert DB_PY in DRIVER_PY and "# @@DB@@" not in DRIVER_PY
    for needle in ("pymssql.connect", "pymysql.connect", "DBCC CHECKIDENT", "RESTART WITH",
                   "NOCHECK CONSTRAINT ALL", "SET IDENTITY_INSERT", "TRUNCATE TABLE"):  # fmt: skip
        assert needle in DRIVER_PY
    assert "LMA_DB_PASSWORD" in DRIVER_PY  # from the environment, not the payload file


def test_forwarder_carries_the_database_port_too() -> None:
    argv = forwarder_argv("n", 8001, 18081, more=[(1433, 11433)])
    assert argv[-5:] == ["8001", "host.docker.internal", "18081", "1433", "11433"]
    assert forwarder_argv("n", 8001, 18081)[-3:] == ["8001", "host.docker.internal", "18081"]


BASELINE = {
    "tables": {"Catalog": {"schema": "dbo", "table": "Catalog", "cols": ["Id", "Name"],
                           "types": ["int", "nvarchar"], "left_out": [], "identity": None,
                           "ident": None, "rows": [[1, "Mug"]]}},
    "sequences": {"[dbo].[catalog_hilo]": 31},
    "skipped": ["__MigrationHistory"],
}  # fmt: skip


class FakeStack:
    def __init__(self, fail_drive: str = "") -> None:
        self.calls: list[tuple[Any, ...]] = []
        self.fail_drive = fail_drive

    def start_sql_gateway(self, port: int) -> str:
        self.calls.append(("gateway", port))
        return "gw"

    def start_sql_link(self) -> str:
        self.calls.append(("link",))
        return "link"

    def start_python(self, app_dir: Path, env: dict[str, str], **kw: Any) -> str:
        self.calls.append(("python", env, kw["network"], kw["secret_env"]))
        return "target"

    def drive(self, app: str, work: Path, payload: dict[str, Any], timeout: int = 600,
              env: dict[str, str] | None = None) -> dict[str, Any]:  # fmt: skip
        self.calls.append(("drive", app, payload, env))
        if payload.get("mode") == "baseline":
            return {"baseline": BASELINE}
        if self.fail_drive:
            from lma.modeb.stack import StackError

            raise StackError(self.fail_drive)
        return {"results": []}

    def logs(self, name: str) -> str:
        return f"connect failed for lma_run:{PW}"

    def stop_app(self, name: str) -> None:
        self.calls.append(("stop", name))


def test_harness_uses_the_apps_database_as_the_sandbox(tmp_path: Path) -> None:
    stack = FakeStack()
    sb = SqlSandbox("Shop", "lma_run", PW, 11433)
    h = Harness(SimpleNamespace(), tmp_path, stack, sql=sb)  # type: ignore[arg-type]
    h.start("ignored")
    assert [c[0] for c in stack.calls] == ["gateway", "link", "drive", "stop"]
    _, app, payload, env = stack.calls[2]
    assert app == "link" and payload["mode"] == "baseline" and payload["db"] == {"kind": "mssql"}
    assert env == sb.env() and PW not in str(payload)
    assert h.database == "Shop" and h.tables == ["Catalog"] and h.baseline == BASELINE
    spec = SimpleNamespace(slug="brands", cases=[], session={}, stubs=[], mail=False)
    assert h.seed_for(spec) is BASELINE  # type: ignore[arg-type]
    assert "legacy app's own database" in h.seed_source
    # replay: the migrated app joins the link (no network of its own), login by name only
    stack.calls.clear()
    rec = {"seed": BASELINE, "results": []}
    out = h.replay(spec, tmp_path, rec, hidden=True)  # type: ignore[arg-type]
    kinds = [c[0] for c in stack.calls]
    assert kinds == ["link", "python", "drive", "stop", "stop"]
    _, env, network, secret = stack.calls[1]
    assert network == "container:link" and env == {} and secret == {"DATABASE_URL": sb.url()}
    assert stack.calls[2][1] == "link" and stack.calls[2][2]["seed"] is BASELINE
    assert PW not in out["logs"] and "[REDACTED]" in out["logs"]
    # a failing replay is an error, and never leaks the login
    bad = FakeStack(fail_drive=f"driver: {PW}")
    h2 = Harness(SimpleNamespace(), tmp_path, bad, sql=sb, baseline=BASELINE)  # type: ignore[arg-type]
    h2.tables = ["Catalog"]
    err = h2.replay(spec, tmp_path, rec, hidden=True)  # type: ignore[arg-type]
    assert "did not serve" in err["error"] and PW not in str(err)
    assert [c[1] for c in bad.calls if c[0] == "stop"] == ["target", "link"]


def test_netfx_runtime_hands_out_the_sandbox_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from lma.modeb.sources.netfx_runtime import NetfxRuntime

    fake = FakeHost(work_root=tmp_path, files={"C:\\lma\\out": {
        "restore.rc": "0", "build.rc": "0", "build.log": "", "serve.status": "200",
        "build.outputs": "C:\\lma\\src\\Web\\bin\\Web.dll\n",
        "serve.databases": '{"databases": {"Db": "Shop"}, "notes": []}'}})  # fmt: skip
    started: list[Any] = []

    def fwd(port: int, tunnel: int, *, name: str, more: Any = None) -> str:
        started.append((port, tunnel, more))
        return name

    monkeypatch.setattr("lma.modeb.sources.netfx_runtime.start_forwarder", fwd)
    rt = NetfxRuntime(fake, tmp_path, "App.sln", "src/Web", database=True)
    sb = rt.sandbox_db()
    assert sb is not None and sb.database == "Shop" and sb.tunnel_port == 11433
    assert rt.sandbox_db().password == sb.password  # type: ignore[union-attr]
    assert [e for e in fake.events if e[0] == "run"].count(("run", "sql-login")) == 1
    assert "Rewrite-Sql" in fake.scripts["serve"]  # served against the VM's SQL Server
    stack = SimpleNamespace(_name=lambda role: f"lma-mb-{role}-t", containers=[])
    rt.start(stack, SimpleNamespace(), tmp_path / "w")  # type: ignore[arg-type]
    assert started == [(8001, 18081, [(1433, 11433)])]
    rt.close()
    assert fake.alive == set() and all(t.closed for t in fake.tunnels)
    # an app without a database: no login, no second tunnel
    plain = NetfxRuntime(FakeHost(work_root=tmp_path), tmp_path, "App.sln", "src/Web")
    assert plain.sandbox_db() is None
