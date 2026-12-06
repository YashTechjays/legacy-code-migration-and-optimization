""".NET SDK analyzer guard (D25): obsolete and Windows-only API warnings, and suppressions."""

from __future__ import annotations

from pathlib import Path

from lma.migrate.sandbox import Diagnostic
from lma.paths.b1_dotnet10.upgrade import package_map
from lma.verification.guards import analyzer_hits, policy_hits


def _w(file: str, code: str) -> Diagnostic:
    return Diagnostic(file, 12, 5, "warning", code, "msg")


def test_obsolete_and_windows_only_warnings_in_the_unit_fire() -> None:
    rules = package_map()["analyzer_warnings"]
    warnings = [
        _w("src/Shop.Core/Store.cs", "SYSLIB0011"),
        _w("src/Shop.Core/Reg.cs", "CA1416"),
        _w("src/Shop.Data/Db.cs", "SYSLIB0014"),  # another unit's folder: not this unit
        _w("src/Shop.Core/Store.cs", "CS0168"),  # ordinary warning: ignored
    ]
    hits = analyzer_hits(rules, warnings, "src/Shop.Core")
    assert len(hits) == 2
    audit = analyzer_hits(rules, [_w("src/Shop.Data/Shop.Data.csproj", "NU1903")], "src/Shop.Data")
    assert audit and audit[0].startswith("vulnerable-package")
    assert hits[0].startswith("obsolete-api (1 warning(s), e.g. src/Shop.Core/Store.cs:12")
    assert hits[1].startswith("windows-only-api")
    assert analyzer_hits(rules, warnings, "src/Shop.Web") == []
    assert len(analyzer_hits(rules, warnings, "")) == 2  # whole repo: SYSLIB rules merge


def test_switching_the_warnings_off_is_a_policy_hit(tmp_path: Path) -> None:
    legacy, new = tmp_path / "legacy", tmp_path / "new"
    for root in (legacy, new):
        (root / "P").mkdir(parents=True)
    (legacy / "P/A.cs").write_text("class A {}\n")
    (new / "P/A.cs").write_text("#pragma warning disable SYSLIB0011\nclass A {}\n")
    (legacy / "P/P.csproj").write_text("<Project/>")
    (new / "P/P.csproj").write_text(
        "<Project><PropertyGroup><NoWarn>$(NoWarn);CA1416</NoWarn></PropertyGroup></Project>"
    )
    hits = policy_hits(package_map()["policy"], legacy, new, ["P/A.cs"], "P/P.csproj")
    ids = {h.split(" ")[0] for h in hits}
    assert {"analyzer-suppressed", "analyzer-pragma"} <= ids
    (new / "P/A.cs").write_text("class A {}\n")
    (new / "P/P.csproj").write_text("<Project/>")
    assert policy_hits(package_map()["policy"], legacy, new, ["P/A.cs"], "P/P.csproj") == []


def test_approved_wcf_server_gets_corewcf_targets() -> None:
    from lma.adapters.dotnet.projects import ProjectInfo
    from lma.paths.b1_dotnet10.upgrade import UpgradeResult, map_packages

    p = ProjectInfo("Svc", "Svc/Svc.csproj", project_type="wcf-service")
    plain = UpgradeResult("Svc")
    map_packages(p, plain, False, {})
    assert "CoreWCF.Http" not in plain.packages  # not approved: nothing added
    res = UpgradeResult("Svc")
    map_packages(p, res, False, {}, approved=["wcf-server"])
    assert res.packages["CoreWCF.Primitives"] == res.packages["CoreWCF.Http"] == "1.9.2"
    assert any("approved by a person" in n and "UseServiceModel" in n for n in res.notes)
