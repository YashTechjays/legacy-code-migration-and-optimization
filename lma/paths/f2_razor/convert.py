"""F2 deterministic conversion of one MVC 5 project's UI layer to ASP.NET Core Razor.

- every view (.cshtml) under the project folder: lma/paths/f2_razor/razor.py
- Views/_ViewImports.cshtml from Views/web.config <namespaces> (System.Web.* dropped) and
  the MVC tag helpers; _ViewStart and layouts work unchanged in ASP.NET Core
- bundles: resolved from BundleConfig.cs into static <script>/<link> tags
- C# the views depend on (child actions, HtmlHelper extensions): scanned and flagged, not
  rewritten (that is the agent's and a person's job)

The result lists every rewrite (file, legacy line, rule, before, after), every helper kept
as is, every call not converted with the reason, and every flag.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, field
from functools import cache
from pathlib import Path
from typing import Any

import yaml

from lma.paths.f2_razor.bundles import Bundle, parse_bundles
from lma.paths.f2_razor.razor import ViewResult, convert_view, line_of

RULES_FILE = Path(__file__).with_name("rules.yaml")
_SKIP = {"bin", "obj", "node_modules", "packages", ".vs"}
_EXT_METHOD = re.compile(
    r"\bpublic\s+static\s+[\w<>\[\],.\s]+?\s+(\w+)\s*(?:<[^>]*>)?\s*\(\s*this\s+HtmlHelper\b"
)


@cache
def rules() -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load(RULES_FILE.read_text(encoding="utf-8"))
    return data


@dataclass
class Change:
    path: str  # repo-relative
    line: int  # line in the legacy file (0: whole file)
    rule: str
    before: str = ""
    after: str = ""


@dataclass
class Flag:
    path: str
    line: int
    id: str
    reason: str
    human: bool
    text: str = ""


@dataclass
class ConvertResult:
    project_dir: str
    rules_version: str
    views: list[str] = field(default_factory=list)
    changes: list[Change] = field(default_factory=list)
    flags: list[Flag] = field(default_factory=list)
    kept: dict[str, int] = field(default_factory=dict)
    skipped: list[dict[str, Any]] = field(default_factory=list)
    bundles: dict[str, list[str]] = field(default_factory=dict)
    unresolved_bundles: list[str] = field(default_factory=list)
    created: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def human(self) -> list[Flag]:
        return [f for f in self.flags if f.human]

    def as_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["counts"] = {
            "views": len(self.views),
            "rewrites": len(self.changes),
            "kept": sum(self.kept.values()),
            "not_converted": len(self.skipped),
            "flags": len(self.flags),
            "human_flags": len(self.human),
        }
        return d


def find_views(repo: Path, project_dir: str) -> list[str]:
    base = repo / project_dir if project_dir else repo
    out = []
    for p in sorted(base.rglob("*.cshtml")):
        rel = p.relative_to(repo).as_posix()
        if _SKIP & {x.lower() for x in rel.split("/")}:
            continue
        out.append(rel)
    return out


def view_namespaces(repo: Path, views_dir: str) -> list[str]:
    """<system.web.webPages.razor><pages><namespaces> of Views/web.config."""
    cfg = repo / views_dir / "web.config"
    if not cfg.is_file():
        cfg = repo / views_dir / "Web.config"
    if not cfg.is_file():
        return []
    try:
        root = ET.parse(cfg).getroot()  # noqa: S314 - repo file, no DTD processing
    except (ET.ParseError, OSError):
        return []
    out = []
    for ns in root.iter("namespaces"):
        for a in ns.iter("add"):
            n = a.get("namespace")
            if n and n not in out:
                out.append(n)
    return out


def extension_helpers(repo: Path, cs_files: list[str]) -> dict[str, str]:
    """HtmlHelper extension methods defined in the project: name -> file:line."""
    out: dict[str, str] = {}
    for f in cs_files:
        try:
            text = (repo / f).read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            continue
        for m in _EXT_METHOD.finditer(text):
            out.setdefault(m.group(1), f"{f}:{line_of(text, m.start())}")
    return out


def _read(path: Path) -> tuple[str, bool]:
    raw = path.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    return raw.decode("utf-8-sig", errors="replace"), bom


def _write(path: Path, text: str, bom: bool) -> None:
    path.write_bytes((b"\xef\xbb\xbf" if bom else b"") + text.encode("utf-8"))


def view_imports(namespaces: list[str], cfg: dict[str, Any]) -> tuple[str, list[str]]:
    drop = set(cfg["drop_namespaces"])
    keep = [n for n in namespaces if n not in drop and not n.startswith("System.Web.")]
    dropped = [n for n in namespaces if n not in keep]
    lines = [f"@using {n}" for n in keep]
    lines += [f"@addTagHelper {t}" for t in cfg["tag_helpers"]]
    return "\n".join(lines) + "\n", dropped


def convert_project(
    repo: Path,
    project_dir: str,
    cs_files: list[str],
    *,
    legacy_repo: Path | None = None,
    write: bool = True,
) -> ConvertResult:
    """Convert the views under `project_dir` in place (`repo` = repo root of a migration
    worktree whose views are the legacy ones). `cs_files`: the project's C# files.
    `legacy_repo`: where BundleConfig is read from (the legacy one says what a bundle
    served; a backend port may have rewritten it)."""
    r = rules()
    res = ConvertResult(project_dir, str(r["version"]))
    bundles: dict[str, Bundle] = parse_bundles(
        legacy_repo or repo, project_dir, r["bundles"]["ignore"]
    )
    res.bundles = {b.path: b.files for b in bundles.values()}
    for b in bundles.values():
        res.unresolved_bundles += [f"{b.path}: {u}" for u in b.unresolved]
    ext = extension_helpers(repo, cs_files)
    for name, where in sorted(ext.items()):
        path, _, line = where.rpartition(":")
        res.flags.append(
            Flag(path, int(line), "htmlhelper-extension", next(
                f["reason"] for f in r["csharp_flags"] if f["id"] == "htmlhelper-extension"
            ), True, name)
        )  # fmt: skip

    # C# flags (child actions, MvcHtmlString, ...)
    for f in cs_files:
        try:
            text = (repo / f).read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            continue
        for rule in r["csharp_flags"]:
            if rule["id"] == "htmlhelper-extension":
                continue
            for m in re.finditer(rule["pattern"], text):
                res.flags.append(
                    Flag(f, line_of(text, m.start()), rule["id"], rule["reason"],
                         bool(rule.get("human")), _line(text, m.start()))
                )  # fmt: skip

    res.views = find_views(repo, project_dir)
    texts: dict[str, str] = {}
    convert = set(r["convert"])
    keep = set(r["keep"])
    for v in res.views:
        text, bom = _read(repo / v)
        out: ViewResult = convert_view(
            v,
            text,
            convert=convert,
            keep=keep,
            replace=r["replace"],
            flags=r["flag"],
            bundles=bundles,
            extension_helpers=set(ext),
        )
        for e in out.edits:
            res.changes.append(Change(v, e.line, e.rule, e.before.strip()[:300], e.new[:300]))
        for k, n in out.kept.items():
            res.kept[k] = res.kept.get(k, 0) + n
        res.skipped += [{"path": v, **s} for s in out.skipped]
        res.flags += [
            Flag(v, f["line"], f["id"], f["reason"], f["human"], f.get("text", ""))
            for f in out.flags
        ]
        texts[v] = out.text
        if out.text != text and write:
            _write(repo / v, out.text, bom)

    # _ViewImports.cshtml next to each Views folder (Views/, Areas/*/Views/)
    for d in views_dirs(res.views):
        ns = view_namespaces(repo, d)
        used = "\n".join(t for v, t in texts.items() if v.startswith(d + "/"))
        for token, namespace in r["view_imports"].get("add_when", {}).items():
            if re.search(rf"\b{re.escape(token)}\b", used) and namespace not in ns:
                ns.append(namespace)
        content, dropped = view_imports(ns, r["view_imports"])
        target = f"{d}/_ViewImports.cshtml"
        existed = (repo / target).is_file()
        if write:
            (repo / target).write_text(content, encoding="utf-8")
        if target not in res.views:
            res.created.append(target)
        res.changes.append(
            Change(
                target,
                0,
                ("replaced" if existed else "created")
                + f" from {d}/web.config namespaces (dropped: {', '.join(dropped) or 'none'})"
                " + MVC tag helpers",
                "",
                content.strip(),
            )
        )
    if res.unresolved_bundles:
        res.notes.append("bundle includes not found on disk: " + "; ".join(res.unresolved_bundles))
    return res


def views_dirs(views: list[str]) -> list[str]:
    """The `Views` folders (Views/, Areas/X/Views/) that hold the given views."""
    out = set()
    for v in views:
        parts = v.split("/")
        for i, p in enumerate(parts[:-1]):
            if p.lower() == "views":
                out.add("/".join(parts[: i + 1]))
                break
    return sorted(out)


def _line(text: str, pos: int) -> str:
    s = text.rfind("\n", 0, pos) + 1
    e = text.find("\n", pos)
    return text[s : e if e != -1 else len(text)].strip()[:160]
