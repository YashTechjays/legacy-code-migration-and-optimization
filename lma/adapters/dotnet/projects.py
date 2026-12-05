""".NET project structure: .sln / .csproj / packages.config -> projects, references, packages.

Pure XML reading (no MSBuild, nothing is built or run). Old-style csproj lists its files
(`<Compile Include>`); SDK-style csproj globs `**/*.cs` under its folder. Every path is
repo-relative and must stay inside the repo: an include that climbs out is dropped.

Feeds two things:
  - the graph: Module (one per .csproj) and Package nodes, CONTAINS / DEPENDS_ON edges
  - the sidecar's semantic mode: a compile plan (files, references, project references)
"""

from __future__ import annotations

import fnmatch
import posixpath
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from lma.adapters.common import file_key
from lma.ingest.nuget import best_lib, lib_assemblies, package_dir
from lma.ir import Edge, EdgeKind, IRGraph, Node, NodeKind, uid

SKIP_DIRS = {"bin", "obj", ".git", "packages", "node_modules", ".vs"}
MARKUP = {".aspx", ".ascx", ".master", ".svc", ".asmx", ".ashx", ".cshtml", ".vbhtml"}
CONFIG_NAMES = {"web.config", "app.config"}
_SLN_PROJECT = re.compile(r'^Project\("\{[^}]+\}"\)\s*=\s*"([^"]*)",\s*"([^"]+)"', re.M)
_PKG_FOLDER = re.compile(r"^(?P<id>.+?)\.(?P<version>\d+(?:\.\d+){1,3}(?:-[0-9A-Za-z.-]+)?)$")

GUID_WEB_APP = "349c5851-65df-11da-9384-00065b846f21"
GUID_WCF = "3d9ad99f-2412-4246-b90b-4eaa41c64699"
GUID_MVC = {
    "e3e379df-f4c6-4180-9b81-6769533abe47",
    "e53f8fea-eae0-44a6-8774-ffd645390401",
    "f85e285d-a4e0-4152-9332-ab1d724d3325",
    "603c0e0b-db56-11dc-be95-000d561079b0",
}
GUID_TEST = "3ac096d0-a1c2-e12c-1390-a8335801fdab"
GUID_WPF = "60dc8134-eba5-43b8-bcc9-bb4bc16c2548"
TEST_REFS = (
    "nunit",
    "xunit",
    "mstest",
    "microsoft.visualstudio.qualitytools",
    "microsoft.visualstudio.testplatform",
)


@dataclass(frozen=True)
class Reference:
    name: str  # assembly name
    kind: str  # framework | package | binary
    path: str | None = None  # repo-relative HintPath (binary) or the raw HintPath
    package: str | None = None  # "<id>/<version>" when kind == package
    exists: bool = True


@dataclass(frozen=True)
class PackageRef:
    id: str
    version: str
    via: str  # packages.config | PackageReference | HintPath


@dataclass
class ProjectInfo:
    name: str
    path: str  # repo-relative .csproj
    sdk_style: bool = False
    tfm: str | None = None
    output_type: str = "Library"
    type_guids: list[str] = field(default_factory=list)
    project_type: str = "library"
    files: list[str] = field(default_factory=list)  # compile items (.cs)
    content: list[str] = field(default_factory=list)  # markup + Web.config / App.config
    project_refs: list[str] = field(default_factory=list)  # repo-relative .csproj paths
    references: list[Reference] = field(default_factory=list)
    packages: list[PackageRef] = field(default_factory=list)
    com_references: list[str] = field(default_factory=list)
    defines: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def dir(self) -> str:
        return posixpath.dirname(self.path)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _inside(base: str, include: str) -> str | None:
    """Repo-relative posix path for `include` (relative to `base`); None if it leaves the repo."""
    p = posixpath.normpath(posixpath.join(base, include.replace("\\", "/")))
    if p == ".." or p.startswith("../") or p.startswith("/"):
        return None
    return p


def _walk(root: Path, start: str) -> list[str]:
    """Repo-relative files under `start`, skipping build output and VCS folders."""
    out: list[str] = []
    base = root / start if start else root
    for p in base.rglob("*"):
        rel = p.relative_to(root)
        if p.is_file() and not SKIP_DIRS & {x.lower() for x in rel.parts[:-1]}:
            out.append(rel.as_posix())
    return sorted(out)


def find_projects(root: Path) -> list[str]:
    return [f for f in _walk(root, "") if f.lower().endswith(".csproj")]


def repo_index(root: Path) -> dict[str, str]:
    """Lower-cased repo-relative path -> the path as it is on disk. MSBuild on Windows
    ignores case (`..\\Orchard.WarmUp\\x.csproj` finds `Orchard.Warmup/x.csproj`), so
    every path read from a .sln or .csproj is resolved through this index."""
    return {f.lower(): f for f in _walk(root, "")}


def _under(index: dict[str, str], folder: str) -> list[str]:
    pre = folder.lower().rstrip("/") + "/" if folder else ""
    return sorted(v for k, v in index.items() if k.startswith(pre))


def parse_solution(root: Path, sln: str, index: dict[str, str] | None = None) -> list[str]:
    """Repo-relative paths of the C# projects a .sln lists (solution folders are skipped)."""
    index = repo_index(root) if index is None else index
    sln_path = _inside("", sln)
    if sln_path is None or not (root / sln_path).is_file():
        raise ValueError(f"solution {sln!r} is not a file inside the repo")
    text = (root / sln_path).read_text(encoding="utf-8-sig", errors="replace")
    base = posixpath.dirname(sln_path)
    out = []
    for _name, rel in _SLN_PROJECT.findall(text):
        if rel.lower().endswith(".csproj"):
            p = _inside(base, rel)
            if p is not None:
                out.append(index.get(p.lower(), p))
    return out


def _package_from_folder(folder: str, known: list[PackageRef]) -> tuple[str, str] | None:
    low = folder.lower()
    for k in known:
        if low == f"{k.id}.{k.version}".lower():
            return k.id, k.version
    m = _PKG_FOLDER.match(folder)
    return (m.group("id"), m.group("version")) if m else None


def _packages_config(root: Path, pdir: str, index: dict[str, str]) -> list[PackageRef]:
    rel = index.get(posixpath.join(pdir, "packages.config").lower())
    if rel is None:
        return []
    cfg = root / rel
    out = []
    for el in ET.parse(cfg).getroot().iter():  # noqa: S314
        if _local(el.tag) == "package" and el.get("id") and el.get("version"):
            out.append(PackageRef(el.get("id", ""), el.get("version", ""), "packages.config"))
    return out


def parse_project(root: Path, path: str, index: dict[str, str] | None = None) -> ProjectInfo:
    """One .csproj. Problems are recorded in `errors`; nothing raises for a bad project."""
    index = repo_index(root) if index is None else index
    info = ProjectInfo(name=posixpath.splitext(posixpath.basename(path))[0], path=path)
    try:
        xml = ET.parse(root / path).getroot()  # noqa: S314
    except (ET.ParseError, OSError) as e:
        info.errors.append(f"unreadable csproj: {e}")
        return info
    info.sdk_style = bool(xml.get("Sdk")) or any(_local(e.tag) == "Sdk" for e in xml)
    props: dict[str, str] = {}
    for el in xml.iter():
        tag = _local(el.tag)
        if el.text and tag in {
            "AssemblyName",
            "TargetFrameworkVersion",
            "TargetFramework",
            "TargetFrameworks",
            "OutputType",
            "ProjectTypeGuids",
            "DefineConstants",
            "EnableDefaultCompileItems",
            "EnableDefaultItems",
        }:
            props.setdefault(tag, el.text.strip())
    if props.get("AssemblyName") and "$(" not in props["AssemblyName"]:
        info.name = props["AssemblyName"]
    tfm = props.get("TargetFrameworkVersion") or props.get("TargetFramework")
    if not tfm and props.get("TargetFrameworks"):
        tfm = props["TargetFrameworks"].split(";")[0]
    info.tfm = tfm
    info.output_type = props.get("OutputType", "Library")
    info.type_guids = [
        g.strip("{} ").lower() for g in props.get("ProjectTypeGuids", "").split(";") if g.strip()
    ]
    info.defines = [
        d.strip()
        for d in props.get("DefineConstants", "TRACE").split(";")
        if d.strip() and "$(" not in d
    ]
    pdir = posixpath.dirname(path)
    info.packages = _packages_config(root, pdir, index)

    compile_inc: list[str] = []
    compile_rm: list[str] = []
    content: list[str] = []
    for el in xml.iter():
        tag, inc = _local(el.tag), el.get("Include") or ""
        if tag == "Compile":
            compile_inc += [x for x in inc.split(";") if x]
            compile_rm += [x for x in (el.get("Remove") or "").split(";") if x]
        elif tag in {"Content", "None"}:
            content += [x for x in inc.split(";") if x]
        elif tag == "ProjectReference" and inc:
            ref = _inside(pdir, inc)
            if ref is None:
                info.errors.append(f"project reference outside the repo: {inc}")
            elif ref.lower() in index:
                info.project_refs.append(index[ref.lower()])
            else:
                info.project_refs.append(ref)
                info.errors.append(f"project reference not found: {inc}")
        elif tag == "Reference" and inc:
            info.references.append(_reference(root, pdir, el, inc, info, index))
        elif tag == "PackageReference" and inc:
            version = el.get("Version") or next(
                (c.text.strip() for c in el if _local(c.tag) == "Version" and c.text), ""
            )
            info.packages.append(PackageRef(inc, version, "PackageReference"))
        elif tag == "COMReference" and inc:
            info.com_references.append(inc)

    files = set(_expand(index, pdir, compile_inc, info))
    # MSBuild: EnableDefaultCompileItems defaults to EnableDefaultItems
    all_default = props.get("EnableDefaultItems", "true")
    default_items = props.get("EnableDefaultCompileItems", all_default).lower() != "false"
    if info.sdk_style and default_items:
        files |= {f for f in _under(index, pdir) if f.lower().endswith(".cs")}
    rm = [(_inside(pdir, r) or "").lower() for r in compile_rm]
    info.files = sorted(
        f
        for f in files
        if f.lower().endswith(".cs")
        and not any(r and fnmatch.fnmatchcase(f.lower(), r) for r in rm)
    )
    markup = set(_expand(index, pdir, content, info))
    if info.sdk_style and all_default.lower() != "false":
        markup |= set(_under(index, pdir))
    info.content = sorted(m for m in markup if _is_markup(m))
    info.project_type = _project_type(info)
    return info


def _expand(index: dict[str, str], base: str, includes: list[str], info: ProjectInfo) -> list[str]:
    """Include items -> files on disk (case-insensitive, as MSBuild on Windows)."""
    out = []
    for inc in includes:
        if "$(" in inc:
            continue
        p = _inside(base, inc)
        if p is None:
            info.errors.append(f"include outside the repo: {inc}")
            continue
        if any(c in p for c in "*?"):
            pat = p.lower()
            out += [v for k, v in index.items() if fnmatch.fnmatchcase(k, pat)]
        elif p.lower() in index:
            out.append(index[p.lower()])
    return out


def _is_markup(path: str) -> bool:
    name = posixpath.basename(path).lower()
    return posixpath.splitext(name)[1] in MARKUP or name in CONFIG_NAMES


def _reference(
    root: Path, pdir: str, el: ET.Element, inc: str, info: ProjectInfo, index: dict[str, str]
) -> Reference:
    name = inc.split(",")[0].strip()
    hint = next((c.text.strip() for c in el if _local(c.tag) == "HintPath" and c.text), None)
    if hint is None:
        return Reference(name, "framework")
    low = hint.replace("\\", "/").lower()
    rel = None if "$(" in hint else _inside(pdir, hint)
    parts = (rel or low).split("/")
    if "packages" in [x.lower() for x in parts[:-1]]:
        i = [x.lower() for x in parts].index("packages")
        pkg = _package_from_folder(parts[i + 1], info.packages) if i + 1 < len(parts) else None
        if pkg and not any(p.id.lower() == pkg[0].lower() for p in info.packages):
            info.packages.append(PackageRef(pkg[0], pkg[1], "HintPath"))
        return Reference(name, "package", hint, f"{pkg[0]}/{pkg[1]}" if pkg else None)
    actual = index.get(rel.lower()) if rel is not None else None
    if actual is None and rel is not None and (root / rel).is_file():
        actual = rel  # e.g. a DLL under bin/, which the index skips
    return Reference(name, "binary", actual or rel or hint, None, actual is not None)


def _project_type(p: ProjectInfo) -> str:
    refs = {r.name.lower() for r in p.references} | {k.id.lower() for k in p.packages}
    ext = {posixpath.splitext(c)[1].lower() for c in p.content}
    guids = set(p.type_guids)
    if GUID_WCF in guids or ".svc" in ext:
        return "wcf-service"
    if guids & GUID_MVC or "system.web.mvc" in refs:
        return "mvc"
    if "system.web.http" in refs:
        return "webapi"
    if ext & {".aspx", ".ascx", ".master"}:
        return "webforms"
    if GUID_WEB_APP in guids:
        return "web"
    if GUID_TEST in guids or any(r.startswith(TEST_REFS) for r in refs):
        return "test"
    if "system.windows.forms" in refs and p.output_type.lower() == "winexe":
        return "winforms"
    if GUID_WPF in guids or "presentationframework" in refs:
        return "wpf"
    if p.output_type.lower() in {"exe", "winexe"}:
        return "console"
    return "library"


def load_projects(root: Path, only: list[str] | None = None) -> list[ProjectInfo]:
    """Every .csproj in the repo (or `only` these), sorted by path."""
    index = repo_index(root)
    paths = (
        only if only is not None else [v for v in index.values() if v.lower().endswith(".csproj")]
    )
    out = []
    for p in sorted(set(paths)):
        if p.lower() in index:
            out.append(parse_project(root, index[p.lower()], index))
        else:
            out.append(
                ProjectInfo(
                    name=posixpath.splitext(posixpath.basename(p))[0],
                    path=p,
                    errors=["listed in the solution but not found"],
                )
            )
    return out


# --------------------------------------------------------------------------- graph


def module_key(repo: str, path: str) -> str:
    return f"{repo}:{path}"


def package_key(ref: Reference | PackageRef) -> str:
    if isinstance(ref, PackageRef):
        return f"nuget:{ref.id.lower()}"
    if ref.kind == "package" and ref.package:
        return f"nuget:{ref.package.split('/')[0].lower()}"
    if ref.kind == "binary":
        return f"binary:{ref.path or ref.name}"
    return f"framework:{ref.name.lower()}"


def to_ir(repo: str, projects: list[ProjectInfo], commit_sha: str | None = None) -> IRGraph:
    """Module + Package nodes; Repo/Module CONTAINS, Module DEPENDS_ON Module / Package."""
    g = IRGraph()
    by_path = {p.path: p for p in projects}
    repo_uid = uid(NodeKind.REPO, repo)
    for p in projects:
        m = Node(
            kind=NodeKind.MODULE,
            key=module_key(repo, p.path),
            name=p.name,
            repo=repo,
            path=p.path,
            line_start=1,
            commit_sha=commit_sha,
            props={
                "assembly": p.name,
                "tfm": p.tfm,
                "sdk_style": p.sdk_style,
                "output_type": p.output_type,
                "project_type": p.project_type,
                "files": len(p.files),
                "content_files": len(p.content),
                "errors": p.errors,
            },
        )
        g.add_node(m)
        g.add_edge(Edge(kind=EdgeKind.CONTAINS, src=repo_uid, dst=m.uid))
        for f in p.files:
            g.add_edge(
                Edge(kind=EdgeKind.CONTAINS, src=m.uid, dst=uid(NodeKind.FILE, file_key(repo, f)))
            )
        for ref in p.project_refs:
            if ref in by_path:
                g.add_edge(
                    Edge(
                        kind=EdgeKind.DEPENDS_ON,
                        src=m.uid,
                        dst=uid(NodeKind.MODULE, module_key(repo, ref)),
                        props={"via": "ProjectReference"},
                    )
                )
        deps: list[tuple[str, str, dict[str, Any]]] = []
        for k in p.packages:
            deps.append(
                (
                    package_key(k),
                    k.id,
                    {"via": k.via, "version": k.version, "package_kind": "nuget"},
                )
            )
        for r in p.references:
            if r.kind == "package":
                continue  # the package (packages.config / HintPath folder) is the dependency
            deps.append(
                (
                    package_key(r),
                    r.name,
                    {"via": "Reference", "package_kind": r.kind, "exists": r.exists},
                )
            )
        for com in p.com_references:
            deps.append((f"com:{com.lower()}", com, {"via": "COMReference", "package_kind": "com"}))
        for key, name, props in deps:
            pkg = Node(
                kind=NodeKind.PACKAGE,
                key=key,
                name=name,
                props={"package_kind": props["package_kind"]},
            )
            g.add_node(pkg)
            g.add_edge(Edge(kind=EdgeKind.DEPENDS_ON, src=m.uid, dst=pkg.uid, props=props))
    return g


# --------------------------------------------------------------------------- semantic plan


@dataclass
class PlanResult:
    plan: dict[str, Any]
    missing_packages: dict[str, list[str]]  # project -> ["Id 1.2.3 (why)", ...]


def semantic_plan(
    projects: list[ProjectInfo],
    *,
    src_root: str,
    packages_dir: Path | None,
    pkgs_root: str = "/pkgs",
    refs_dir: str = "/refs",
) -> PlanResult:
    """The compile plan the sidecar's semantic mode reads (paths as the sidecar sees them)."""
    names = {p.path: p.name for p in projects}
    missing: dict[str, list[str]] = {}
    plans = []
    for p in projects:
        refs: list[dict[str, str | None]] = []
        for k in p.packages:
            d = package_dir(packages_dir, k.id, k.version) if packages_dir else None
            if d is None or packages_dir is None:
                missing.setdefault(p.name, []).append(f"{k.id} {k.version} (not restored)")
                continue
            lib = best_lib(d)
            if lib is None:
                if lib_assemblies(d):  # assemblies, but none a net48 project can use
                    missing.setdefault(p.name, []).append(
                        f"{k.id} {k.version} (no .NET Framework lib)"
                    )
                continue  # else build/tools-only: nothing to reference
            for dll in lib[1]:
                rel = dll.relative_to(packages_dir).as_posix()
                refs.append(
                    {
                        "path": f"{pkgs_root}/{rel}",
                        "origin": "package",
                        "package": f"{k.id}/{k.version}",
                    }
                )
        for r in p.references:
            if r.kind == "binary" and r.exists and r.path:
                refs.append({"path": f"{src_root}/{r.path}", "origin": "binary", "package": None})
        plans.append(
            {
                "name": p.name,
                "path": p.path,
                "files": p.files,
                "references": refs,
                # a reference outside this plan stays by name: the sidecar reports it missing
                "project_refs": [
                    names.get(x, posixpath.splitext(posixpath.basename(x))[0])
                    for x in p.project_refs
                ],
                "defines": p.defines,
            }
        )
    plan = {
        "version": 1,
        "root": src_root,
        "refs_dir": refs_dir,
        "framework": "net48",
        "projects": plans,
    }
    return PlanResult(plan, missing)
