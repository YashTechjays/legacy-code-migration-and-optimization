"""Windows host (lma/winhost): command construction, lifecycle, cleanup on failure, the
IP-restricted firewall, no default-project use, and the wiring behind the existing
interfaces. Nothing here touches a cloud: GcpHost runs on a RecordingRunner, the rest on
FakeHost."""

from __future__ import annotations

import json
import os
import signal
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from lma.config import Settings
from lma.migrate.sandbox import StepResult, TestCaseResult, TestRun
from lma.winhost import scripts
from lma.winhost.base import HostError, RemoteResult, host_session, load_session, save_session
from lma.winhost.config import WinHostConfig, configured_host, require_host
from lma.winhost.cost import estimate, vcpus
from lma.winhost.fake import FakeHost
from lma.winhost.gcp import GcpHost
from lma.winhost.runner import Completed, RecordingRunner, dry_answers
from lma.winhost.scripts import (
    BAKE_FAILED,
    READY,
    SITE_PORT,
    build_job,
    serve_job,
    startup_script,
    win_path,
)

PROJECT = "lma-test-project"


def cfg(**kw: Any) -> WinHostConfig:
    base: dict[str, Any] = {"provider": "gcp", "project": PROJECT, "zone": "europe-west4-b"}
    return WinHostConfig(**{**base, **kw})


def host(tmp_path: Path, *answers: Any, dry: bool = False, **kw: Any) -> GcpHost:
    r = RecordingRunner([*answers, *dry_answers()], dry=dry)
    return GcpHost(cfg(**kw), r, work_root=tmp_path, sleep=lambda _s: None)


def runner(h: GcpHost) -> RecordingRunner:
    assert isinstance(h.runner, RecordingRunner)
    return h.runner


def gcloud_cmds(h: GcpHost) -> list[list[str]]:
    return [c for c in runner(h).commands if c[0] == "gcloud"]


# ------------------------------------------------------------------ configuration
def test_no_host_configured_means_none() -> None:
    s = Settings(_env_file=None, lma_winhost_provider="", lma_gcp_project="")  # type: ignore[call-arg]
    assert configured_host(s) is None
    with pytest.raises(ValueError, match="no Windows host configured"):
        require_host(s)


def test_half_configured_host_is_refused_not_defaulted() -> None:
    s = Settings(_env_file=None, lma_winhost_provider="gcp", lma_gcp_project="")  # type: ignore[call-arg]
    with pytest.raises(ValueError, match="never taken from gcloud"):
        configured_host(s)
    bad = Settings(_env_file=None, lma_winhost_provider="gcp", lma_gcp_project="X!")  # type: ignore[call-arg]
    with pytest.raises(ValueError, match="not a valid project id"):
        configured_host(bad)


def test_configured_host_uses_the_settings(tmp_path: Path) -> None:
    s = Settings(_env_file=None, lma_winhost_provider="gcp", lma_gcp_project=PROJECT,  # type: ignore[call-arg]
                 lma_gcp_zone="us-east1-b", lma_winhost_machine_type="e2-standard-8")  # fmt: skip
    h = configured_host(s, runner=RecordingRunner(), work_root=str(tmp_path))
    assert h is not None and h.label == f"gcp:{PROJECT}/us-east1-b e2-standard-8"


# ------------------------------------------------------------------ commands
def test_every_gcloud_command_names_project_and_never_touches_config(tmp_path: Path) -> None:
    h = host(tmp_path)
    s = h.up("build")
    h.down(s)
    h.cleanup()
    cmds = gcloud_cmds(h)
    assert len(cmds) >= 8
    for c in cmds:
        assert f"--project={PROJECT}" in c, c
        assert "config" not in c[:3]
        if c[1:3] == ["compute", "instances"] and c[3] != "list":
            assert any(a.startswith("--zone=") for a in c), c
    with pytest.raises(HostError, match="never runs `gcloud config`"):
        h.gcloud("config", "set", "project", "x")


def test_firewall_allows_ssh_from_operator_only_and_denies_the_rest(tmp_path: Path) -> None:
    h = host(tmp_path, operator_cidr="198.51.100.7/32")
    s = h.up("build")
    allow, deny = [c for c in gcloud_cmds(h) if c[1:4] == ["compute", "firewall-rules", "create"]]
    assert "--rules=tcp:22" in allow and "--source-ranges=198.51.100.7/32" in allow
    assert "--priority=100" in allow and "--action=ALLOW" in allow
    assert f"--target-tags={s.vm}" in allow and f"--target-tags={s.vm}" in deny
    assert "--action=DENY" in deny and "--rules=all" in deny and "--priority=200" in deny
    joined = " ".join(" ".join(c) for c in runner(h).commands)
    assert "3389" not in joined and "rdp" not in joined.lower().replace("no rdp", "")
    h.down(s)


def test_operator_range_must_be_narrow(tmp_path: Path) -> None:
    with pytest.raises(HostError, match="too wide"):
        host(tmp_path, operator_cidr="203.0.0.0/16").operator_cidr()
    with pytest.raises(HostError, match="not public"):
        host(tmp_path, operator_cidr="192.168.1.5/32").operator_cidr()
    weird = host(tmp_path, lambda a: Completed(a, 0, "not an ip") if a[0] == "curl" else None)
    with pytest.raises(HostError, match="public IP"):
        weird.operator_cidr()
    real = host(tmp_path, lambda a: Completed(a, 0, "203.0.113.99\n") if a[0] == "curl" else None)
    assert real.operator_cidr() == "203.0.113.99/32"


def test_create_command_carries_the_safety_flags(tmp_path: Path) -> None:
    h = host(tmp_path, max_minutes=90)
    s = h.up("f2")
    create = next(c for c in gcloud_cmds(h) if c[1:4] == ["compute", "instances", "create"])
    for flag in ("--max-run-duration=90m", "--instance-termination-action=DELETE",
                 "--no-service-account", "--no-scopes", "--boot-disk-auto-delete",
                 "--metadata=enable-windows-ssh=TRUE", f"--tags={s.vm}",
                 "--image-family=windows-2022", "--image-project=windows-cloud"):  # fmt: skip
        assert flag in create, flag
    labels = next(a for a in create if a.startswith("--labels="))
    assert "lma=run" in labels and f"lma-run={s.run_id}" in labels and "lma-expires=" in labels
    meta = next(a for a in create if a.startswith("--metadata-from-file="))
    assert "ssh-keys=" in meta and "windows-startup-script-ps1=" in meta
    h.down(s)


def test_golden_family_is_used_when_configured(tmp_path: Path) -> None:
    h = host(tmp_path, golden_family="lma-winhost")
    s = h.up("x")
    create = next(c for c in gcloud_cmds(h) if c[1:4] == ["compute", "instances", "create"])
    assert "--image-family=lma-winhost" in create and f"--image-project={PROJECT}" in create
    h.down(s)


def test_per_run_key_and_ssh_options(tmp_path: Path) -> None:
    h = host(tmp_path)
    s = h.up("x")
    assert s.key is not None and s.key.is_file() and s.ip == "203.0.113.10"
    keys = (s.work / "ssh-keys.txt").read_text()
    assert keys.startswith("lma:ssh-ed25519 ")
    ssh = h.ssh(s, "echo hi")
    assert "BatchMode=yes" in ssh and "IdentitiesOnly=yes" in ssh and str(s.key) in ssh
    assert any(a.startswith("UserKnownHostsFile=") and str(s.work) in a for a in ssh)
    h.down(s)
    assert not s.key.exists() and not (s.work / "ssh-keys.txt").exists()


# ------------------------------------------------------------------ lifecycle
def test_up_then_down_deletes_vm_disk_and_rules(tmp_path: Path) -> None:
    h = host(tmp_path)
    s = h.up("x")
    assert h.down(s) == []
    tail = gcloud_cmds(h)[-2:]
    assert tail[0][1:5] == ["compute", "instances", "delete", s.vm]
    assert "--delete-disks=all" in tail[0]
    assert tail[1][1:4] == ["compute", "firewall-rules", "delete"] and set(s.firewall) <= set(
        tail[1]
    )


def test_failed_create_still_tears_down(tmp_path: Path) -> None:
    def fail_create(a: list[str]) -> Completed | None:
        if a[:4] == ["gcloud", "compute", "instances", "create"]:
            return Completed(a, 1, "", "QUOTA_EXCEEDED")
        return None

    h = host(tmp_path, fail_create)
    with pytest.raises(HostError, match="QUOTA_EXCEEDED"):
        h.up("x")
    names = [c[1:4] for c in gcloud_cmds(h)]
    assert ["compute", "instances", "delete"] in names
    assert ["compute", "firewall-rules", "delete"] in names
    assert not list(tmp_path.rglob("id_ed25519"))


def test_startup_failure_on_the_serial_port_tears_down(tmp_path: Path) -> None:
    def bad_boot(a: list[str]) -> Completed | None:
        if "get-serial-port-output" in a:
            return Completed(a, 0, "LMA-STARTUP-FAILED: access denied\n")
        return None

    h = host(tmp_path, bad_boot)
    with pytest.raises(HostError, match="access denied"):
        h.up("x")
    assert any(c[1:4] == ["compute", "instances", "delete"] for c in gcloud_cmds(h))


def test_host_session_deletes_on_error_and_keeps_the_error() -> None:
    fake = FakeHost()
    with pytest.raises(RuntimeError, match="boom"), host_session(fake, "x"):
        assert fake.alive
        raise RuntimeError("boom")
    assert fake.alive == set()
    assert [e[0] for e in fake.events] == ["up", "down"]


def test_host_session_reports_incomplete_teardown() -> None:
    fake = FakeHost(fail_at="down")
    with pytest.raises(HostError, match="teardown incomplete"), host_session(fake, "x"):
        pass


def test_failure_during_up_leaves_nothing_alive() -> None:
    fake = FakeHost(fail_at="up")
    with pytest.raises(HostError), host_session(fake, "x"):
        pass
    assert fake.alive == set()


def test_session_round_trip(tmp_path: Path) -> None:
    h = host(tmp_path)
    s = h.up("x")
    back = load_session(save_session(s))
    assert (back.vm, back.firewall, back.key, back.ip) == (s.vm, s.firewall, s.key, s.ip)
    h.down(back)


# ------------------------------------------------------------------ cleanup
def test_cleanup_deletes_expired_vms_and_orphaned_rules(tmp_path: Path) -> None:
    now = 1_800_000_000
    vms = [
        {"name": "lma-run-old", "zone": "projects/p/zones/us-east1-b",
         "labels": {"lma": "run", "lma-expires": str(now - 60)}},
        {"name": "lma-run-new", "zone": "projects/p/zones/europe-west4-b",
         "labels": {"lma": "run", "lma-expires": str(now + 600)}},
    ]  # fmt: skip
    rules = [{"name": "lma-run-old-ssh", "targetTags": ["lma-run-old"]},
             {"name": "lma-run-new-ssh", "targetTags": ["lma-run-new"]}]  # fmt: skip

    def listing(a: list[str]) -> Completed | None:
        if a[1:4] == ["compute", "instances", "list"]:
            return Completed(a, 0, json.dumps(vms))
        if a[1:4] == ["compute", "firewall-rules", "list"]:
            return Completed(a, 0, json.dumps(rules))
        return None

    h = host(tmp_path, listing)
    h.clock = lambda: float(now)
    rep = h.cleanup()
    assert rep.deleted_vms == ["lma-run-old"] and rep.kept_vms[0].startswith("lma-run-new")
    assert rep.deleted_firewall == ["lma-run-old-ssh"]
    dele = next(c for c in gcloud_cmds(h) if c[1:4] == ["compute", "instances", "delete"])
    assert "--zone=us-east1-b" in dele and f"--project={PROJECT}" in dele
    lst = next(c for c in gcloud_cmds(h) if c[1:4] == ["compute", "instances", "list"])
    assert "--filter=labels.lma:(run bake)" in lst
    every = host(tmp_path, listing)
    every.clock = lambda: float(now)
    assert sorted(every.cleanup(all_runs=True).deleted_vms) == ["lma-run-new", "lma-run-old"]


# ------------------------------------------------------------------ golden image
def test_bake_image_makes_image_and_deletes_builder(tmp_path: Path) -> None:
    h = host(tmp_path, golden_family="lma-winhost")
    image = h.bake_image()
    cmds = gcloud_cmds(h)
    img = next(c for c in cmds if c[1:4] == ["compute", "images", "create"])
    assert img[4] == image and "--family=lma-winhost" in img and "--labels=lma=golden" in img
    assert cmds[-2][1:4] == ["compute", "instances", "delete"]
    create = next(c for c in cmds if c[1:4] == ["compute", "instances", "create"])
    assert any("lma=bake" in a for a in create)
    assert not any("--rules=tcp:22" in c for c in cmds)  # the builder needs no SSH


def test_failed_bake_deletes_builder_and_makes_no_image(tmp_path: Path) -> None:
    def fail(a: list[str]) -> Completed | None:
        if "get-serial-port-output" in a:
            return Completed(a, 0, f"{BAKE_FAILED}: download refused\n")
        return None

    h = host(tmp_path, fail)
    with pytest.raises(HostError, match="download refused"):
        h.bake_image()
    cmds = gcloud_cmds(h)
    assert not any(c[1:4] == ["compute", "images", "create"] for c in cmds)
    assert any(c[1:4] == ["compute", "instances", "delete"] for c in cmds)


def test_bake_whose_script_ends_silently_fails_fast_and_deletes_builder(tmp_path: Path) -> None:
    """Measured 8 Dec: the startup script ended after a step with neither marker; the bake
    then waited for the timeout with the builder running. Now the agent's "finished" line
    without BAKE_DONE ends the wait at once and names the last step."""

    def silent(a: list[str]) -> Completed | None:
        if "get-serial-port-output" in a:
            return Completed(
                a, 0, "LMA-STEP: sqlserver\n[INFO]: Finished running startup scripts.\n"
            )
        return None

    h = host(tmp_path, silent)
    with pytest.raises(HostError, match=r"ended without LMA-BAKE-DONE \(last step: sqlserver\)"):
        h.bake_image()
    cmds = gcloud_cmds(h)
    assert sum("get-serial-port-output" in c for c in cmds) == 1  # no waiting
    assert not any(c[1:4] == ["compute", "images", "create"] for c in cmds)
    assert any(c[1:4] == ["compute", "instances", "delete"] for c in cmds)


def test_sigterm_during_bake_deletes_builder(tmp_path: Path) -> None:
    """Measured 8 Dec: SIGTERM killed a bake without teardown (the VM was left running)."""

    def term(a: list[str]) -> Completed | None:
        if "get-serial-port-output" in a:
            os.kill(os.getpid(), signal.SIGTERM)
        return None

    h = host(tmp_path, term)
    with pytest.raises(SystemExit, match="terminated"):
        h.bake_image()
    cmds = gcloud_cmds(h)
    assert any(c[1:4] == ["compute", "instances", "delete"] for c in cmds)
    assert any(c[1:4] == ["compute", "firewall-rules", "delete"] for c in cmds)
    assert signal.getsignal(signal.SIGTERM) is signal.SIG_DFL  # handler restored


# ------------------------------------------------------------------ cost
def test_cost_uses_only_verified_prices() -> None:
    assert vcpus("e2-standard-4") == 4 and vcpus("custom-4-8192") is None
    e = estimate("e2-standard-4", 64, 120, None)
    assert e.total_usd is None
    lic = next(x for x in e.lines if x["item"] == "Windows Server license")
    assert lic["usd"] == pytest.approx(4 * 0.046 * 2)
    e2 = estimate("e2-standard-4", 64, 60, 0.5)
    assert e2.total_usd == pytest.approx(0.5 + 0.184 + 64 * 0.000136986, abs=1e-4)


# ------------------------------------------------------------------ scripts
def test_scripts_are_safe_and_local_only() -> None:
    with pytest.raises(ValueError):
        win_path("../secrets")
    assert win_path("src/App") == "C:\\lma\\src\\src\\App" and win_path("") == "C:\\lma\\src"
    serve = serve_job("src/App", {"UseMockData": "true", "K": "it's"})
    assert f"-IPAddress 127.0.0.1 -Port {SITE_PORT}" in serve
    assert "Set-AppSetting $cfg 'UseMockData' 'true'" in serve and "'it''s'" in serve
    assert READY in startup_script(bootstrap=False)
    assert "fDenyTSConnections -Value 1" in startup_script(bootstrap=False)
    assert "vs_buildtools" in startup_script(bootstrap=True)
    t = scripts.tests_job({"Shop.Tests": ("Shop.Tests", "Shop.Tests")})
    assert "Shop.Tests.trx" in t and "404" in t


# ------------------------------------------------------------------ jobs on FakeHost
TRX = """<?xml version="1.0" encoding="utf-8"?>
<TestRun xmlns="http://microsoft.com/schemas/VisualStudio/TeamTest/2010"><Results>
<UnitTestResult testName="Adds" outcome="Passed" />
<UnitTestResult testName="Rounds" outcome="Passed" />
<UnitTestResult testName="Legacy_bug" outcome="Failed" />
</Results></TestRun>"""


BUILT = "C:\\lma\\src\\Shop.Core\\bin\\Shop.Core.dll\r\n"


def nunit_project(root: Path, name: str = "Shop.Tests", version: str = "2.6.4") -> None:
    (root / name).mkdir(parents=True, exist_ok=True)
    (root / name / "packages.config").write_text(
        f'<packages><package id="NUnit" version="{version}" targetFramework="net472" /></packages>'
    )


def fake_with_outputs(build_rc: str = "0", log: str = "", built: str = BUILT) -> FakeHost:
    return FakeHost(files={"C:\\lma\\out": {
        "restore.rc": "0", "build.rc": build_rc, "build.log": log, "build.outputs": built,
        "test-Shop.Tests.rc": "0", "trx/Shop.Tests.trx": TRX, "serve.status": "200"}})  # fmt: skip


def test_exit_code_zero_without_assemblies_is_not_a_build(tmp_path: Path) -> None:
    """Measured 8 Dec: MSBuild was not found, the exit code left over from NuGet was 0."""
    from lma.winhost.jobs import build

    fake = fake_with_outputs("0", built="")
    fake.work_root = tmp_path
    with host_session(fake, "b") as s:
        b = build(fake, s, tmp_path, "Shop.sln")
    assert not b.ok and "no assemblies" in b.why
    ok = fake_with_outputs("0")
    ok.work_root = tmp_path
    with host_session(ok, "b") as s:
        b = build(ok, s, tmp_path, "Shop.sln")
    assert b.ok and b.outputs == ["Shop.Core/bin/Shop.Core.dll"] and b.why == ""


def test_host_files_in_utf16_are_read(tmp_path: Path) -> None:
    from lma.winhost.jobs import _rc, _read

    (tmp_path / "build.log").write_bytes("a.cs(1,1): error CS1: x\r\n".encode("utf-16"))
    (tmp_path / "build.rc").write_bytes("1\r\n".encode("utf-16"))
    assert _read(tmp_path / "build.log").startswith("a.cs(1,1)") and _rc(tmp_path, "build") == 1


def test_build_job_never_reports_a_stale_exit_code() -> None:
    ps = build_job("Shop.sln")
    assert "if (-not $msbuild)" in ps and "$global:LASTEXITCODE = 127" in ps
    assert "*>" not in ps and "build.outputs" in ps


def test_build_plan_for_a_mixed_solution(tmp_path: Path) -> None:
    """eShop MVC shape: packages.config + PackageReference in one project, and an SDK-style
    project in the same solution."""
    from lma.winhost.jobs import build_plan

    (tmp_path / "Web").mkdir()
    (tmp_path / "Ported").mkdir()
    (tmp_path / "Lib").mkdir()
    ns = 'xmlns="http://schemas.microsoft.com/developer/msbuild/2003"'
    (tmp_path / "Web/Web.csproj").write_text(
        f'<Project ToolsVersion="15.0" {ns}><ItemGroup><PackageReference Include="Autofac">'
        "<Version>6.1.0</Version></PackageReference></ItemGroup></Project>"
    )
    (tmp_path / "Web/packages.config").write_text("<packages />")
    (tmp_path / "Lib/Lib.csproj").write_text(f'<Project ToolsVersion="15.0" {ns} />')
    (tmp_path / "Ported/Ported.csproj").write_text('<Project Sdk="Microsoft.NET.Sdk.Web" />')
    guid = "{FAE04EC0-301F-11D3-BF4B-00C04F79EFBC}"
    (tmp_path / "Shop.sln").write_text(
        "".join(
            f'Project("{guid}") = "{n}", "{n}\\{n}.csproj", '
            f'"{{0000000{i}-0000-0000-0000-000000000000}}"\nEndProject\n'
            for i, n in enumerate(("Web", "Lib", "Ported"))
        )
    )
    plan = build_plan(tmp_path, "Shop.sln")
    assert plan.skipped == ["Ported/Ported.csproj"]
    assert plan.targets == ["Web/Web.csproj", "Lib/Lib.csproj"]
    assert plan.package_restore == {"Web/Web.csproj": True}
    ps = build_job("Shop.sln", targets=plan.targets, package_restore=plan.package_restore)
    assert "/t:Restore /p:RestoreProjectStyle=PackageReference" in ps
    assert "'C:\\lma\\src\\Web\\Web.csproj', 'C:\\lma\\src\\Lib\\Lib.csproj'" in ps
    assert "Ported" not in ps
    # an all-legacy solution is built as the solution, with no extra restore
    plain = build_plan(tmp_path / "Lib", "missing.sln")
    assert plain.targets == [] and plain.package_restore == {}


def test_build_reads_results_locally(tmp_path: Path) -> None:
    from lma.winhost.jobs import build

    log = (
        "C:\\lma\\src\\Shop.Core\\Order.cs(3,5): error CS0246: missing type "
        "[C:\\lma\\src\\x.csproj]"
    )
    fake = fake_with_outputs("1", log)
    fake.work_root = tmp_path
    with host_session(fake, "b") as s:
        b = build(fake, s, tmp_path, "Shop.sln")
    assert not b.ok and b.build_rc == 1
    assert b.errors[0].file == "Shop.Core/Order.cs" and b.errors[0].code == "CS0246"
    assert fake.pushed == [(tmp_path, "C:\\lma\\src")] and fake.alive == set()


def test_legacy_tests_and_baseline_compare(tmp_path: Path) -> None:
    from lma.winhost.jobs import compare_baseline, run_legacy_tests

    fake = fake_with_outputs()
    fake.work_root = tmp_path
    nunit_project(tmp_path)
    lt = run_legacy_tests(fake, tmp_path, "Shop.sln", {"Shop.Tests": ("Shop.Tests", "Shop.Tests")})
    assert lt.adapters["Shop.Tests"].install == ("NUnitTestAdapter", "2.3.0")
    assert lt.summary("Shop.Tests") == {"ran": True, "host": "fake:windows", "total": 3,
                                        "passed": 2, "failed": 1, "not_run": 0}  # fmt: skip
    same = [TestCaseResult("Adds", "Passed"), TestCaseResult("Rounds", "Passed")]
    assert compare_baseline(lt.runs["Shop.Tests"], same)["ok"] is True
    # negative control: a test that passed on .NET Framework fails / disappears
    broken = compare_baseline(lt.runs["Shop.Tests"], [TestCaseResult("Adds", "Failed")])
    assert broken["ok"] is False
    assert broken["now_failing"] == ["Adds"] and broken["missing"] == ["Rounds"]
    assert compare_baseline([], same)["ok"] is False  # nothing proven on legacy


def test_legacy_tests_when_build_fails(tmp_path: Path) -> None:
    from lma.winhost.jobs import run_legacy_tests

    fake = fake_with_outputs("1")
    fake.work_root = tmp_path
    lt = run_legacy_tests(fake, tmp_path, "Shop.sln", {"T": ("T", "T")})
    assert not lt.ran and "did not build" in lt.missing["T"]
    assert ("run", "tests") not in fake.events and fake.alive == set()


def test_adapter_is_read_from_the_project(tmp_path: Path) -> None:
    from lma.winhost.testadapters import adapter_for

    def project(name: str, body: str = "", config: str = "") -> str:
        (tmp_path / name).mkdir()
        (tmp_path / name / f"{name}.csproj").write_text(f"<Project>{body}</Project>")
        if config:
            (tmp_path / name / "packages.config").write_text(f"<packages>{config}</packages>")
        return name

    hint = '<Reference Include="nunit.framework"><HintPath>..\\packages\\NUnit.3.12.0\\lib\\x.dll'
    assert adapter_for(tmp_path, project("N3", hint)).install == ("NUnit3TestAdapter", "3.17.0")
    ref = '<PackageReference Include="NUnit"><Version>4.1.0</Version></PackageReference>'
    assert adapter_for(tmp_path, project("N4", ref)).install == ("NUnit3TestAdapter", "4.6.0")
    both = (
        '<package id="xunit" version="2.4.1" />'
        '<package id="xunit.runner.visualstudio" version="2.4.1" />'
    )
    own = adapter_for(tmp_path, project("Own", config=both))
    assert own.install == ("xunit.runner.visualstudio", "2.4.1") and own.framework == "xunit"
    x = adapter_for(tmp_path, project("X", config='<package id="xunit" version="2.4.1" />'))
    assert x.install == ("xunit.runner.visualstudio", "2.4.3")
    mref = '<PackageReference Include="MSTest.TestFramework" Version="2.2.10" />'
    ms = adapter_for(tmp_path, project("Ms", mref))
    assert ms.install == ("MSTest.TestAdapter", "2.2.10")
    v1 = (
        '<Reference Include="Microsoft.VisualStudio.QualityTools.UnitTestFramework, '
        'Version=10.0.0.0" />'
    )
    assert adapter_for(tmp_path, project("V1", v1)).runnable
    # nothing is guessed: no version, or no known framework -> not run, with the reason
    bare = adapter_for(tmp_path, project("Bare", '<Reference Include="nunit.framework" />'))
    assert not bare.runnable and "version not readable" in bare.note
    none = adapter_for(tmp_path, project("None", '<Reference Include="System" />'))
    assert not none.runnable and "not recognised" in none.note


def test_adapter_goes_into_the_tests_job() -> None:
    t = scripts.tests_job({"T": ("T", "T")}, {"T": ("NUnitTestAdapter", "2.3.0")})
    assert "install 'NUnitTestAdapter' -Version '2.3.0' -OutputDirectory 'C:\\lma\\adapters'" in t
    assert "@adapterArgs" in t and "/TestAdapterPath:" in t and "126" in t
    assert "nuget.exe install" not in scripts.tests_job({"T": ("T", "T")})
    with pytest.raises(ValueError):
        scripts.tests_job({"T": ("T", "T")}, {"T": ("x'; rm", "1")})


def test_legacy_tests_without_a_known_framework_are_not_run(tmp_path: Path) -> None:
    from lma.winhost.jobs import run_legacy_tests

    fake = fake_with_outputs()
    fake.work_root = tmp_path
    lt = run_legacy_tests(fake, tmp_path, "Shop.sln", {"Shop.Tests": ("Shop.Tests", "Shop.Tests")})
    assert not lt.ran and "not recognised" in lt.missing["Shop.Tests"]
    assert ("run", "tests") not in fake.events and fake.alive == set()


def test_empty_trx_is_not_a_test_run(tmp_path: Path) -> None:
    from lma.winhost.jobs import run_legacy_tests

    fake = fake_with_outputs()
    empty = TRX.split("<UnitTestResult")[0] + "</Results></TestRun>"
    fake.files["C:\\lma\\out"]["trx/Shop.Tests.trx"] = empty
    fake.work_root = tmp_path
    nunit_project(tmp_path)
    lt = run_legacy_tests(fake, tmp_path, "Shop.sln", {"Shop.Tests": ("Shop.Tests", "Shop.Tests")})
    assert not lt.ran and "found no tests" in lt.missing["Shop.Tests"]


def test_baseline_matches_by_class_when_both_runs_give_it(tmp_path: Path) -> None:
    from lma.migrate.sandbox import parse_trx
    from lma.winhost.jobs import compare_baseline

    ns = "http://microsoft.com/schemas/VisualStudio/TeamTest/2010"
    trx = tmp_path / "a.trx"
    trx.write_text(
        f'<TestRun xmlns="{ns}"><Results>'
        '<UnitTestResult testId="1" testName="Works" outcome="Passed" />'
        '<UnitTestResult testId="2" testName="Works" outcome="Passed" /></Results><TestDefinitions>'
        '<UnitTest id="1"><TestMethod className="Shop.A, Shop.Tests, Version=1.0.0.0" '
        'name="Works" /></UnitTest>'
        '<UnitTest id="2"><TestMethod className="Shop.B" name="Works" /></UnitTest>'
        "</TestDefinitions></TestRun>"
    )
    legacy = parse_trx(trx)
    assert [c.qualified for c in legacy] == ["Shop.A.Works", "Shop.B.Works"]
    # negative control: the same test name passes in one class and fails in the other
    now = [TestCaseResult("Works", "Passed", "", "Shop.A"),
           TestCaseResult("Works", "Failed", "", "Shop.B")]  # fmt: skip
    cmp = compare_baseline(legacy, now)
    assert cmp["ok"] is False and cmp["now_failing"] == ["Shop.B.Works"]
    assert cmp["matched_by"] == "class and test name"
    plain = compare_baseline(legacy, [TestCaseResult("Works", "Passed")])
    assert plain["matched_by"] == "test name"


def test_mode_a_rung2_uses_the_legacy_baseline(tmp_path: Path) -> None:
    from lma.migrate.loop import NO_BASELINE, _tests_ev, baseline_for
    from lma.winhost.jobs import run_legacy_tests

    step = StepResult("test", True, 0, 1.0)
    both = [TestCaseResult("Adds", "Passed"), TestCaseResult("Rounds", "Passed")]
    run = TestRun(step, True, 2, 2, 0, 0, both)
    assert baseline_for(None, "Shop.Tests", run) is None
    assert _tests_ev(run, ["x"])["baseline"] == NO_BASELINE
    fake = fake_with_outputs()
    fake.work_root = tmp_path
    nunit_project(tmp_path)
    lt = run_legacy_tests(fake, tmp_path, "S.sln", {"Shop.Tests": ("Shop.Tests", "Shop.Tests")})
    ok = baseline_for(lt, "Shop.Tests", run)
    assert ok is not None and ok["ok"] is True and "2/2" in ok["note"]
    lost = TestRun(step, True, 1, 1, 0, 0, [TestCaseResult("Adds", "Passed")])
    bad = baseline_for(lt, "Shop.Tests", lost)
    assert bad is not None and bad["ok"] is False and "missing 1" in bad["note"]
    other = baseline_for(lt, "Other.Tests", run)
    assert other is not None and other["ok"] is None


# ------------------------------------------------------------------ F2 rung 6
def capture(text: str) -> dict[str, Any]:
    return {"text": [text], "forms": [], "links": [], "shot_diff": {"ratio": 0.0}}


def test_f2_rung6_compares_legacy_and_new(tmp_path: Path) -> None:
    from lma.uiport.parity import LegacyUi, run_rung6
    from lma.uiport.render import RenderResult

    def make(legacy_text: str) -> tuple[LegacyUi, FakeHost]:
        fake = fake_with_outputs()
        fake.work_root = tmp_path

        def browse(app: str, work: Path, base: str, cases: list[dict[str, Any]],
                   baseline: Path | None) -> list[dict[str, Any]]:  # fmt: skip
            assert base == "http://127.0.0.1:5080"
            text = "Catalog" if app == "new-app" else legacy_text
            return [{"id": c["id"], **capture(text)} for c in cases]

        ui = LegacyUi(fake, tmp_path, "eShop.sln", "src/eShop", {"UseMockData": "true"},
                      browse=browse, forwarder=lambda p, t: "fwd",
                      remove=lambda n: None)  # fmt: skip
        return ui, fake

    def render_new(cb: Any) -> RenderResult:
        cb("new-app", 5080)
        return RenderResult(True, started=True)

    ui, fake = make("Catalog")
    out = run_rung6(ui, render_new, ["/", "/Catalog/Details/1", "/"], tmp_path / "p")
    assert out["ran"] and out["ok"] and "2/2 screens identical" in out["detail"]
    assert "Set-AppSetting $cfg 'UseMockData' 'true'" in fake.scripts["serve"]
    assert fake.tunnels[0].closed and fake.alive == set()
    # negative control: the legacy page shows something else
    ui2, _ = make("Catalogue")
    bad = run_rung6(ui2, render_new, ["/"], tmp_path / "q")
    assert bad["ran"] and not bad["ok"] and "0/1" in bad["detail"]
    # the host failing is "not run", never a pass
    ui3, fake3 = make("Catalog")
    fake3.fail_at = "tunnel"
    nr = run_rung6(ui3, render_new, ["/"], tmp_path / "r")
    assert nr == {"ran": False, "reason": "Windows host: fake failure at tunnel"}
    assert fake3.alive == set()


def test_f2_without_host_keeps_the_old_reason() -> None:
    from lma.uiport.run import RUNG6_REASON, UiPorter

    me = SimpleNamespace(legacy_ui=None, log=lambda *_a: None)
    out = UiPorter._rung6(me, SimpleNamespace(), lambda _cb: None, Path("."))  # type: ignore[arg-type]
    assert out == {"ran": False, "reason": RUNG6_REASON}


# ------------------------------------------------------------------ B2 (.NET Framework)
WEB_CSPROJ = """<Project ToolsVersion="15.0"><PropertyGroup>
<ProjectTypeGuids>{349c5851-65df-11da-9384-00065b846f21};{fae04ec0-301f-11d3-bf4b-00c04f79efbc}</ProjectTypeGuids>
<TargetFrameworkVersion>v4.7.2</TargetFrameworkVersion></PropertyGroup></Project>"""


def netfx_tree(root: Path) -> None:
    (root / "src" / "Web" / "Controllers").mkdir(parents=True)
    (root / "src" / "Web" / "Web.csproj").write_text(WEB_CSPROJ)
    (root / "src" / "Web" / "Controllers" / "PriceController.cs").write_text("class C {}")
    (root / "App.sln").write_text('Project("{FAE}") = "Web", "src\\Web\\Web.csproj", "{1}"\n')


def test_b2_netfx_gates_and_runtime(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from lma.modeb.sources.dotnet import NETFX_DB, DotnetSource
    from lma.modeb.sources.netfx_runtime import NetfxRuntime, netfx_web_project, solution_for

    netfx_tree(tmp_path)
    csproj = netfx_web_project(tmp_path, "src/Web/Controllers/PriceController.cs")
    assert csproj == tmp_path / "src" / "Web" / "Web.csproj"
    assert solution_for(tmp_path, csproj) == "App.sln"
    src = DotnetSource.__new__(DotnetSource)
    spec = SimpleNamespace(script="src/Web/Controllers/PriceController.cs", stubs=[])
    fake = FakeHost(work_root=tmp_path)
    gate, rt = src._netfx(tmp_path, [spec], {"postgresql": False}, fake, {})  # type: ignore[list-item]
    assert gate.startswith(NETFX_DB) and "postgresql" in gate and rt is None
    rep: dict[str, Any] = {}
    gate, rt = src._netfx(tmp_path, [spec], {"sqlserver": False}, fake, rep)  # type: ignore[list-item]
    assert gate == "" and rt is not None and rt.database  # SQL Server: served against the VM's
    assert rep["database_on_host"] == "sqlserver"
    gate, rt = src._netfx(tmp_path, [spec], {}, fake, {})  # type: ignore[list-item]
    assert gate == "" and isinstance(rt, NetfxRuntime) and rt.project_dir == "src/Web"
    # the runtime serves once for all endpoints and deletes the VM on close()
    started: list[tuple[int, int]] = []

    def fwd(port: int, tunnel: int, *, name: str, more: Any = None) -> str:
        assert more is None  # no database: only the app's port
        started.append((port, tunnel))
        return name

    monkeypatch.setattr("lma.modeb.sources.netfx_runtime.start_forwarder", fwd)
    fake.files = fake_with_outputs().files
    stack = SimpleNamespace(_name=lambda role: f"lma-mb-{role}-t", containers=[])
    assert rt is not None
    rt.start(stack, spec, tmp_path / "w1")  # type: ignore[arg-type]
    rt.start(stack, spec, tmp_path / "w2")  # type: ignore[arg-type]
    assert [e[0] for e in fake.events].count("up") == 1 and started == [(8001, 18081)] * 2
    assert fake.alive
    rt.close()
    assert fake.alive == set()


def test_b2_netfx_without_host_is_gated_as_before() -> None:
    from lma.modeb.run import ModeBConfig
    from lma.modeb.sources.dotnet import WINDOWS

    assert ModeBConfig().windows_host is None
    assert WINDOWS.startswith("gated: .NET Framework")


# ------------------------------------------------------------------ environment resolver
def test_env_resolver_labels_netfx_by_host() -> None:
    from lma.envresolver.resolve import resolve_repo
    from lma.ingest.manifest import RepoSpec

    root = Path(__file__).parents[1] / "fixtures" / "dotnet" / "legacy-solution"
    spec = RepoSpec.model_validate({"name": "shop", "language": "dotnet",
                                    "source": {"type": "local", "path": "."}})  # fmt: skip
    before = resolve_repo(spec, root)
    assert (before.rung, before.label) == (4, "client only")
    after = resolve_repo(spec, root, windows_host="gcp:p/z e2-standard-4")
    assert (after.rung, after.label) == (1, "fully runs") and "Windows host" in after.notes[0]


# ------------------------------------------------------------------ CLI dry run
def test_cli_dry_run_prints_lifecycle_and_runs_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from typer.testing import CliRunner

    import lma.cli_winhost as cw
    from lma.cli import app
    from lma.winhost import runner as rmod

    for k in ("LMA_WINHOST_PROVIDER", "LMA_GCP_PROJECT"):
        monkeypatch.setenv(k, "")
    monkeypatch.setattr(cw, "get_settings", lambda: Settings(_env_file=None))  # type: ignore[call-arg]
    monkeypatch.setattr(cw, "WORK_ROOT", tmp_path)

    def boom(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("a dry run must not execute anything")

    monkeypatch.setattr(rmod.subprocess, "run", boom)
    monkeypatch.setattr(rmod.subprocess, "Popen", boom)
    fixture = Path(__file__).parents[1] / "fixtures" / "dotnet" / "legacy-solution"
    res = CliRunner().invoke(app, ["winhost", "run", "build", "--source", str(fixture),
                                   "--solution", "Shop.sln", "--dry-run"],
                             env={"COLUMNS": "400"})  # fmt: skip
    assert res.exit_code == 0, res.output
    lines = [ln for ln in res.output.splitlines() if ln.startswith("$ gcloud")]
    assert lines and all(f"--project={cw.PLACEHOLDER_PROJECT}" in ln for ln in lines)
    assert "instances delete" in lines[-2] and "firewall-rules delete" in lines[-1]
    assert "simulated" in res.output
    real = CliRunner().invoke(app, ["winhost", "up"])
    assert real.exit_code == 2 and "no usable Windows host" in real.output


def test_remote_result_ok() -> None:
    assert RemoteResult("x", 0).ok and not RemoteResult("x", 1).ok


# ------------------------------------------------------------------ SQL Server on the host
def test_image_installs_sql_server_2019_express_and_records_it() -> None:
    t = scripts.install_tools()
    assert "linkid=866658" in t and "/FEATURES=SQLEngine /INSTANCENAME=MSSQLSERVER" in t
    assert 'SQLSYSADMINACCOUNTS="BUILTIN\\Administrators"' in t
    assert t.index("Step 'sqlserver'") < t.index("Step 'manifest'")
    assert "sqlserver = $lmaSql" in t and "localdb" not in t.lower()
    assert "Remove-Item -Recurse -Force C:\\lma\\tools\\sql" in t  # setup media not kept


def test_serve_with_database_rewrites_the_copy_and_grants_the_pool() -> None:
    plain = serve_job("src/App", {})
    assert "connectionStrings" not in plain and "CREATE LOGIN" not in plain
    s = serve_job("src/App", {}, database=True)
    # the rewrite happens on the copy, before it is saved; the grant after the pool exists
    assert s.index("Copy-Item") < s.index("Rewrite-Sql $a.connectionString") < s.index("$cfg.Save(")
    assert s.index("New-WebAppPool") < s.index("CREATE LOGIN [$login] FROM WINDOWS")
    assert "$n['Data Source'] = 'localhost'" in s and "$n['Integrated Security'] = 'True'" in s
    assert "System.Data.EntityClient" in s  # EDMX strings: the inner string is rewritten
    # no credential key is carried over, and only names are written out
    assert "Password" not in s and "User ID" not in s
    assert "@{ databases = $dbs; notes = $dbNotes }" in s


def test_db_snapshot_job_refuses_unsafe_names() -> None:
    job = scripts.db_snapshot_job(["Shop.CatalogDb", "orders-2"], "before")
    assert "@('Shop.CatalogDb', 'orders-2')" in job and "before.snapshot.json" in job
    assert "CHECKSUM_AGG(BINARY_CHECKSUM(*))" in job and "is_ms_shipped = 0" in job
    for bad in ("x]; DROP DATABASE y;--", "a'b", "a b", ""):
        with pytest.raises(ValueError, match="unsafe"):
            scripts.db_snapshot_job([bad])
    with pytest.raises(ValueError, match="unsafe"):
        scripts.db_snapshot_job(["ok"], "../x")


def test_served_app_reports_databases_and_snapshots(tmp_path: Path) -> None:
    from lma.winhost.jobs import changed_tables, served_legacy_app

    snap = {"ShopDb": {"exists": True, "tables": {"dbo.Items": {"rows": 12, "checksum": 5}}}}
    fake = fake_with_outputs()
    fake.work_root = tmp_path
    fake.files["C:\\lma\\out"] |= {
        "serve.databases": json.dumps({"databases": {"ShopContext": "ShopDb"},
                                       "notes": ["Cache: provider X left as is"]}),
        "db.snapshot.json": json.dumps(snap),
    }  # fmt: skip
    with served_legacy_app(fake, tmp_path, "Shop.sln", "Shop.Web", {}, 18080,
                           database=True) as app:  # fmt: skip
        assert app.databases == {"ShopContext": "ShopDb"} and len(app.db_notes) == 1
        assert app.db_snapshot() == snap
    assert "Rewrite-Sql" in fake.scripts["serve"] and "'ShopDb'" in fake.scripts["snapshot-db"]
    # F2 capture with a database: a snapshot on each side of the page views
    from lma.uiport.parity import LegacyUi

    fake.files["C:\\lma\\out"] |= {"before.snapshot.json": json.dumps(snap),
                                    "after.snapshot.json": json.dumps(snap)}  # fmt: skip
    ui = LegacyUi(fake, tmp_path, "Shop.sln", "Shop.Web", database=True,
                  browse=lambda *a: [{"id": "home", "status": 200}],
                  forwarder=lambda a, b: "fwd", remove=lambda n: None)  # fmt: skip
    assert ui.capture([{"id": "home"}], tmp_path / "cap") == [{"id": "home", "status": 200}]
    assert ui.db["databases"] == {"ShopContext": "ShopDb"} and ui.db["changed_by_capture"] == {}
    assert ui.db["before_capture"] == ui.db["after_capture"] == snap
    assert fake.alive == set()
    # without the option nothing about databases runs or is reported
    fake2 = fake_with_outputs()
    fake2.work_root = tmp_path
    with served_legacy_app(fake2, tmp_path, "Shop.sln", "Shop.Web", {}, 18080) as app2:
        assert app2.databases == {} and app2.db_snapshot() == {}
    assert "Rewrite-Sql" not in fake2.scripts["serve"] and "snapshot-db" not in fake2.scripts
    # snapshot diff: changed, added and removed tables are all reported
    tables = {"dbo.Items": {"rows": 13, "checksum": 9}, "dbo.Audit": {"rows": 1, "checksum": 1}}
    after = {"ShopDb": {"exists": True, "tables": tables}}
    assert changed_tables(snap, snap) == {}
    assert changed_tables(snap, after) == {"ShopDb": ["dbo.Audit", "dbo.Items"]}
    assert changed_tables(after, {}) == {"ShopDb": ["dbo.Audit", "dbo.Items"]}


def test_snapshot_failure_is_an_error_not_an_empty_result(tmp_path: Path) -> None:
    from lma.winhost.jobs import db_snapshot

    failed = RemoteResult("snapshot-db", 1, "", "Login failed")
    fake = FakeHost(work_root=tmp_path, results={"snapshot-db": failed})
    with host_session(fake, "s") as s, pytest.raises(HostError, match="Login failed"):
        db_snapshot(fake, s, ["ShopDb"])


def test_solution_without_configurations_is_built_project_by_project() -> None:
    from lma.winhost.jobs import build_plan

    # MSBuild exits 0 and builds nothing from such a solution (measured 9 Dec 2026)
    plan = build_plan(Path("tests/fixtures/dotnet/migrate-solution"), "Shop.sln")
    assert plan.no_configurations and "Shop.Core.Tests/Shop.Core.Tests.csproj" in plan.targets
    assert len(plan.targets) == 5


def test_baseline_matches_parameterised_cases_across_framework_versions() -> None:
    from lma.winhost.jobs import compare_baseline

    def case(name: str, outcome: str = "Passed") -> TestCaseResult:
        return TestCaseResult(name, outcome, "", "Shop.PriceTests")

    # names as recorded live: NUnit 2.6.4 on .NET Framework, NUnit 3.14 on .NET 10
    legacy = [case("Rounds(2.344m,2.34m)"), case("Rounds(2.345m,2.35m)"), case("Plain")]
    ported = [case("Rounds(2.344d,2.34d)"), case("Rounds(2.345d,2.35d)"), case("Plain")]
    cmp = compare_baseline(legacy, ported)
    assert cmp["ok"] is True and cmp["matched_without_numeric_suffix"] == 2
    # negative controls: one case now fails; one case is gone
    ported[0] = case("Rounds(2.344d,2.34d)", "Failed")
    bad = compare_baseline(legacy, ported)
    assert bad["ok"] is False and bad["now_failing"] == ["Shop.PriceTests.Rounds(2.344m,2.34m)"]
    gone = compare_baseline(legacy, [case("Rounds(2.345d,2.35d)"), case("Plain")])
    assert gone["ok"] is False and gone["missing"] == ["Shop.PriceTests.Rounds(2.344m,2.34m)"]
    # other argument text: matched per method only with the same number of cases
    other = [case('Parses("a")'), case('Parses("b")')]
    same = compare_baseline(other, [case("Parses(a)"), case("Parses(b)")])
    assert same["ok"] is True and same["matched_by_method_and_case_count"] == 2
    fewer = compare_baseline(other, [case("Parses(a)")])
    assert fewer["ok"] is False and len(fewer["missing"]) == 2
    one_fails = compare_baseline(other, [case("Parses(a)"), case("Parses(b)", "Failed")])
    assert one_fails["ok"] is False and len(one_fails["now_failing"]) == 2
