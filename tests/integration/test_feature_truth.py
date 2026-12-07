"""Re-checks the hand-written unreached labels of the osCommerce feature truth against the
source (read-only), so the truth is not just the mapper's opinion:
- dead: the name is never called (`name(`) or quoted anywhere in that repo except its own
  definition;
- named_in_text: the name is quoted somewhere (callback, config set_function, ...);
- dynamic_name: never called or quoted by name, but a call target is built from its prefix.
Needs the osCommerce checkout (`lma fetch real-targets/oscommerce`) under
LMA_WORKSPACE_ROOT; skipped otherwise."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

from lma.config import get_settings

pytestmark = pytest.mark.integration
TRUTH = Path(__file__).resolve().parents[2] / "lma" / "evals" / "feature_truth" / "oscommerce.yaml"
EXT = {".php", ".inc", ".sql", ".js"}


def _catalog() -> Path:
    root = get_settings().lma_workspace_root / "oscommerce" / "oscommerce2@v2.3.4" / "catalog"
    if not root.is_dir():
        pytest.skip("osCommerce source not fetched (lma fetch real-targets/oscommerce)")
    return root


def _texts(repo: str) -> list[tuple[str, str]]:
    cat = _catalog()
    base = {"storefront": cat, "admin": cat / "admin", "install": cat / "install"}[repo]
    out = []
    for f in sorted(base.rglob("*")):
        rel = f.relative_to(base).as_posix()
        if f.suffix not in EXT or (
            repo == "storefront" and rel.split("/")[0] in ("admin", "install")
        ):
            continue
        out.append((rel, f.read_text(errors="replace")))
    return out


_COMMENT = re.compile(r"^\s*(\*|/\*|//|#)")


def _uses(name: str, texts: list[tuple[str, str]]) -> list[str]:
    """Lines that call or quote `name`, outside comment lines and its own definition."""
    call = re.compile(rf"(?<![\w$])(?<!function ){re.escape(name)}\s*\(")
    quoted = re.compile(rf"""['"]{re.escape(name)}['"(]""")
    return [
        f"{rel}:{i}"
        for rel, text in texts
        for i, line in enumerate(_BLOCK.sub(_blank, text).splitlines(), 1)
        if not _COMMENT.match(line) and (call.search(line) or quoted.search(line))
    ]


_BLOCK = re.compile(r"/\*.*?\*/", re.S)


def _blank(m: re.Match[str]) -> str:
    return "\n" * m.group(0).count("\n")  # drop a /* */ comment, keep line numbers


def _unreached(kind: str) -> list[tuple[str, str, list[str]]]:
    data = yaml.safe_load(TRUTH.read_text())
    return [
        (fid.split(":")[1], fid.split(":", 2)[2].split("::")[-1], v.get("quoted_ok") or [])
        for fid, v in data["unreached"].items()
        if v["kind"] == kind
    ]


@pytest.mark.parametrize(("repo", "name", "quoted_ok"), _unreached("dead"))
def test_dead_functions_are_never_called_or_named(
    repo: str, name: str, quoted_ok: list[str]
) -> None:
    assert [u for u in _uses(name, _texts(repo)) if u not in quoted_ok] == []


@pytest.mark.parametrize(("repo", "name", "_ok"), _unreached("named_in_text"))
def test_named_in_text_functions_are_quoted_somewhere(repo: str, name: str, _ok: object) -> None:
    repos = ("storefront", "admin", "install")  # a config row in install/*.sql counts
    quoted = re.compile(rf"""['"]{re.escape(name)}['"(]""")
    assert any(quoted.search(t) for r in repos for _, t in _texts(r))


@pytest.mark.parametrize(("repo", "name", "_ok"), _unreached("dynamic_name"))
def test_dynamic_names_are_built_at_runtime(repo: str, name: str, _ok: object) -> None:
    texts = _texts(repo)
    assert _uses(name, texts) == []
    prefix = name.split("_")[0] + "_"
    built = re.compile(rf"""['"]{re.escape(prefix)}['"]\s*\.""")
    assert any(built.search(t) for _, t in texts)


@pytest.mark.parametrize(
    ("repo", "name"),
    [
        ("storefront", "tep_db_query"),
        ("admin", "tep_browser_detect"),
        ("storefront", "_sess_close"),
    ],
)
def test_negative_control_the_check_sees_real_uses(repo: str, name: str) -> None:
    # used functions (a direct call; the admin copy of tep_browser_detect; a quoted session
    # handler) must NOT pass the dead check, or the check proves nothing
    assert _uses(name, _texts(repo))
