"""What the first real-repo run (osCommerce 2.3.4) needed: constant-built SQL, table helpers,
constant chains in includes, prose vs SQL, external hosts, and the git connector."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from lma.adapters.sql import looks_like_sql
from lma.graph.build import build_project
from lma.graph.linker import is_internal_host
from lma.ingest.git import GitError, clone_dir, fetch_repos
from lma.ingest.manifest import GitSource, load_manifest
from lma.ir import EdgeKind, IRGraph

TABLES = """<?php
define('DIR_WS_INCLUDES', 'includes/');
define('DIR_WS_CLASSES', DIR_WS_INCLUDES . 'classes/');
define('TABLE_ORDERS', 'orders');
define('TABLE_PRODUCTS', 'products');
define('TEXT_DELETE', 'Delete products from this manufacturer?');
"""
CHECKOUT = """<?php
require('includes/config.php');
require(DIR_WS_CLASSES . 'order.php');
require(DIR_FS_CATALOG . 'includes/classes/cart.php');
$q = tep_db_query("select p.products_id from " . TABLE_PRODUCTS . " p where p.status = 1");
tep_db_perform(TABLE_ORDERS, $sql_data_array);
$ch = curl_init('http://www.example-vendor.com/api/rates.php');
"""
SCHEMA = "CREATE TABLE orders (id INT);\nCREATE TABLE products (products_id INT);\n"


def _write(root: Path, files: dict[str, str]) -> None:
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)


@pytest.fixture
def shop(tmp_path: Path) -> IRGraph:
    _write(tmp_path, {
        "shop/includes/config.php": TABLES,
        "shop/includes/classes/order.php": "<?php class order {}\n",
        "shop/includes/classes/cart.php": "<?php class cart {}\n",
        "shop/checkout.php": CHECKOUT,
        "shop/admin/orders.php": "<?php tep_db_query('delete from orders');\n",
        "schema.sql": SCHEMA,
        "manifest.yaml": (
            "project: shop\nrepos:\n"
            "  - {name: shop, source: {type: local, path: shop}, exclude: [admin]}\n"
            "databases:\n  - {name: default, schema_files: [schema.sql]}\n"
            "table_helpers: {tep_db_perform: W}\n"
        ),
    })  # fmt: skip
    g, _ = build_project(load_manifest(tmp_path / "manifest.yaml"))
    return g


def _edges(g: IRGraph, kind: EdgeKind) -> set[tuple[str, str]]:
    return {(e.src, e.dst) for e in g.edges_of(kind)}


def test_sql_with_table_constants_resolves_after_parsing(shop: IRGraph) -> None:
    main = "Function:shop:checkout.php#main"
    assert (main, "DbTable:default:products") in _edges(shop, EdgeKind.READS)


def test_table_helper_from_manifest_is_a_write(shop: IRGraph) -> None:
    (edge,) = [e for e in shop.edges_of(EdgeKind.WRITES) if e.dst == "DbTable:default:orders"]
    assert edge.props["via"] == "tep_db_perform"
    assert edge.evidence is not None and edge.evidence.line_start == 6


def test_constant_chains_and_runtime_base_dir_in_includes(shop: IRGraph) -> None:
    inc = {(e.dst, e.confidence.value) for e in shop.edges_of(EdgeKind.INCLUDES)}
    assert ("File:shop:includes/classes/order.php", "static") in inc  # DIR_WS_INCLUDES chain
    assert ("File:shop:includes/classes/cart.php", "dynamic/low") in inc  # DIR_FS_* suffix


def test_ui_text_is_not_sql(shop: IRGraph) -> None:
    assert "DbTable:default:this" not in shop.nodes
    assert not looks_like_sql("Select a file from the list")
    assert looks_like_sql("select * from t") and looks_like_sql("DELETE FROM t")


def test_excluded_folder_is_not_part_of_the_repo(shop: IRGraph) -> None:
    assert not any("admin/orders.php" in uid for uid in shop.nodes)


def test_public_host_is_external_not_linked(shop: IRGraph) -> None:
    assert not shop.edges_of(EdgeKind.CALLS_HTTP)
    unresolved = shop.edges_of(EdgeKind.UNRESOLVED)
    (u,) = [e for e in unresolved if e.props.get("target_kind") == "Endpoint"]
    assert u.props["reason"] == "external host www.example-vendor.com"
    assert is_internal_host("billing.internal") and is_internal_host("10.0.0.5")
    assert is_internal_host("api") and not is_internal_host("www.oscommerce.com")


# ---- git connector ---------------------------------------------------------------------------
def _git(*args: str, cwd: Path) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)  # noqa: S603,S607


@pytest.fixture
def origin(tmp_path: Path) -> Path:
    src = tmp_path / "origin"
    _write(src, {"app/index.php": "<?php echo 1;\n", "app/admin/x.php": "<?php echo 2;\n"})
    _git("init", "-q", cwd=src)
    _git("add", ".", cwd=src)
    _git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "init", cwd=src)
    _git("tag", "v1", cwd=src)
    return src


def _manifest(tmp_path: Path, origin: Path, commit: str = "") -> Path:
    pin = f", commit: '{commit}'" if commit else ""
    m = tmp_path / "proj" / "manifest.yaml"
    m.parent.mkdir(exist_ok=True)
    m.write_text(
        "project: p\nrepos:\n"
        f"  - {{name: web, source: {{type: git, url: '{origin}', ref: v1, subdir: app{pin}}},"
        " exclude: [admin]}\n"
        f"  - {{name: admin, source: {{type: git, url: '{origin}', ref: v1, subdir: app/admin}}}}\n"
    )
    return m


def test_fetch_clones_once_and_repo_root_uses_subdir(tmp_path: Path, origin: Path) -> None:
    man = load_manifest(_manifest(tmp_path, origin), tmp_path / "ws")
    with pytest.raises(FileNotFoundError, match="lma fetch"):
        man.repo_root(man.repos[0])
    (res,) = fetch_repos(man)  # both repos share one clone
    assert res.cloned and len(res.commit_sha) == 40
    assert res.path == clone_dir(tmp_path / "ws", "p", man.repos[0].source)  # type: ignore[arg-type]
    assert man.repo_root(man.repos[1]) == (res.path / "app" / "admin").resolve()
    (again,) = fetch_repos(man)
    assert not again.cloned
    g, _ = build_project(man)
    files = {n.path for n in g.nodes.values() if n.kind == "File"}
    assert files == {"index.php", "x.php"}  # admin excluded from web, present in admin


def test_fetch_rejects_a_moved_pin(tmp_path: Path, origin: Path) -> None:
    man = load_manifest(_manifest(tmp_path, origin, commit="0" * 40), tmp_path / "ws")
    with pytest.raises(GitError, match="manifest pins"):
        fetch_repos(man)


def test_git_source_validation() -> None:
    with pytest.raises(ValueError, match="must not start"):
        GitSource(url="--upload-pack=x")
    with pytest.raises(ValueError, match="quoted hex sha"):
        GitSource(url="https://x/y.git", commit=1234567)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="relative path"):
        GitSource(url="https://x/y.git", subdir="../etc")


def test_php5_curly_brace_offsets_parse_and_are_flagged() -> None:
    from lma.adapters.php.adapter import parse_php

    src = b'<?php\n$a = "x";\n$b = $a{0};\nfunction f() { return 1; }\n'
    r = parse_php("r", "t.php", src)
    assert r.parse_errors == 0
    assert r.graph.nodes[r.file_uid].props["removed_syntax"] == ["curly_brace_string_offset"]
    assert r.graph.nodes["Function:r:f"].line_start == 4  # same-length rewrite: lines intact
    clean = parse_php("r", "u.php", b"<?php\n$b = $a[0];\n")
    assert "removed_syntax" not in clean.graph.nodes[clean.file_uid].props
