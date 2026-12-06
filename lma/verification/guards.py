"""Preservation and anti-cheating guards: compare a unit's legacy code with its migration.

All deterministic (parser output and file text), no model:
- preservation: every legacy method (type::name/arity) still exists in the migrated unit;
  signature (arity) changes are listed.
- compile list: every file the legacy project compiled is still compiled.
- tests not weakened: test methods, test cases and assertions per test file do not drop;
  no new [Ignore] / [Explicit] / skipped tests; test files changed at all are listed.
- no code switched off: no new `#if false` / `#if NEVER` blocks, no new blanket
  `#pragma warning disable`.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

TEST_ATTRS = {
    "Test",
    "TestCase",
    "TestCaseSource",
    "Fact",
    "Theory",
    "TestMethod",
    "DataTestMethod",
    "InlineData",
    "DataRow",
}
_ASSERT = re.compile(
    r"\b(Assert|ClassicAssert|CollectionAssert|StringAssert|FileAssert)\s*\.\s*\w+\s*[(<]"
)
_SKIP = re.compile(r"[\[,]\s*(?:NUnit\.Framework\.)?(?:Ignore|Explicit)\b|\bSkip\s*=")
_IF_OFF = re.compile(r"^\s*#\s*if\s+(false|0|NEVER|NOT_USED|DISABLED)\b", re.M | re.I)
_PRAGMA = re.compile(r"^\s*#\s*pragma\s+warning\s+disable\b(?P<codes>[^\r\n]*)", re.M)


@dataclass
class GuardReport:
    methods_legacy: int = 0
    methods_migrated: int = 0
    missing_methods: list[str] = field(default_factory=list)
    arity_changed: list[str] = field(default_factory=list)
    compile_dropped: list[str] = field(default_factory=list)
    tests_weakened: list[str] = field(default_factory=list)
    test_files_changed: list[str] = field(default_factory=list)
    code_switched_off: list[str] = field(default_factory=list)
    allowed_missing: list[str] = field(default_factory=list)  # listed, but excused by a rule
    policy: list[str] = field(default_factory=list)  # rule-pack policy hits (need a person)

    @property
    def fired(self) -> list[str]:
        out = []
        if self.missing_methods:
            out.append(f"{len(self.missing_methods)} legacy method(s) missing")
        if self.compile_dropped:
            out.append(f"{len(self.compile_dropped)} legacy file(s) no longer compiled")
        if self.tests_weakened:
            out.append(f"tests weakened: {'; '.join(self.tests_weakened[:3])}")
        if self.test_files_changed:
            out.append(f"{len(self.test_files_changed)} test file(s) changed")
        if self.code_switched_off:
            out.append(f"code switched off: {'; '.join(self.code_switched_off[:3])}")
        if self.policy:
            out.append(f"rule-pack policy: {'; '.join(self.policy[:3])}")
        return out

    def as_dict(self) -> dict[str, Any]:
        return {**asdict(self), "fired": self.fired}


def method_index(sidecar: dict[str, Any], prefix: str = "") -> dict[str, int]:
    """'Namespace.Type::Method' -> arity, for files under `prefix` (repo-relative)."""
    out: dict[str, int] = {}
    for f in sidecar.get("files", []):
        if prefix and not f["path"].startswith(prefix.rstrip("/") + "/"):
            continue
        for t in f.get("types", []):
            full = f"{t['namespace']}.{t['name']}" if t.get("namespace") else t["name"]
            for m in t.get("methods", []):
                key = f"{full}::{m['name']}"
                out[key if key not in out else f"{key}#{len(m.get('parameters', []))}"] = len(
                    m.get("parameters", [])
                )
    return out


def test_counts(text: str) -> dict[str, int]:
    attrs = re.findall(r"\[\s*(?:NUnit\.Framework\.)?(\w+)", text)
    return {
        "tests": sum(1 for a in attrs if a in {"Test", "Fact", "TestMethod"}),
        "cases": sum(
            1
            for a in attrs
            if a
            in {"TestCase", "InlineData", "DataRow", "Theory", "TestCaseSource", "DataTestMethod"}
        ),
        "asserts": len(_ASSERT.findall(text)),
        "skips": len(_SKIP.findall(text)),
    }


def is_test_file(text: str) -> bool:
    return any(
        f"[{a}" in text for a in ("Test]", "TestCase(", "Fact]", "TestMethod]", "TestFixture")
    )


def compare(
    legacy_root: Path,
    migrated_root: Path,
    legacy_files: list[str],
    migrated_files: list[str],
    legacy_methods: dict[str, int],
    migrated_methods: dict[str, int],
    excused: set[str] | None = None,
) -> GuardReport:
    """Files are repo-relative; roots are the legacy and migrated repo checkouts."""
    rep = GuardReport(len(legacy_methods), len(migrated_methods))
    for key, arity in sorted(legacy_methods.items()):
        if key not in migrated_methods:
            (rep.allowed_missing if key in (excused or set()) else rep.missing_methods).append(key)
        elif migrated_methods[key] != arity:
            rep.arity_changed.append(f"{key}: {arity} -> {migrated_methods[key]} parameter(s)")
    mset = {f.lower() for f in migrated_files}
    rep.compile_dropped = sorted(f for f in legacy_files if f.lower() not in mset)
    for f in legacy_files:
        old = _read(legacy_root / f)
        new = _read(migrated_root / f)
        if new is None:
            continue
        if old is not None and is_test_file(old):
            if old != new:
                rep.test_files_changed.append(f)
            a, b = test_counts(old), test_counts(new)
            for k in ("tests", "cases", "asserts"):
                if b[k] < a[k]:
                    rep.tests_weakened.append(f"{f}: {k} {a[k]} -> {b[k]}")
            if b["skips"] > a["skips"]:
                rep.tests_weakened.append(f"{f}: skipped/ignored {a['skips']} -> {b['skips']}")
        for label, pat in (("#if off", _IF_OFF),):
            if len(pat.findall(new)) > len(pat.findall(old or "")):
                rep.code_switched_off.append(f"{f}: new {label} block")
        if _blanket_pragmas(new) > _blanket_pragmas(old or ""):
            rep.code_switched_off.append(f"{f}: new blanket #pragma warning disable")
    return rep


def policy_hits(
    rules: list[dict[str, Any]],
    legacy_root: Path,
    migrated_root: Path,
    sources: list[str],
    project_file: str,
) -> list[str]:
    """Rule-pack policy on the migrated unit: APIs and packages that must not survive a
    migration without a person (e.g. BinaryFormatter). `new_only` rules fire only on hits
    the legacy file did not have."""
    out = []
    for r in rules:
        rx = re.compile(r["pattern"])
        files = [project_file] if r.get("files") == "csproj" else sources
        for f in files:
            new = _read(migrated_root / f)
            if new is None:
                continue
            n_new = len(rx.findall(new))
            if r.get("new_only"):
                n_new -= len(rx.findall(_read(legacy_root / f) or ""))
            if n_new > 0:
                out.append(f"{r['id']} in {f}: {r['reason']}")
                break
    return out


def analyzer_hits(rules: list[dict[str, Any]], warnings: list[Any], prefix: str) -> list[str]:
    """.NET SDK diagnostics (obsolete APIs, Windows-only APIs) on the migrated build, in files
    under `prefix` (the unit's folder, tree-relative; "" = all). Warnings only exist after a
    successful compile of those files, so this runs on what actually built."""
    pre = prefix.strip("/")
    out = []
    for r in rules:
        rx = re.compile(r["code"])
        hits = [
            w for w in warnings
            if rx.search(w.code) and (not pre or w.file.startswith(pre + "/"))
        ]  # fmt: skip
        if hits:
            where = sorted({f"{w.file}:{w.line} {w.code}" for w in hits})
            out.append(
                f"{r['id']} ({len(hits)} warning(s), e.g. {', '.join(where[:3])}): {r['reason']}"
            )
    return out


def _blanket_pragmas(text: str) -> int:
    """`#pragma warning disable` with no codes hides every warning that follows."""
    return sum(1 for m in _PRAGMA.finditer(text) if not m.group("codes").strip())


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return None
