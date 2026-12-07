"""B1 deterministic upgrade of one project (.NET Framework -> .NET 10), before any agent.

What it does (rules in package_map.yaml; every change is listed in the result):
- old-style .csproj -> SDK-style `net10.0` (`Microsoft.NET.Sdk.Web` for web projects,
  `net10.0-windows` + UseWindowsForms/UseWPF for desktop). Default compile items are
  off: the project compiles exactly the files the legacy project compiled (like-for-like;
  a file on disk that the old project ignored stays ignored).
- packages.config / HintPath packages -> PackageReference (kept, mapped, or dropped with
  a reason); framework assembly references -> nothing (in .NET 10), a package, or
  "missing" (left for the agent or a person).
- test projects get Microsoft.NET.Test.Sdk and their framework's adapter.
- `System.Data.SqlClient` -> `Microsoft.Data.SqlClient` (whole identifiers only).
- Web.config connectionStrings / appSettings -> appsettings.json (web projects).
- Views: `Html.ActionLink(text, action, null, attrs)` gets named arguments so ASP.NET Core
  binds the same overload as MVC 5 (web projects).

It never deletes source files and never touches files outside the project folder.
"""

from __future__ import annotations

import json
import posixpath
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape, quoteattr

import yaml

from lma.adapters.dotnet.projects import ProjectInfo

PACKAGE_MAP = Path(__file__).with_name("package_map.yaml")
WEB_TYPES = {"mvc", "webapi", "web", "webforms", "wcf-service"}
ITEM_TAGS = (
    "Compile",
    "EmbeddedResource",
    "Content",
    "None",
    "Resource",
    "Page",
    "ApplicationDefinition",
)
DROP_ITEMS = {"packages.config", "web.config", "web.debug.config", "web.release.config"}
_VERSION = re.compile(r"\d+(\.\d+)*")


@cache
def package_map() -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load(PACKAGE_MAP.read_text(encoding="utf-8"))
    return data


@dataclass
class Change:
    path: str  # repo-relative
    kind: str  # csproj | package | framework | rewrite | config | note
    detail: str


@dataclass
class UpgradeResult:
    project: str
    changes: list[Change] = field(default_factory=list)
    packages: dict[str, str] = field(default_factory=dict)  # id -> version in the new csproj
    missing: list[str] = field(default_factory=list)  # APIs with no deterministic mapping
    human: list[str] = field(default_factory=list)  # package entries flagged for a person
    notes: list[str] = field(default_factory=list)

    def add(self, path: str, kind: str, detail: str) -> None:
        self.changes.append(Change(path, kind, detail))


def _ver(v: str) -> tuple[int, ...]:
    m = _VERSION.match(v or "")
    return tuple(int(x) for x in m.group(0).split(".")) if m else ()


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def sdk_for(p: ProjectInfo) -> str:
    return "Microsoft.NET.Sdk.Web" if p.project_type in WEB_TYPES else "Microsoft.NET.Sdk"


def map_packages(
    p: ProjectInfo,
    res: UpgradeResult,
    is_test: bool,
    portable: dict[str, bool | None],
    approved: list[str] | None = None,
) -> None:
    pm = package_map()
    out: dict[str, str] = {}
    adapters: list[dict[str, str]] = []

    def put(id_: str, version: str) -> None:
        old = out.get(id_)
        if old is None or _ver(version) > _ver(old):
            out[id_] = version

    for k in p.packages:
        rule = pm["packages"].get(k.id.lower())
        if rule is None:
            ok = portable.get(f"{k.id}/{k.version}")
            put(k.id, k.version)
            if ok is False:
                res.missing.append(
                    f"package {k.id} {k.version}: no .NET Standard 2.x / .NET 5+ build"
                )
            res.add(
                p.path,
                "package",
                f"{k.id} {k.version}: kept"
                + (
                    " (ships a .NET Standard / .NET 5+ build)"
                    if ok
                    else " (no .NET 10 build: needs a replacement)"
                    if ok is False
                    else " (portability unknown: not restored)"
                ),
            )
            continue
        if "drop" in rule:
            res.add(p.path, "package", f"{k.id} {k.version}: removed ({rule['drop']})")
            if rule.get("human"):
                res.human.append(f"{k.id}: {rule['drop']}")
            continue
        if "min_keep" in rule and _ver(k.version) >= _ver(str(rule["min_keep"])):
            put(k.id, k.version)
            res.add(p.path, "package", f"{k.id} {k.version}: kept")
        else:
            for t in rule.get("to", []):
                put(t["id"], str(t["version"]))
            targets = ", ".join(f"{t['id']} {t['version']}" for t in rule.get("to", []))
            res.add(p.path, "package", f"{k.id} {k.version} -> {targets}")
        if rule.get("note"):
            res.notes.append(f"{k.id}: {rule['note']}")
        if rule.get("test_adapter"):
            adapters.append(rule["test_adapter"])

    for r in p.references:
        if r.kind != "framework":
            continue
        rule = pm["frameworks"].get(r.name.lower())
        if rule is None:
            continue  # part of .NET 10 (System, System.Core, System.Xml, System.Data, ...)
        if "missing" in rule:
            res.missing.append(f"{r.name}: {rule['missing']}")
            res.add(p.path, "framework", f"{r.name}: no .NET 10 equivalent ({rule['missing']})")
            continue
        for t in rule.get("to", []):
            put(t["id"], str(t["version"]))
        res.add(
            p.path,
            "framework",
            f"{r.name} -> " + ", ".join(f"{t['id']} {t['version']}" for t in rule.get("to", [])),
        )
        if rule.get("note"):
            res.notes.append(f"{r.name}: {rule['note']}")
        if rule.get("test_adapter"):
            adapters.append(rule["test_adapter"])

    for tag in approved or []:
        target = pm.get("approved_targets", {}).get(tag)
        if target is None:
            continue
        for t in target["packages"]:
            put(t["id"], str(t["version"]))
            res.add(p.path, "package", f"{t['id']} {t['version']}: target for approved {tag}")
        res.notes.append(f"{tag} (approved by a person): {target['note']}")

    if is_test:
        for t in [*pm["test_sdk"], *adapters]:
            put(t["id"], str(t["version"]))
    res.packages = dict(sorted(out.items(), key=lambda kv: kv[0].lower()))


def _items(xml: ET.Element, pdir: str, res: UpgradeResult, web: bool) -> list[str]:
    lines = []
    for el in xml.iter():
        tag = _local(el.tag)
        if tag not in ITEM_TAGS:
            continue
        inc = el.get("Include")
        if not inc:
            continue
        name = posixpath.basename(inc.replace("\\", "/")).lower()
        if name in DROP_ITEMS or (name == "app.config" and tag != "None"):
            res.add(
                posixpath.join(pdir, inc.replace("\\", "/")),
                "csproj",
                f"{tag} item {inc} not carried over",
            )
            continue
        attrs = " ".join(f"{k}={quoteattr(v)}" for k, v in el.attrib.items())
        children = [c for c in el if c.text and c.text.strip()]
        if (
            web
            and tag == "Content"
            and name.endswith((".aspx", ".ascx", ".master", ".asax", ".asmx", ".svc"))
        ):
            res.add(
                posixpath.join(pdir, inc.replace("\\", "/")),
                "csproj",
                f"{tag} {inc}: Web Forms / ASP.NET markup kept as None (no .NET 10 handler)",
            )
            tag = "None"
        if not children:
            lines.append(f"    <{tag} {attrs} />")
        else:
            lines.append(f"    <{tag} {attrs}>")
            for c in children:
                lines.append(
                    f"      <{_local(c.tag)}>{escape((c.text or '').strip())}</{_local(c.tag)}>"
                )
            lines.append(f"    </{tag}>")
    return lines


def render_csproj(p: ProjectInfo, xml: ET.Element, res: UpgradeResult, is_test: bool) -> str:
    pdir = posixpath.dirname(p.path)
    web = p.project_type in WEB_TYPES
    tfm = "net10.0"
    props = [
        f"    <AssemblyName>{escape(p.name)}</AssemblyName>",
        "    <EnableDefaultItems>false</EnableDefaultItems>",
        "    <Nullable>disable</Nullable>",
        "    <ImplicitUsings>disable</ImplicitUsings>",
        "    <IsPackable>false</IsPackable>",
    ]
    root_ns = next(
        (e.text for e in xml.iter() if _local(e.tag) == "RootNamespace" and e.text), None
    )
    if root_ns and "$(" not in root_ns:
        props.insert(1, f"    <RootNamespace>{escape(root_ns.strip())}</RootNamespace>")
    if any(posixpath.basename(f).lower() == "assemblyinfo.cs" for f in p.files):
        props.append("    <GenerateAssemblyInfo>false</GenerateAssemblyInfo>")
    if p.output_type.lower() in {"exe", "winexe"} and not web:
        props.append(f"    <OutputType>{escape(p.output_type)}</OutputType>")
    refs = {r.name.lower() for r in p.references}
    if (
        p.project_type in {"winforms", "wpf"}
        or "system.windows.forms" in refs
        or "presentationframework" in refs
    ):
        tfm = "net10.0-windows"
        props.append("    <EnableWindowsTargeting>true</EnableWindowsTargeting>")
        if "system.windows.forms" in refs or p.project_type == "winforms":
            props.append("    <UseWindowsForms>true</UseWindowsForms>")
        if "presentationframework" in refs or p.project_type == "wpf":
            props.append("    <UseWPF>true</UseWPF>")
    custom = [d for d in p.defines if d not in {"DEBUG", "TRACE"}]
    if custom:
        props.append(
            f"    <DefineConstants>$(DefineConstants);{escape(';'.join(custom))}</DefineConstants>"
        )
    if is_test:
        props.append("    <IsTestProject>true</IsTestProject>")
    out = [
        f'<Project Sdk="{sdk_for(p)}">',
        "  <PropertyGroup>",
        f"    <TargetFramework>{tfm}</TargetFramework>",
        *props,
        "  </PropertyGroup>",
    ]
    items = _items(xml, pdir, res, web)
    if items:
        out += ["  <ItemGroup>", *items, "  </ItemGroup>"]
    if res.packages:
        out.append("  <ItemGroup>")
        out += [
            f"    <PackageReference Include={quoteattr(i)} Version={quoteattr(v)} />"
            for i, v in res.packages.items()
        ]
        out.append("  </ItemGroup>")
    proj_refs = [
        el.get("Include", "")
        for el in xml.iter()
        if _local(el.tag) == "ProjectReference" and el.get("Include")
    ]
    binaries = [r for r in p.references if r.kind == "binary" and r.path]
    if proj_refs or binaries:
        out.append("  <ItemGroup>")
        out += [f"    <ProjectReference Include={quoteattr(r)} />" for r in proj_refs]
        for r in binaries:
            rel = posixpath.relpath(r.path or "", pdir).replace("/", "\\")
            hint = f"<HintPath>{escape(rel)}</HintPath>"
            out.append(f"    <Reference Include={quoteattr(r.name)}>{hint}</Reference>")
            res.missing.append(
                f"binary reference {r.name}: built for .NET Framework; needs a .NET 10 build"
            )
        out.append("  </ItemGroup>")
    out.append("</Project>")
    return "\n".join(out) + "\n"


def rewrite_sources(repo: Path, p: ProjectInfo, res: UpgradeResult) -> None:
    pm = package_map()
    for rw in pm.get("rewrites", []):
        if rw["when_package"] not in res.packages:
            continue
        pat = re.compile(r"(?<![\w.])" + re.escape(rw["from"]) + r"(?![\w])")
        for f in p.files:
            path = repo / f
            try:
                text = path.read_text(encoding="utf-8-sig")
            except (OSError, UnicodeDecodeError):
                continue
            new, n = pat.subn(rw["to"], text)
            if n:
                path.write_text(new, encoding="utf-8")
                res.add(f, "rewrite", f"{rw['from']} -> {rw['to']} ({n}x)")


_ACTION_LINK = re.compile(r"(?<![\w.])Html\.ActionLink\s*\(")


def fix_view_overloads(repo: Path, p: ProjectInfo, res: UpgradeResult) -> None:
    """Keep MVC 5 overload binding in views that carry over unchanged.

    `Html.ActionLink(text, action, null, htmlAttributes)` binds to (text, action, object
    routeValues, object htmlAttributes) on MVC 5. ASP.NET Core also has (text, action, string
    controllerName, object routeValues), and a literal `null` prefers `string`: the HTML
    attributes would become query-string values (?class=...). Naming the two arguments picks
    the MVC 5 overload again. Only this exact shape is touched.
    """
    from lma.paths.f2_razor.csharp import match_paren, named, split_args
    from lma.paths.f2_razor.razor import blank_comments

    for f in p.content:
        if not f.lower().endswith(".cshtml"):
            continue
        path = repo / f
        try:
            text = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError):
            continue
        scan = blank_comments(text)
        edits: list[tuple[int, int, str]] = []
        for m in _ACTION_LINK.finditer(scan):
            open_at = m.end() - 1
            close = match_paren(scan, open_at)
            if close is None:
                continue
            args = split_args(text[open_at + 1 : close])
            if len(args) != 4 or args[2] != "null" or any(named(a)[0] for a in args):
                continue
            inner = f"{args[0]}, {args[1]}, routeValues: null, htmlAttributes: {args[3]}"
            edits.append((open_at + 1, close, inner))
        if not edits:
            continue
        for start, end, new in reversed(edits):
            text = text[:start] + new + text[end:]
        path.write_text(text, encoding="utf-8")
        res.add(
            f,
            "rewrite",
            f"Html.ActionLink(text, action, null, attrs) -> named routeValues / htmlAttributes "
            f"({len(edits)}x; ASP.NET Core would bind null to controllerName)",
        )


def config_to_appsettings(repo: Path, p: ProjectInfo, res: UpgradeResult) -> None:
    pdir = posixpath.dirname(p.path)
    cfg = next((c for c in p.content if posixpath.basename(c).lower() == "web.config"), None)
    if cfg is None and (repo / pdir / "Web.config").is_file():
        cfg = posixpath.join(pdir, "Web.config")
    if cfg is None:
        return
    try:
        root = ET.parse(repo / cfg).getroot()  # noqa: S314 - repo file, no DTD processing
    except (ET.ParseError, OSError) as e:
        res.notes.append(f"{cfg}: unreadable ({e})")
        return
    conns = {
        a.get("name"): a.get("connectionString", "")
        for a in root.iter("add")
        if a.get("connectionString") is not None and a.get("name")
    }
    apps = {
        a.get("key"): a.get("value", "")
        for s in root.iter("appSettings")
        for a in s.iter("add")
        if a.get("key")
    }
    data: dict[str, Any] = {}
    if conns:
        data["ConnectionStrings"] = conns
    if apps:
        data["AppSettings"] = apps
    if not data:
        return
    target = posixpath.join(pdir, "appsettings.json")
    (repo / target).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    res.add(
        target,
        "config",
        f"from {cfg}: {len(conns)} connection string(s), {len(apps)} app setting(s)",
    )


def upgrade_project(
    repo: Path,
    p: ProjectInfo,
    *,
    is_test: bool,
    portable: dict[str, bool | None] | None = None,
    approved: list[str] | None = None,
) -> UpgradeResult:
    """Rewrite one project in place inside a migration worktree (`repo` = repo root).
    `approved`: gate tags a person approved for this unit (adds their rule-pack targets)."""
    res = UpgradeResult(p.name)
    path = repo / p.path
    xml = ET.parse(path).getroot()  # noqa: S314 - repo file, no DTD processing
    if xml.get("Sdk"):
        res.notes.append("already SDK-style: TargetFramework set to net10.0, items kept")
    uses_sqlclient = any(_contains(repo / f, "System.Data.SqlClient") for f in p.files)
    if uses_sqlclient and not any(k.id.lower() == "system.data.sqlclient" for k in p.packages):
        p = _with_package(p, "System.Data.SqlClient", "4.8.6")
    map_packages(p, res, is_test, portable or {}, approved)
    if p.project_type in WEB_TYPES:
        res.notes.append("web project: Microsoft.NET.Sdk.Web (ASP.NET Core shared framework)")
    if xml.get("Sdk"):
        text = re.sub(
            r"<TargetFrameworks?>[^<]*</TargetFrameworks?>",
            "<TargetFramework>net10.0</TargetFramework>",
            path.read_text(encoding="utf-8"),
        )
    else:
        text = render_csproj(p, xml, res, is_test)
    path.write_text(text, encoding="utf-8")
    res.add(p.path, "csproj", f"SDK-style {sdk_for(p)}, {len(p.files)} compile item(s) kept")
    rewrite_sources(repo, p, res)
    if p.project_type in WEB_TYPES:
        fix_view_overloads(repo, p, res)
        config_to_appsettings(repo, p, res)
    return res


def _contains(path: Path, needle: str) -> bool:
    try:
        return needle in path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return False


def _with_package(p: ProjectInfo, id_: str, version: str) -> ProjectInfo:
    from dataclasses import replace

    from lma.adapters.dotnet.projects import PackageRef

    return replace(p, packages=[*p.packages, PackageRef(id_, version, "code")])
