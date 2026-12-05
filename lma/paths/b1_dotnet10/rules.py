"""Triage rules for B1: which .NET Framework APIs carry over, change, or need a rewrite.

The rule file names the known cases (Web Forms, WCF hosting, EF6, ...). Everything else is
measured, never guessed: does the type exist in .NET 10, does the package ship a .NET
Standard 2.x / .NET 5+ build. The sidecar's semantic mode supplies both facts.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any, Literal

import yaml

from lma.paths.base import PathId

Cls = Literal["rewrite", "refactor", "reuse"]
SEVERITY: dict[str, int] = {"reuse": 0, "refactor": 1, "rewrite": 2}
RULES_FILE = Path(__file__).with_name("triage_rules.yaml")


@dataclass(frozen=True)
class Classified:
    cls: Cls
    tag: str | None  # None for plain reuse
    replacement: str = ""


@dataclass(frozen=True)
class _Rule:
    key: str
    cls: Cls
    tag: str
    replacement: str


REUSE = Classified("reuse", None)


class TriageRules:
    def __init__(self, data: dict[str, Any]) -> None:
        self._version = str(data.get("version", "0"))
        self.types = sorted(
            (
                _Rule(r["prefix"], r["class"], r["tag"], r.get("replacement", ""))
                for r in data.get("types", [])
            ),
            key=lambda r: -len(r.key),
        )
        self.files = [
            _Rule(r["suffix"].lower(), r["class"], r["tag"], "") for r in data.get("files", [])
        ]
        self.markup = [
            _Rule(r["suffix"].lower(), r["class"], r["tag"], "") for r in data.get("markup", [])
        ]
        self.human_review: frozenset[str] = frozenset(data.get("human_review", []))
        self.tag_class: dict[str, Cls] = {
            r.tag: r.cls for r in [*self.types, *self.files, *self.markup]
        }
        self.tag_class.update(
            {
                "unmapped-api": "refactor",
                "unknown-net10": "refactor",
                "package-no-netcore": "refactor",
                "binary-reference": "refactor",
                "unknown-origin": "refactor",
            }
        )
        self.replacements = {r.tag: r.replacement for r in self.types if r.replacement}

    @property
    def path_id(self) -> PathId:
        return PathId.B1_DOTNET10

    @property
    def version(self) -> str:
        return self._version

    def classify_type(
        self, full: str, info: dict[str, Any], portable: Callable[[str], bool | None]
    ) -> Classified:
        """One external type (metadata name + the sidecar's facts about it)."""
        for r in self.types:
            if full == r.key or full.startswith((r.key + ".", r.key + "+", r.key + "`")):
                return Classified(r.cls, r.tag, r.replacement)
        origin = info.get("origin")
        if origin == "package":
            pkg = str(info.get("package") or "")
            ok = portable(pkg)
            return (
                REUSE if ok else Classified("refactor", f"package-no-netcore:{pkg.split('/')[0]}")
            )
        if origin == "binary":
            return Classified("refactor", "binary-reference")
        if origin == "framework":
            net10 = info.get("net10")
            if net10 is None:
                return Classified("refactor", "unknown-net10")
            if net10:
                return REUSE
            ns = full.rsplit(".", 1)[0] if "." in full else full
            return Classified("refactor", f"unmapped-api:{ns}")
        return Classified("refactor", "unknown-origin")

    def file_kind(self, path: str) -> Classified | None:
        low = path.lower()
        return next((Classified(r.cls, r.tag) for r in self.files if low.endswith(r.key)), None)

    def markup_kind(self, path: str) -> Classified | None:
        low = path.lower()
        name = low.rsplit("/", 1)[-1]
        for r in self.markup:
            if name == r.key or (r.key.startswith(".") and low.endswith(r.key)):
                return Classified(r.cls, r.tag)
        return None

    def cls_of(self, tag: str) -> Cls:
        return self.tag_class.get(tag.split(":", 1)[0], "refactor")

    def needs_human(self, tag: str) -> bool:
        return tag.split(":", 1)[0] in self.human_review


@cache
def load_triage_rules(path: Path = RULES_FILE) -> TriageRules:
    return TriageRules(yaml.safe_load(path.read_text(encoding="utf-8")))
