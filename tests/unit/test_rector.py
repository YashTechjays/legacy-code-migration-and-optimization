"""Rector dry-run report: classification, JSON parsing, config, bounds. No Docker here
(tests/integration/test_rector_sidecar.py runs the real image)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from lma.adapters.php.rector import (
    RectorReport,
    classify,
    config,
    load_report,
    parse_output,
    php_set_arg,
    rules,
    run_rector,
)
from lma.envresolver.detect import detect_php
from lma.modeb.sources.php import PhpSource
from lma.modeb.spec import EndpointSpec

# Shape of Rector 2.9.3's --output-format=json (recorded on tests/fixtures/php/rector/legacy).
SAMPLE = {
    "totals": {"changed_files": 1, "errors": 1},
    "file_diffs": [
        {
            "file": "src/cart.php",
            "diff": "--- Original\n+++ New\n@@ -25,1 +25,1 @@\n-    return ereg('x', $c);\n"
            "+    return preg_match('#x#m', $c);\n",
            "applied_rectors": [
                "Rector\\Php70\\Rector\\FuncCall\\EregToPregMatchRector",
                "Rector\\Php54\\Rector\\Array_\\LongArrayToShortArrayRector",
            ],
            "changes": [
                {"rector": "Rector\\Php70\\Rector\\FuncCall\\EregToPregMatchRector", "line": 25},
                {"rector": "Rector\\Php54\\Rector\\Array_\\LongArrayToShortArrayRector", "line": 9},
                {"rector": "Rector\\Php74\\Rector\\Closure\\ClosureToArrowFunctionRector",
                 "line": -1},
                {"rector": "Rector\\Php99\\Rector\\Foo\\SomethingNewRector", "line": 3},
            ],
        }
    ],
    "errors": [],
}  # fmt: skip


def test_classify_uses_the_table_and_never_guesses() -> None:
    assert classify("Rector\\Php70\\Rector\\FuncCall\\EregToPregMatchRector")[:2] == (
        "removed",
        "7.0",
    )
    kind, ver, _ = classify("Rector\\Php74\\Rector\\Closure\\ClosureToArrowFunctionRector")
    assert (kind, ver) == ("modernize", "7.4")
    assert classify("Rector\\Php99\\Rector\\Foo\\SomethingNewRector")[0] == "unclassified"
    table, modernize = rules()
    assert not set(table) & modernize  # one kind per rule
    assert {v[0] for v in table.values()} <= {
        "removed", "meaning-changed", "deprecated", "modernize", "risky-modernize"
    }  # fmt: skip


def test_parse_output_findings_diff_and_bound() -> None:
    rep = RectorReport(True)
    assert parse_output(SAMPLE, rep) == []
    got = [(f.file, f.line, f.rule, f.kind) for f in rep.findings]
    assert got == [
        ("cart.php", 25, "EregToPregMatchRector", "removed"),
        ("cart.php", 9, "LongArrayToShortArrayRector", "modernize"),
        ("cart.php", 0, "ClosureToArrowFunctionRector", "modernize"),  # derived: no line
        ("cart.php", 3, "SomethingNewRector", "unclassified"),
    ]
    assert rep.unified_diff().startswith("--- a/cart.php\n+++ b/cart.php\n@@ -25")
    assert rep.counts == {"modernize": 2, "removed": 1, "unclassified": 1}
    bound, ev = rep.runtime_bound()
    assert bound == "7.0" and [f.line for f in ev] == [25]
    assert rep.by_rule()["EregToPregMatchRector"] == {
        "kind": "removed", "version": "7.0", "changes": 1, "files": 1
    }  # fmt: skip
    assert [f.rule for f in rep.for_files(["cart.php"])] == ["EregToPregMatchRector"]


def test_parse_errors_are_excluded_and_listed() -> None:
    rep = RectorReport(True)
    data = {"errors": [{"message": "Syntax error, unexpected '{'", "file": "src/bad.php",
                        "line": 3}]}  # fmt: skip
    assert parse_output(data, rep) == ["bad.php"]
    assert rep.excluded == [
        {"file": "bad.php", "line": 3, "message": "Syntax error, unexpected '{'"}
    ]
    assert rep.findings[0].kind == "parse-error"
    cfg = config("8.3", [], ["bad.php"])
    assert "'/src/bad.php'" in cfg and "withPhpSets(php83: true)" in cfg


def test_config_targets_and_skips() -> None:
    assert php_set_arg("7.4") == "php74"
    with pytest.raises(ValueError):
        php_set_arg("9.9")
    cfg = config("8.0", ["Rector\\Php70\\Rector\\FuncCall\\EregToPregMatchRector"], [])
    assert "\\Rector\\Php70\\Rector\\FuncCall\\EregToPregMatchRector::class" in cfg
    assert "'*/vendor/*'" in cfg
    with pytest.raises(ValueError):
        config("8.3", ["x'); system('id"], [])


def test_missing_image_is_reported_not_raised(tmp_path: Path) -> None:
    (tmp_path / "a.php").write_text("<?php echo 1;\n")
    rep = run_rector(tmp_path, image="lma-no-such-image:0")
    assert not rep.ran and "Rector did not run" in rep.error


def test_saved_report_bounds_the_runtime(tmp_path: Path) -> None:
    rep = RectorReport(True)
    parse_output(SAMPLE, rep)
    f = tmp_path / "rector-p-r.json"
    f.write_text(json.dumps(rep.as_dict()))
    back = load_report(f)
    assert back is not None and back.runtime_bound()[0] == "7.0"
    from lma.envresolver.resolve import rector_bounds

    bounds = rector_bounds(f)
    assert bounds == [("7.0", "cart.php", 25, "ereg*() was removed in PHP 7.0")]
    (tmp_path / "x.php").write_text("<?php $a = $b ?? 1;\n")  # needs >= 7.0
    prof = detect_php("r", tmp_path, bounds)
    assert (prof.min_version, prof.max_version) == ("7.0", "7.0")  # conflict: flagged
    assert any("(Rector)" in e.what for e in prof.evidence)
    assert rector_bounds(tmp_path / "none.json") == []


def test_spec_notes_name_the_upgrade_findings() -> None:
    s = EndpointSpec("p", "r", "/x", "x.php", "x", "ANY")
    s.upgrade_findings = [{"file": "x.php", "line": 4, "rule": "StringifyStrNeedlesRector",
                           "kind": "meaning-changed", "version": "8.0",
                           "note": "an int needle is searched as a string from 8.0"}]  # fmt: skip
    [note] = PhpSource().notes(s)
    assert "StringifyStrNeedlesRector (meaning-changed, PHP 8.0: an int needle" in note
    assert note.endswith("at x.php:4")
