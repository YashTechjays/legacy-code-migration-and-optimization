from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from lma.ingest.manifest import Manifest, load_manifest
from lma.paths import (
    CATALOGUE,
    PathId,
    PathKind,
    PathNotImplementedError,
    get_path,
    implemented,
    parse_path_id,
)

FIXTURE = Path(__file__).parents[1] / "fixtures" / "acme" / "manifest.yaml"


def manifest(**extra: Any) -> Manifest:
    data: dict[str, Any] = {
        "project": "p",
        "repos": [
            {"name": "web", "source": {"type": "local", "path": "web"}, "language": "php"},
            {"name": "svc", "source": {"type": "local", "path": "svc"}, "language": "dotnet"},
        ],
    }
    data.update(extra)
    return Manifest.model_validate(data)


def test_catalogue_has_the_five_paths() -> None:
    assert {p.code for p in CATALOGUE.values()} == {"B1", "B2", "B3", "F1", "F2"}
    assert {p.kind for p in CATALOGUE.values()} == {PathKind.BACKEND, PathKind.FRONTEND}


def test_codes_and_ids_both_parse() -> None:
    assert parse_path_id("B3") == parse_path_id("b3_php_python") == PathId.B3_PHP_PYTHON
    with pytest.raises(ValueError, match="unknown migration path"):
        parse_path_id("B9")


def test_field_is_optional() -> None:
    m = manifest()
    assert m.migration_path is None
    assert m.effective_path(m.repos[0]).backend is None


def test_per_repo_override_and_language_check() -> None:
    m = manifest(
        migration_path={"backend": "B3", "frontend": "F1"},
        repos=[
            {"name": "web", "source": {"type": "local", "path": "w"}, "language": "php"},
            {
                "name": "svc",
                "source": {"type": "local", "path": "s"},
                "language": "dotnet",
                "migration_path": {"backend": "B1"},
            },
        ],
    )
    web, svc = (m.effective_path(r) for r in m.repos)
    assert (web.backend, web.frontend) == (PathId.B3_PHP_PYTHON, PathId.F1_REACT)
    assert (svc.backend, svc.frontend) == (PathId.B1_DOTNET10, PathId.F1_REACT)


def test_incompatible_path_rejected() -> None:
    with pytest.raises(ValidationError, match="cannot use path B3"):
        manifest(migration_path={"backend": "B3"})  # the dotnet repo can't take PHP->Python


def test_wrong_kind_rejected() -> None:
    with pytest.raises(ValidationError, match="F1 is a frontend path"):
        manifest(migration_path={"backend": "F1"})
    with pytest.raises(ValidationError):
        manifest(migration_path={"backend": "B1", "extra": "x"})


def test_fixture_manifest_declares_b3_f1() -> None:
    m = load_manifest(FIXTURE)
    assert m.migration_path is not None
    assert (m.migration_path.backend, m.migration_path.frontend) == (
        PathId.B3_PHP_PYTHON,
        PathId.F1_REACT,
    )


def test_no_path_is_implemented_yet() -> None:
    assert implemented() == []
    with pytest.raises(PathNotImplementedError):
        get_path(PathId.B1_DOTNET10)
