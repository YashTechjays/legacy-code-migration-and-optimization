"""Migration path interface.

A migration path = source adapter + target generator + rule pack + verification profile
(see CLAUDE.md "Migration paths"). Discovery (ingest -> adapters -> graph) never depends
on the chosen path; paths are only consulted once the knowledge graph exists.

Rule packs and verification profiles are deliberately not designed yet: only the
identity/version contract the orchestrator needs to load them is fixed here.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol, runtime_checkable


class PathKind(StrEnum):
    BACKEND = "backend"
    FRONTEND = "frontend"


class PathId(StrEnum):
    B1_DOTNET10 = "b1_dotnet10"
    B2_DOTNET_PYTHON = "b2_dotnet_python"
    B3_PHP_PYTHON = "b3_php_python"
    F1_REACT = "f1_react"
    F2_BLAZOR = "f2_blazor"


class SourceStack(StrEnum):
    DOTNET_FRAMEWORK = "dotnet_framework"  # .NET Framework 2.0-4.8
    DOTNET_MODERN = "dotnet_modern"  # out-of-support .NET Core 3.1, .NET 5-9
    PHP = "php"  # PHP 5.x-8.x


@dataclass(frozen=True)
class PathInfo:
    id: PathId
    code: str  # short code used in docs and manifests: B1, B2, B3, F1, F2
    kind: PathKind
    title: str
    source_stacks: frozenset[SourceStack]
    target_generator: str  # lma.targets.<name>


@runtime_checkable
class RulePack(Protocol):
    """Path-specific transformation rules. Content shape is defined with the first pack."""

    @property
    def path_id(self) -> PathId: ...

    @property
    def version(self) -> str: ...


@runtime_checkable
class VerificationProfile(Protocol):
    """How parity is proven for a path (recording, diffing, UI parity...). Defined later."""

    @property
    def path_id(self) -> PathId: ...

    @property
    def version(self) -> str: ...


@runtime_checkable
class MigrationPath(Protocol):
    """Implemented once per path under lma/paths/<path_id>/ and registered in the registry."""

    @property
    def info(self) -> PathInfo: ...

    def load_rule_pack(self) -> RulePack:
        """Rules the Migration agent applies for this path (versioned, pinned per plan)."""
        ...

    def verification_profile(self) -> VerificationProfile:
        """Checks the Verifier agent runs before a migrated slice is accepted."""
        ...
