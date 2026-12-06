"""Needs Docker with lma-phpstan:2 (`make phpstan`). Real PHPStan, offline, read-only."""

from __future__ import annotations

from pathlib import Path

import pytest

from lma.adapters.php.phpstan import PHPSTAN_IMAGE, run_phpstan
from lma.envresolver.resolve import image_present

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not image_present(PHPSTAN_IMAGE), reason="run `make phpstan` first"),
]


def test_loose_comparison_found_and_unparsable_file_excluded(tmp_path: Path) -> None:
    (tmp_path / "order.php").write_text(
        "<?php\n$qty = $_POST['qty'];\nif ($qty == 0) { echo 'none'; }\n"
        "$r = mysql_query('SELECT 1');\n"
    )
    (tmp_path / "old.php").write_text("<?php\n$s = 'abc';\necho $s{0};\n")  # PHP 5 only
    rep = run_phpstan(tmp_path)
    assert rep.ran, rep.error
    cats = {(f.file, f.category) for f in rep.findings}
    assert ("order.php", "loose-comparison") in cats
    assert ("order.php", "removed-api") in cats
    assert rep.excluded == ["old.php"] and ("old.php", "parse-error") in cats
    hit = next(f for f in rep.findings if f.category == "loose-comparison")
    assert hit.line == 3
