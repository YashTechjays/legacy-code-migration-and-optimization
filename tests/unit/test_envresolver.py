"""Environment resolver: runtime detection, catalogue choice, fallback-ladder rung, label."""

from __future__ import annotations

from pathlib import Path

from lma.envresolver.detect import detect_dotnet, detect_php
from lma.envresolver.resolve import pick_php, resolve_repo
from lma.ingest.manifest import load_manifest

ROOT = Path(__file__).parents[2]


def _w(root: Path, rel: str, text: str) -> None:
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    (root / rel).write_text(text)


def test_php_version_bounds_from_both_sides(tmp_path: Path) -> None:
    _w(tmp_path, "a.php", "<?php $r = mysql_query('x');")
    _w(tmp_path, "b.php", "<?php $x = $y ?? 1;")  # needs 7.0: contradicts mysql_*
    p = detect_php("r", tmp_path)
    assert (p.min_version, p.max_version) == ("7.0", "7.0")
    v, exact = pick_php(p)
    assert not exact and v is not None  # nearest version, flagged for a repair loop


def test_php_legacy_era_picks_the_oldest_runtime_in_range(tmp_path: Path) -> None:
    _w(tmp_path, "a.php", "<?php $pdo = new PDO('mysql:host=db;dbname=x', 'u', getenv('DB_PASS'));")
    p = detect_php("r", tmp_path)
    assert p.extensions == ["pdo_mysql"] and p.env_vars == ["DB_PASS"]
    assert pick_php(p) == ("5.6", True)
    _w(tmp_path, "c.php", "<?php $f = fn($x) => $x?->y;")
    assert pick_php(detect_php("r", tmp_path)) == ("8.3", True)


def test_demo_targets_need_stand_ins() -> None:
    m = load_manifest(ROOT / "demo-targets/manifest.yaml")
    by = {s.name: resolve_repo(s, m.repo_root(s)) for s in m.repos}
    shop = by["shop-web"]
    assert shop.image == "lma-php:5.6" and shop.label == "runs with stand-ins"
    kinds = {e["kind"] for e in shop.profile["externals"]}
    assert {"database", "http", "mail"} <= kinds
    assert any(e["path"] == "checkout.php" and e["line"] == 12 for e in shop.profile["evidence"])
    assert by["reports"].profile["max_version"] == "7.0"


def test_dotnet_framework_is_client_only() -> None:
    m = load_manifest(ROOT / "tests/fixtures/dotnet/migrate-solution.manifest.yaml")
    r = resolve_repo(m.repos[0], m.repo_root(m.repos[0]))
    assert r.label == "client only" and r.rung == 4
    assert r.profile["versions_seen"] == ["4.7.2"]


def test_dotnet_core_detected(tmp_path: Path) -> None:
    _w(
        tmp_path,
        "A/A.csproj",
        '<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup>'
        "<TargetFramework>netcoreapp3.1</TargetFramework></PropertyGroup></Project>",
    )
    p = detect_dotnet("r", tmp_path)
    assert p.runtime == "netcore" and p.versions_seen == ["netcoreapp3.1"]
