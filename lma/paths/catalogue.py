"""Static catalogue of supported migration paths (metadata only: no rules, no generators)."""

from __future__ import annotations

from lma.paths.base import PathId, PathInfo, PathKind, SourceStack

_DOTNET = frozenset({SourceStack.DOTNET_FRAMEWORK, SourceStack.DOTNET_MODERN})
_ALL = frozenset(SourceStack)

CATALOGUE: dict[PathId, PathInfo] = {
    p.id: p
    for p in (
        PathInfo(
            PathId.B1_DOTNET10, "B1", PathKind.BACKEND,
            ".NET -> .NET 10 LTS (ASP.NET Core)", _DOTNET, "dotnet10_aspnetcore",
        ),
        PathInfo(
            PathId.B2_DOTNET_PYTHON, "B2", PathKind.BACKEND,
            ".NET -> Python (FastAPI)", _DOTNET, "python_fastapi",
        ),
        PathInfo(
            PathId.B3_PHP_PYTHON, "B3", PathKind.BACKEND,
            "PHP -> Python (FastAPI)", frozenset({SourceStack.PHP}), "python_fastapi",
        ),
        PathInfo(
            PathId.F1_REACT, "F1", PathKind.FRONTEND,
            "Web Forms / Razor / PHP templates / jQuery -> React + TypeScript", _ALL, "react_ts",
        ),
        PathInfo(
            PathId.F2_BLAZOR, "F2", PathKind.FRONTEND,
            ".NET UI -> Blazor (or Razor Pages)", _DOTNET, "blazor",
        ),
    )
}  # fmt: skip

_BY_CODE = {p.code.lower(): p.id for p in CATALOGUE.values()}


def parse_path_id(value: str) -> PathId:
    """Accept a canonical id ('b3_php_python') or a short code ('B3')."""
    v = value.strip().lower()
    if v in _BY_CODE:
        return _BY_CODE[v]
    try:
        return PathId(v)
    except ValueError:
        valid = ", ".join(f"{p.code}/{p.id.value}" for p in CATALOGUE.values())
        raise ValueError(f"unknown migration path {value!r}; expected one of: {valid}") from None


def path_info(path_id: PathId) -> PathInfo:
    return CATALOGUE[path_id]
