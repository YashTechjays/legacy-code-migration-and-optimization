"""PHP source adapter (B3 PHP -> FastAPI): rewrite-rule endpoints, superglobal inputs,
PHPStan findings and type-juggling cases, recorded on the resolved PHP runtime."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar

from lma.adapters.php.phpstan import run_phpstan
from lma.envresolver.resolve import resolve_repo
from lma.ingest.manifest import Manifest, RepoSpec
from lma.ir import IRGraph
from lma.modeb.harness import PhpRuntime
from lma.modeb.prompts import MODEB_VERSION
from lma.modeb.sources.base import Log, Prepared
from lma.modeb.spec import EndpointSpec, build_spec, endpoints, make_cases

if TYPE_CHECKING:
    from lma.modeb.run import ModeBConfig


class PhpSource:
    code = "B3"
    path_label = "B3 PHP -> FastAPI"
    profile = "modeb"
    prompt_version = MODEB_VERSION
    tests_note = "the legacy PHP code has no tests"
    strict = False
    skeleton: ClassVar[dict[str, str]] = {}

    def prepare(
        self, m: Manifest, repo: RepoSpec, root: Path, g: IRGraph, cfg: ModeBConfig, log: Log
    ) -> Prepared:
        res = resolve_repo(repo, root)
        if res.image is None or res.profile.get("language") != "php":
            raise ValueError(f"{repo.name}: no PHP runtime resolved ({res.label})")
        stan = run_phpstan(root) if cfg.phpstan else None
        if stan is not None:
            log("phpstan", {"ran": stan.ran, "counts": stan.counts, "error": stan.error})
        specs = []
        for route, script, pat in endpoints(g, repo.name):
            if cfg.only and route not in cfg.only:
                continue
            s = build_spec(m.project, repo.name, root, g, route, script, pat)
            if stan is not None and stan.ran:
                s.static_findings = [asdict(f) for f in stan.for_files(s.files)]
            s.cases = make_cases(s)
            specs.append(s)
        env = {v: "lma-stand-in" for v in res.profile.get("env_vars", [])}
        report: dict[str, Any] = {
            "phpstan": (
                {
                    "ran": stan.ran,
                    "error": stan.error,
                    "seconds": stan.seconds,
                    "counts": stan.counts,
                    "excluded": stan.excluded,
                    "level": stan.level,
                }
                if stan is not None
                else {"ran": False, "error": "switched off (--no-phpstan)"}
            )
        }
        return Prepared(
            specs,
            PhpRuntime(res.image, root, env),
            {"image": res.image, "label": res.label, "rung": res.rung_name},
            report,
        )

    def guards(self, spec: EndpointSpec, code: str) -> list[str]:
        return []

    def notes(self, spec: EndpointSpec) -> list[str]:
        if not spec.static_findings:
            return []
        found = spec.static_findings
        return [
            f"PHPStan: {len(found)} finding(s) in the endpoint's files: "
            + ", ".join(f"{f['file']}:{f['line']} {f['category']}" for f in found[:8])
        ]
