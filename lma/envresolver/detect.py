"""Runtime detection per repo (CLAUDE.md "Environment Resolver"). Deterministic: project
files and code patterns, never a model, never running anything.

.NET: TargetFrameworkVersion / TargetFramework in .csproj, global.json, Web.config
`targetFramework`, packages.config `targetFramework`.
PHP: composer.json `require.php`, then code patterns that bound the version from both
sides (e.g. `mysql_*` was removed in 7.0 => < 7.0; `??` needs >= 7.0; `?->` needs 8.0).

Also lists what the code needs from outside (database, HTTP services, mail, files,
environment variables): each becomes a stand-in when the repo is run in a sandbox.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

# (pattern, bound, version, why): "<" = must be older than, ">=" = needs at least
PHP_PATTERNS: list[tuple[re.Pattern[str], str, tuple[int, int], str]] = [
    (
        re.compile(r"\bmysql_(?:query|connect|fetch_\w+|select_db|insert_id|num_rows)\s*\("),
        "<",
        (7, 0),
        "mysql_* functions (removed in PHP 7.0)",
    ),
    (re.compile(r"\beregi?(?:_replace)?\s*\("), "<", (7, 0), "ereg* functions (removed in 7.0)"),
    (re.compile(r"\bsplit\s*\("), "<", (7, 0), "split() (removed in 7.0)"),
    (re.compile(r"\bcreate_function\s*\("), "<", (8, 0), "create_function (removed in 8.0)"),
    (re.compile(r"\beach\s*\(\s*\$"), "<", (8, 0), "each() (removed in 8.0)"),
    (re.compile(r"\$\w+\s*\?\?"), ">=", (7, 0), "?? operator (7.0+)"),
    (re.compile(r"<=>"), ">=", (7, 0), "spaceship operator (7.0+)"),
    (re.compile(r"\bfn\s*\([^)]*\)\s*=>"), ">=", (7, 4), "arrow functions (7.4+)"),
    (re.compile(r"\?->"), ">=", (8, 0), "nullsafe operator (8.0+)"),
    (re.compile(r"\bmatch\s*\([^)]*\)\s*\{"), ">=", (8, 0), "match expression (8.0+)"),
    (re.compile(r"\benum\s+\w+\s*(?::\s*\w+)?\s*\{"), ">=", (8, 1), "enums (8.1+)"),
    (re.compile(r"=\s*\[[^\]]*\]\s*;"), ">=", (5, 4), "short array syntax (5.4+)"),
]
PHP_EXTENSIONS = {
    "mysql": re.compile(r"\bmysql_\w+\s*\("),
    "mysqli": re.compile(r"\bmysqli(?:_\w+)?\s*\(|new\s+mysqli\b"),
    "pdo_mysql": re.compile(r"new\s+PDO\s*\(\s*['\"]mysql:"),
    "curl": re.compile(r"\bcurl_\w+\s*\("),
    "json": re.compile(r"\bjson_(?:en|de)code\s*\("),
}
_ENV = re.compile(r"getenv\(\s*['\"](\w+)['\"]\s*\)|\$_ENV\[\s*['\"](\w+)['\"]\s*\]")
_HTTP_CONST = re.compile(r"define\(\s*['\"](\w*URL\w*)['\"]\s*,\s*['\"](https?://[^'\"]+)['\"]")
_DB_HOST = re.compile(
    r"(?:mysql_connect|mysqli_connect|new\s+mysqli)\s*\(\s*['\"]?([\w.$]+)|"
    r"mysql:host=([\w.]+)"
)
_FILE_PATH = re.compile(r"fopen\(\s*['\"](/[^'\"]+)")
_NETFX = re.compile(r"<TargetFrameworkVersion>\s*v?([\d.]+)\s*<", re.I)
_TFM = re.compile(r"<TargetFrameworks?>\s*([^<]+)<", re.I)
_CONFIG_TFM = re.compile(r"targetFramework\s*=\s*\"([\d.]+)\"", re.I)
SKIP_DIRS = {".git", "vendor", "node_modules", "bin", "obj", "packages"}


@dataclass
class Evidence:
    path: str
    line: int
    what: str


@dataclass
class RuntimeProfile:
    repo: str
    language: str
    runtime: str  # php | netfx | netcore | unknown
    min_version: str | None = None
    max_version: str | None = None  # exclusive
    versions_seen: list[str] = field(default_factory=list)
    extensions: list[str] = field(default_factory=list)
    externals: list[dict[str, str]] = field(default_factory=list)  # kind, name, evidence
    env_vars: list[str] = field(default_factory=list)
    evidence: list[Evidence] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _files(root: Path, suffixes: tuple[str, ...]) -> list[Path]:
    return sorted(
        p
        for p in root.rglob("*")
        if p.is_file()
        and p.suffix.lower() in suffixes
        and not SKIP_DIRS & {x.lower() for x in p.relative_to(root).parts[:-1]}
    )


def _v(t: tuple[int, int]) -> str:
    return f"{t[0]}.{t[1]}"


def _line(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


# An upper bound found by an upgrade reviewer (Rector, dry run): (version, path, line, why).
UpgradeBound = tuple[str, str, int, str]


def detect_php(
    repo: str, root: Path, upgrade_bounds: list[UpgradeBound] | None = None
) -> RuntimeProfile:
    """`upgrade_bounds`: constructs removed at a version (Rector's `removed` findings): the
    legacy runtime must be older; each one is kept as evidence."""
    prof = RuntimeProfile(repo, "php", "php")
    lo: tuple[int, int] = (5, 3)
    hi: tuple[int, int] | None = None
    for bound_ver, path, line, why in upgrade_bounds or []:
        major, _, minor = bound_ver.partition(".")
        upper = (int(major), int(minor or 0))
        hi = upper if hi is None else min(hi, upper)
        prof.evidence.append(Evidence(path, line, f"{why} (Rector)"))
    comp = root / "composer.json"
    if comp.is_file():
        req = json.loads(comp.read_text(encoding="utf-8")).get("require", {}).get("php")
        if req:
            m = re.search(r"(\d+)\.(\d+)", req)
            if m:
                lo = max(lo, (int(m.group(1)), int(m.group(2))))
                prof.evidence.append(Evidence("composer.json", 1, f"require php {req}"))
    exts: set[str] = set()
    env: set[str] = set()
    for f in _files(root, (".php", ".inc", ".phtml")):
        rel = f.relative_to(root).as_posix()
        text = f.read_text(encoding="utf-8", errors="replace")
        for rx, bound, ver, why in PHP_PATTERNS:
            m = rx.search(text)
            if not m:
                continue
            if bound == "<":
                hi = ver if hi is None else min(hi, ver)
            else:
                lo = max(lo, ver)
            prof.evidence.append(Evidence(rel, _line(text, m.start()), why))
        for ext, rx in PHP_EXTENSIONS.items():
            if rx.search(text):
                exts.add(ext)
        for m in _ENV.finditer(text):
            env.add(m.group(1) or m.group(2))
        for m in _HTTP_CONST.finditer(text):
            prof.externals.append(
                {"kind": "http", "name": m.group(2), "evidence": f"{rel}:{_line(text, m.start())}"}
            )
        for m in _DB_HOST.finditer(text):
            prof.externals.append(
                {
                    "kind": "database",
                    "name": m.group(1) or m.group(2),
                    "evidence": f"{rel}:{_line(text, m.start())}",
                }
            )
        for m in _FILE_PATH.finditer(text):
            prof.externals.append(
                {"kind": "file", "name": m.group(1), "evidence": f"{rel}:{_line(text, m.start())}"}
            )
        if re.search(r"\bmail\s*\(", text):
            prof.externals.append({"kind": "mail", "name": "mail()", "evidence": rel})
    prof.min_version = _v(lo)
    prof.max_version = _v(hi) if hi else None
    prof.extensions = sorted(exts)
    prof.env_vars = sorted(env)
    unique: dict[tuple[str, str], dict[str, str]] = {}
    for e in prof.externals:
        unique.setdefault((e["kind"], e["name"]), e)
    prof.externals = list(unique.values())
    return prof


def detect_dotnet(repo: str, root: Path) -> RuntimeProfile:
    prof = RuntimeProfile(repo, "dotnet", "unknown")
    versions: set[str] = set()
    core = False
    for f in _files(root, (".csproj", ".vbproj")):
        rel = f.relative_to(root).as_posix()
        text = f.read_text(encoding="utf-8-sig", errors="replace")
        for m in _NETFX.finditer(text):
            versions.add(m.group(1))
            prof.evidence.append(
                Evidence(rel, _line(text, m.start()), f"TargetFrameworkVersion v{m.group(1)}")
            )
        for m in _TFM.finditer(text):
            for t in m.group(1).split(";"):
                t = t.strip()
                if re.fullmatch(r"net4\d+", t):
                    versions.add(".".join(t[3:]))
                elif t.startswith(("netcoreapp", "net5", "net6", "net7", "net8", "net9", "net1")):
                    core = True
                    versions.add(t)
                prof.evidence.append(Evidence(rel, _line(text, m.start()), f"TargetFramework {t}"))
    for f in _files(root, (".config",)):
        if f.name.lower() not in ("web.config", "app.config", "packages.config"):
            continue
        rel = f.relative_to(root).as_posix()
        text = f.read_text(encoding="utf-8-sig", errors="replace")
        for m in _CONFIG_TFM.finditer(text):
            prof.evidence.append(
                Evidence(rel, _line(text, m.start()), f"targetFramework {m.group(1)}")
            )
    gj = root / "global.json"
    if gj.is_file():
        sdk = json.loads(gj.read_text(encoding="utf-8")).get("sdk", {}).get("version")
        if sdk:
            prof.evidence.append(Evidence("global.json", 1, f"sdk {sdk}"))
    netfx = sorted(v for v in versions if v[0] == "4" or v[0] == "2" or v[0] == "3")
    prof.runtime = "netfx" if netfx else ("netcore" if core else "unknown")
    prof.versions_seen = sorted(versions)
    prof.min_version = netfx[0] if netfx else None
    prof.max_version = None
    return prof
