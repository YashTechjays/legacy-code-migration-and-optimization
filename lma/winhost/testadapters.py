"""Which vstest adapter a legacy test project needs, read from the project (no model).

vstest.console finds no tests without the adapter of the project's test framework. The
adapter is installed on the VM, outside the source tree, and passed with /TestAdapterPath:
the one the project lists, at its version, else a pinned one for its framework version.
A framework or version that cannot be read is reported; nothing is guessed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

# framework -> adapter the project may list itself (lower-case package ids)
OWN_ADAPTERS = ("nunittestadapter", "nunit3testadapter", "xunit.runner.visualstudio",
                "mstest.testadapter")  # fmt: skip
NUNIT2 = ("NUnitTestAdapter", "2.3.0")
NUNIT3 = ("NUnit3TestAdapter", "3.17.0")  # NUnit 3.0-3.13, .NET Framework 3.5+
NUNIT4 = ("NUnit3TestAdapter", "4.6.0")
XUNIT = ("xunit.runner.visualstudio", "2.4.3")  # xunit 1.9.2 and 2.x, .NET Framework 4.5.2+
MSTEST_V1 = "microsoft.visualstudio.qualitytools.unittestframework"

_PKG_CONFIG = re.compile(r'<package\b[^>]*\bid="([^"]+)"[^>]*\bversion="([^"]+)"', re.I)
_PKG_REF = re.compile(
    r'<PackageReference\b[^>]*\bInclude="([^"]+)"(?:[^>]*\bVersion="([^"]+)"'
    r"|[^>]*>\s*<Version>\s*([^<\s]+))?",
    re.I,
)
_REFERENCE = re.compile(r'<Reference\b[^>]*\bInclude="([^",]+)(?:,\s*Version=([\d.]+))?', re.I)
_HINT = re.compile(r"packages[\\/]([A-Za-z][\w.\-]*?)\.(\d+(?:\.\d+)+[\w.\-]*)[\\/]", re.I)
_SAFE = re.compile(r"^[\w.\-]{1,100}$")


@dataclass(frozen=True)
class Adapter:
    framework: str  # nunit | xunit | mstest | "" (not recognised)
    install: tuple[str, str] | None = None  # (package id, version) to install on the host
    note: str = ""
    runnable: bool = True

    def as_dict(self) -> dict[str, object]:
        return {"framework": self.framework or "unknown", "note": self.note,
                "installed_on_host": f"{self.install[0]} {self.install[1]}" if self.install
                else None}  # fmt: skip


def packages_of(repo_root: Path, folder: str) -> dict[str, str]:
    """Lower-case package / reference name -> version ('' when the project gives none)."""
    out: dict[str, str] = {}

    def put(name: str, version: str | None) -> None:
        key = name.strip().lower()
        if key and (key not in out or (version and not out[key])):
            out[key] = (version or "").strip()

    base = repo_root / folder
    cfg = base / "packages.config"
    if cfg.is_file():
        for m in _PKG_CONFIG.finditer(cfg.read_text(encoding="utf-8-sig", errors="replace")):
            put(m.group(1), m.group(2))
    for proj in sorted(base.glob("*.csproj")) + sorted(base.glob("*.vbproj")):
        text = proj.read_text(encoding="utf-8-sig", errors="replace")
        for m in _PKG_REF.finditer(text):
            put(m.group(1), m.group(2) or m.group(3))
        for m in _HINT.finditer(text):
            put(m.group(1), m.group(2))
        for m in _REFERENCE.finditer(text):
            put(m.group(1), m.group(2))
    return out


def _major(version: str) -> int | None:
    m = re.match(r"(\d+)", version)
    return int(m.group(1)) if m else None


def adapter_for(repo_root: Path, folder: str) -> Adapter:
    pk = packages_of(repo_root, folder)
    own = next((p for p in OWN_ADAPTERS if p in pk), None)
    nunit = pk.get("nunit") or pk.get("nunit.framework")
    has_nunit = "nunit" in pk or "nunit.framework" in pk
    has_xunit = any(k == "xunit" or k.startswith(("xunit.core", "xunit.extensions")) for k in pk)
    has_mstest2 = "mstest.testframework" in pk
    framework = ("nunit" if has_nunit else "xunit" if has_xunit
                 else "mstest" if has_mstest2 or MSTEST_V1 in pk else "")  # fmt: skip
    if own and _SAFE.match(pk[own]):
        # the project's own choice, at its version. Installed on the host all the same: with
        # packages.config an adapter package is not copied into the build output.
        note = f"the project lists its adapter: {own} {pk[own]} installed on the host"
        return Adapter(framework or own, (own, pk[own]), note)
    if has_nunit:
        major = _major(nunit or "")
        if major is None:
            return Adapter("nunit", None, "NUnit version not readable from the project: "
                           "adapter not chosen", runnable=False)  # fmt: skip
        pick = NUNIT2 if major < 3 else NUNIT3 if major == 3 else NUNIT4
        return Adapter("nunit", pick, f"NUnit {nunit}: {pick[0]} {pick[1]} installed on the host")
    if has_xunit:
        return Adapter("xunit", XUNIT, f"xunit: {XUNIT[0]} {XUNIT[1]} installed on the host")
    if has_mstest2:
        v = pk["mstest.testframework"]
        if not _SAFE.match(v):
            return Adapter("mstest", None, "MSTest.TestFramework version not readable: "
                           "adapter not chosen", runnable=False)  # fmt: skip
        return Adapter(
            "mstest",
            ("MSTest.TestAdapter", v),
            f"MSTest.TestFramework {v}: MSTest.TestAdapter {v} installed on the host",
        )
    if MSTEST_V1 in pk:
        return Adapter("mstest", None, "MSTest v1: the adapter is part of the test platform")
    return Adapter("", None, "test framework not recognised (NUnit, xunit and MSTest are): "
                   "not run", runnable=False)  # fmt: skip
