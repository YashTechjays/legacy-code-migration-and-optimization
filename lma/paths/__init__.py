"""Migration path definitions (B1 .NET->.NET 10, B2 .NET->Python, B3 PHP->Python,
F1 ->React, F2 ->Blazor). Each path will live in its own subpackage (b1_dotnet10/, ...)
with its rule pack and verification profile. None are implemented yet."""

from lma.paths.base import (
    MigrationPath,
    PathId,
    PathInfo,
    PathKind,
    RulePack,
    SourceStack,
    VerificationProfile,
)
from lma.paths.catalogue import CATALOGUE, parse_path_id, path_info
from lma.paths.registry import PathNotImplementedError, get_path, implemented, register

__all__ = [
    "CATALOGUE",
    "MigrationPath",
    "PathId",
    "PathInfo",
    "PathKind",
    "PathNotImplementedError",
    "RulePack",
    "SourceStack",
    "VerificationProfile",
    "get_path",
    "implemented",
    "parse_path_id",
    "path_info",
    "register",
]
