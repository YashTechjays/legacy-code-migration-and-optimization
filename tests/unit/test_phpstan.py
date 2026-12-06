"""PHPStan wiring (D25) without Docker: categories, config, juggling cases, failure path."""

from __future__ import annotations

from pathlib import Path

from lma.adapters.php.phpstan import _config, category, run_phpstan
from lma.modeb.spec import JUGGLING_VALUES, EndpointSpec, make_cases


def test_categories() -> None:
    assert category("equal.notAllowed", "") == "loose-comparison"
    assert category("if.condNotBoolean", "") == "truthiness"
    assert category("booleanNot.exprNotBoolean", "") == "truthiness"
    assert category("empty.notAllowed", "") == "empty"
    assert category("function.strict", "") == "non-strict-call"
    assert category("variable.dynamicName", "") == "dynamic-name"
    assert category("function.notFound", "Function mysql_query not found.") == "removed-api"
    assert category("function.notFound", "Function tep_db_query not found.") == "other"
    assert category("phpstan.parse", "") == "parse-error"


def test_config_includes_strict_rules_and_exclusions() -> None:
    cfg = _config(["lib/old.php"])
    assert "phpstan-strict-rules/rules.neon" in cfg and "level: 3" in cfg
    assert "- /src/lib/old.php" in cfg
    assert "excludePaths" not in _config([])


def _spec(cats: list[str]) -> EndpointSpec:
    s = EndpointSpec("p", "r", "/x", "x.php", "^x$", "ANY", inputs={"POST": ["qty"]})
    s.static_findings = [{"file": "x.php", "line": 3, "category": c} for c in cats]
    return s


def test_juggling_findings_add_edge_value_cases() -> None:
    plain = make_cases(_spec(["removed-api"]))
    assert not any(c.id.startswith("post-j") for c in plain)
    cases = make_cases(_spec(["loose-comparison"]))
    j = [c for c in cases if c.id.startswith("post-j")]
    assert [c.form["qty"] for c in j] == [v for v, _ in JUGGLING_VALUES]
    assert all("loose-comparison" in c.why for c in j)
    # earlier cases keep their hidden flags (recordings stay comparable)
    assert [c.hidden for c in cases[: len(plain)]] == [c.hidden for c in plain]
    assert any(c.hidden for c in j) and not all(c.hidden for c in j)


def test_missing_image_is_reported_not_raised(tmp_path: Path) -> None:
    (tmp_path / "a.php").write_text("<?php echo 1;")
    rep = run_phpstan(tmp_path, image="lma-no-such-image:0")
    assert not rep.ran and rep.error.startswith("PHPStan did not run")
