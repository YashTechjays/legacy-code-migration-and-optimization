"""Mode B source adapters: one per legacy language, behind one interface (base.py)."""

from __future__ import annotations

from lma.modeb.sources.base import Prepared, SourceAdapter


def source_for(language: str) -> SourceAdapter:
    """The adapter for a repo's declared language (manifest `language`)."""
    if language == "php":
        from lma.modeb.sources.php import PhpSource

        return PhpSource()
    if language == "dotnet":
        from lma.modeb.sources.dotnet import DotnetSource

        return DotnetSource()
    raise ValueError(f"Mode B has no source adapter for {language!r} (php, dotnet)")


__all__ = ["Prepared", "SourceAdapter", "source_for"]
