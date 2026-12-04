"""Registry of implemented migration paths. Empty until the first rule pack is built."""

from __future__ import annotations

from lma.paths.base import MigrationPath, PathId

_REGISTRY: dict[PathId, MigrationPath] = {}


class PathNotImplementedError(LookupError):
    pass


def register(path: MigrationPath) -> None:
    pid = path.info.id
    if pid in _REGISTRY:
        raise ValueError(f"migration path already registered: {pid.value}")
    _REGISTRY[pid] = path


def get_path(path_id: PathId) -> MigrationPath:
    try:
        return _REGISTRY[path_id]
    except KeyError:
        raise PathNotImplementedError(
            f"migration path {path_id.value!r} is in the catalogue but not implemented yet"
        ) from None


def implemented() -> list[PathId]:
    return sorted(_REGISTRY)
