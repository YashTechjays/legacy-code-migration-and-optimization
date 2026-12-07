"""Needs Docker with lma-rector:2 (`make rector`). Real Rector, dry run, offline, read-only.
Negative controls: the PHP 5 file must be reported, the clean PHP 8.2 file must not, and an
unparsable file is excluded and listed."""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

import pytest

from lma.adapters.php.rector import RECTOR_IMAGE, run_rector
from lma.envresolver.resolve import image_present

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not image_present(RECTOR_IMAGE), reason="run `make rector` first"),
]
FIX = Path(__file__).parents[1] / "fixtures" / "php" / "rector"


def _hashes(root: Path) -> dict[str, str]:
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob("*.php")}


def test_php5_constructs_are_reported_and_nothing_is_written() -> None:
    before = _hashes(FIX / "legacy")
    rep = run_rector(FIX / "legacy")
    assert rep.ran, rep.error
    kinds = {(f.rule, f.kind, f.line) for f in rep.findings}
    assert ("EregToPregMatchRector", "removed", 25) in kinds
    assert ("WhileEachToForeachRector", "removed", 16) in kinds
    assert ("CreateFunctionToAnonymousFunctionRector", "removed", 28) in kinds
    assert ("Php4ConstructorRector", "meaning-changed", 3) in kinds
    assert rep.runtime_bound()[0] == "7.0"
    assert "--- a/cart.php" in rep.unified_diff()
    assert _hashes(FIX / "legacy") == before  # dry run on a read-only mount


def test_clean_php8_file_is_not_reported() -> None:
    rep = run_rector(FIX / "modern")
    assert rep.ran, rep.error
    assert rep.findings == [] and rep.files_scanned == 1 and rep.files_changed == 0


def test_unparsable_file_is_excluded_and_listed(tmp_path: Path) -> None:
    shutil.copy(FIX / "broken" / "bad.php", tmp_path / "bad.php")
    shutil.copy(FIX / "legacy" / "cart.php", tmp_path / "cart.php")
    rep = run_rector(tmp_path)
    assert rep.ran, rep.error
    assert [x["file"] for x in rep.excluded] == ["bad.php"]
    assert ("bad.php", "parse-error") in {(f.file, f.kind) for f in rep.findings}
    assert any(f.file == "cart.php" and f.kind == "removed" for f in rep.findings)
