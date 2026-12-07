"""Resolve each repo to a runnable environment, or say honestly why it cannot run.

Fallback ladder (CLAUDE.md), first rung that applies wins:
  1 exact        the catalogue has a runtime inside the detected version range
  2 nearest      nearest catalogue version + a bounded repair loop (flagged)
  3 stand-ins    runs, with external services mocked / a synthetic database
  4 client-only  needs the client's environment (e.g. Windows for .NET Framework)
  5 read-only    nothing runs; analysis only (low confidence for runtime facts)

Labels: fully runs | runs with stand-ins | client only | read only.
A recipe that passed its smoke test is saved in `workspaces/_catalogue/recipes.json`
(the reusable runtime catalogue), with the smoke test's output summary.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from functools import cache
from pathlib import Path
from typing import Any

import yaml

from lma.envresolver.detect import RuntimeProfile, UpgradeBound, detect_dotnet, detect_php
from lma.ingest.manifest import Manifest, RepoSpec

CATALOGUE = Path(__file__).with_name("catalogue.yaml")
RECIPES = Path(__file__).with_name("recipes")
LABELS = ("fully runs", "runs with stand-ins", "client only", "read only")


@cache
def catalogue() -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load(CATALOGUE.read_text(encoding="utf-8"))
    return data


def _ver(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in v.split(".") if x.isdigit())


@dataclass
class Resolution:
    repo: str
    profile: dict[str, Any]
    rung: int
    rung_name: str
    label: str
    image: str | None = None
    recipe: str | None = None
    stand_ins: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    smoke: dict[str, Any] | None = None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def pick_php(prof: RuntimeProfile) -> tuple[str | None, bool]:
    """Oldest catalogue version inside [min, max): closest to the legacy era the code was
    written for (the production version is a client-checklist item). Else the nearest
    version, flagged for a repair loop."""
    versions = sorted(catalogue()["php"], key=_ver)
    lo = _ver(prof.min_version or "5.3")
    hi = _ver(prof.max_version) if prof.max_version else None
    inside = [v for v in versions if _ver(v) >= lo and (hi is None or _ver(v) < hi)]
    if inside:
        return inside[0], True
    if not versions:
        return None, False
    nearest = min(versions, key=lambda v: abs(_ver(v)[0] - lo[0]) * 10 + abs(_ver(v)[1] - lo[1]))
    return nearest, False


def rector_bounds(report_file: Path) -> list[UpgradeBound]:
    """Upper bounds from a saved `lma rector` report (runs/rector-<project>-<repo>.json):
    the `removed` findings at the lowest version (none if there is no report)."""
    from lma.adapters.php.rector import load_report

    rep = load_report(report_file)
    if rep is None:
        return []
    ver, ev = rep.runtime_bound()
    return [(ver, f.file, f.line, f.note) for f in ev[:10]] if ver else []


def resolve_repo(
    spec: RepoSpec,
    root: Path,
    upgrade_bounds: list[UpgradeBound] | None = None,
    *,
    windows_host: str | None = None,
) -> Resolution:
    """`windows_host`: the configured Windows host's label (lma.winhost), or None. Only
    .NET Framework repos use it; without it they stay "client only" as before."""
    if spec.language == "php":
        prof = detect_php(spec.name, root, upgrade_bounds)
        ver, exact = pick_php(prof)
        stand = [_stand_in(e) for e in prof.externals]
        if ver is None:
            return Resolution(
                spec.name,
                prof.as_dict(),
                5,
                "read-only",
                "read only",
                notes=["no PHP runtime in the catalogue"],
            )
        entry = catalogue()["php"][ver]
        missing_ext = sorted(set(prof.extensions) - set(entry.get("extensions", [])))
        notes = [
            f"PHP {prof.min_version} <= v"
            + (f" < {prof.max_version}" if prof.max_version else "")
            + f": catalogue {ver}"
        ]
        if missing_ext:
            notes.append(f"extensions not in the recipe: {', '.join(missing_ext)}")
        rung, name = (1, "exact") if exact and not missing_ext else (2, "nearest")
        if not exact:
            notes.append(
                "no catalogue version inside the range: nearest version, repair loop needed"
            )
        label = "runs with stand-ins" if stand else "fully runs"
        if stand and rung == 1:
            rung, name = 3, "stand-ins"
        return Resolution(
            spec.name,
            prof.as_dict(),
            rung,
            name,
            label,
            entry["image"],
            entry.get("recipe"),
            stand,
            notes,
        )
    if spec.language == "dotnet":
        prof = detect_dotnet(spec.name, root)
        if prof.runtime == "netfx" and windows_host:
            e = catalogue()["dotnet"]["netfx"]
            return Resolution(
                spec.name,
                prof.as_dict(),
                1,
                "exact",
                "fully runs",
                e["image"],
                notes=[
                    f"on the Windows host ({windows_host}): MSBuild, vstest and IIS on "
                    "Windows Server 2022, one VM per run, deleted afterwards (D25); "
                    "no smoke test is recorded for it here"
                ],
            )
        if prof.runtime == "netfx":
            e = catalogue()["dotnet"]["netfx"]
            return Resolution(
                spec.name,
                prof.as_dict(),
                4,
                "client-only",
                "client only",
                e["image"],
                notes=[
                    ".NET Framework builds and runs only on Windows; no Windows "
                    "build host is configured (open decision). The legacy side "
                    "is read, not run; the migrated side runs on .NET 10."
                ],
            )
        if prof.runtime == "netcore":
            core = core_entry(prof.versions_seen)
            if core is not None:
                return Resolution(
                    spec.name,
                    prof.as_dict(),
                    1,
                    "exact",
                    "fully runs",
                    core[1]["image"],
                    notes=[
                        f"pinned .NET {core[0]} SDK (build) and {core[1].get('runtime')} "
                        "(run), on Linux"
                    ],
                )
            e = catalogue()["dotnet"]["10.0"]
            return Resolution(
                spec.name,
                prof.as_dict(),
                2,
                "nearest",
                "fully runs",
                e["image"],
                notes=[
                    "out-of-support .NET: built with the .NET 10 SDK (multi-targeting "
                    "may need a repair loop)"
                ],
            )
        return Resolution(
            spec.name,
            prof.as_dict(),
            5,
            "read-only",
            "read only",
            notes=["no project files with a target framework"],
        )
    return Resolution(
        spec.name,
        {"repo": spec.name, "language": spec.language},
        5,
        "read-only",
        "read only",
        notes=[f"no runtime catalogue for {spec.language}"],
    )


def core_entry(versions: list[str]) -> tuple[str, dict[str, str]] | None:
    """The catalogue entry for a .NET Core / 5+ target framework (net8.0 -> "8.0") that has
    a runtime image, or None. With several target frameworks the highest one wins."""
    found = []
    for t in versions:
        m = re.fullmatch(r"net(?:coreapp)?(\d+)\.(\d+)", t)
        if not m:
            continue
        e = catalogue()["dotnet"].get(f"{m.group(1)}.{m.group(2)}")
        if isinstance(e, dict) and e.get("runtime"):
            found.append((_ver(f"{m.group(1)}.{m.group(2)}"), f"{m.group(1)}.{m.group(2)}", e))
    if not found:
        return None
    _, v, e = max(found, key=lambda x: x[0])
    return v, e


def _stand_in(e: dict[str, str]) -> str:
    kind = e["kind"]
    if kind == "database":
        return f"database {e['name']} -> MariaDB container with the schema + synthetic rows"
    if kind == "http":
        return f"HTTP {e['name']} -> recorded stub (or the migrated service)"
    if kind == "mail":
        return "mail() -> captured, not sent"
    if kind == "file":
        return f"file {e['name']} -> temporary folder"
    return f"{kind} {e['name']} -> stub"


def image_present(image: str) -> bool:
    if shutil.which("docker") is None:
        return False
    out = subprocess.run(  # noqa: S603 - fixed docker argv
        ["docker", "image", "inspect", image],  # noqa: S607
        capture_output=True,
        timeout=60,
        check=False,
    )
    return out.returncode == 0


def build_recipe(res: Resolution) -> str | None:
    """`docker build` the recipe (network: base image + packages). Returns an error or None."""
    if not res.recipe or not res.image:
        return "no recipe"
    out = subprocess.run(  # noqa: S603 - fixed docker argv
        ["docker", "build", "-q", "-t", res.image, "-f", str(RECIPES / res.recipe), str(RECIPES)],  # noqa: S607
        capture_output=True,
        text=True,
        timeout=1800,
        check=False,
    )
    return None if out.returncode == 0 else (out.stderr or out.stdout)[-800:]


def smoke_php(res: Resolution, root: Path) -> dict[str, Any]:
    """`php -v` and `php -l` on every PHP file, repo mounted read-only, no network."""
    if not res.image:
        return {"ok": False, "php": "", "lint_errors": ["no image"], "at": ""}
    script = (
        "php -r 'echo PHP_VERSION;' && echo && find /src -name '*.php' -not -path '*/vendor/*' "
        "-print0 | xargs -0 -n1 php -l 2>&1 | grep -v '^No syntax errors' || true"
    )
    out = subprocess.run(  # noqa: S603
        [  # noqa: S607
            "docker",
            "run",
            "--rm",
            "--pull",
            "never",
            "--network",
            "none",
            "-v",
            f"{root.resolve()}:/src:ro",
            res.image,
            "sh",
            "-c",
            script,
        ],
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    lines = [ln for ln in out.stdout.splitlines() if ln.strip()]
    version = lines[0] if lines else ""
    errors = [ln for ln in lines[1:] if "error" in ln.lower()]
    return {
        "ok": out.returncode == 0 and not errors and bool(version),
        "php": version,
        "lint_errors": errors[:20],
        "at": datetime.now(UTC).isoformat(timespec="seconds"),
    }


def save_recipe(root: Path, res: Resolution) -> None:
    path = root / "_catalogue" / "recipes.json"
    data = json.loads(path.read_text()) if path.is_file() else {"recipes": {}}
    key = f"{res.profile.get('language')}:{res.image}"
    data["recipes"][key] = {
        "image": res.image,
        "recipe": res.recipe,
        "smoke": res.smoke,
        "extensions": res.profile.get("extensions", []),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, sort_keys=True))


def resolve_project(
    m: Manifest,
    *,
    build: bool = False,
    smoke: bool = True,
    windows_host: str | None = None,
    rector_dir: Path | None = None,
) -> list[Resolution]:
    """`rector_dir`: where `lma rector` saved its reports; their `removed` findings bound the
    PHP runtime from above (as evidence)."""
    out = []
    for spec in m.repos:
        root = m.repo_root(spec)
        if not root.is_dir():
            out.append(
                Resolution(
                    spec.name,
                    {"repo": spec.name},
                    5,
                    "read-only",
                    "read only",
                    notes=[f"{root} missing: run `lma fetch`"],
                )
            )
            continue
        bounds = (
            rector_bounds(rector_dir / f"rector-{m.project}-{spec.name}.json")
            if rector_dir is not None and spec.language == "php"
            else None
        )
        res = resolve_repo(spec, root, bounds, windows_host=windows_host)
        if res.image and res.recipe and not image_present(res.image):
            if build:
                err = build_recipe(res)
                if err:
                    res.notes.append(f"recipe build failed: {err[-300:]}")
            else:
                res.notes.append(f"image {res.image} not built: `lma env <target> --build`")
        if (
            smoke
            and res.profile.get("language") == "php"
            and res.image
            and image_present(res.image)
        ):
            res.smoke = smoke_php(res, root)
            if res.smoke["ok"]:
                save_recipe(m.workspace_root, res)
            else:
                res.notes.append("smoke test failed: " + "; ".join(res.smoke["lint_errors"][:3]))
                res.rung, res.rung_name = (
                    max(res.rung, 2),
                    "nearest" if res.rung <= 2 else res.rung_name,
                )
        out.append(res)
    return out


def render_env(project: str, rs: list[Resolution]) -> str:
    out = [
        f"# Environments: {project}",
        "",
        "| Repo | Language | Detected | Rung | Label | Image | Stand-ins |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rs:
        p = r.profile
        det = p.get("runtime", "?")
        if p.get("min_version"):
            det += f" >= {p['min_version']}" + (
                f" < {p['max_version']}" if p.get("max_version") else ""
            )
        out.append(
            f"| {r.repo} | {p.get('language', '?')} | {det} | {r.rung} {r.rung_name} | "
            f"**{r.label}** | {r.image or '-'} | {len(r.stand_ins)} |"
        )
    for r in rs:
        out += ["", f"## {r.repo}", ""]
        out += [f"- {n}" for n in r.notes]
        out += [f"- stand-in: {s}" for s in r.stand_ins]
        for e in r.profile.get("evidence", [])[:12]:
            out.append(f"- evidence: `{e['path']}:{e['line']}` {e['what']}")
        if r.smoke:
            out.append(f"- smoke: {'passed' if r.smoke['ok'] else 'FAILED'} (PHP {r.smoke['php']})")
    return "\n".join(out) + "\n"
