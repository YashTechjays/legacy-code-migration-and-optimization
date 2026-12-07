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
from lma.modeb.login import derive_credentials, link_logins
from lma.modeb.prompts import MODEB_VERSION
from lma.modeb.sources.base import Log, Prepared
from lma.modeb.spec import EndpointSpec, build_spec, endpoints, make_cases, table_columns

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
        cols = table_columns(
            "\n".join(m.resolve(f).read_text(encoding="utf-8")
                      for db in m.databases for f in db.schema_files)
        )  # fmt: skip
        every = []
        for route, script, pat in endpoints(g, repo.name):
            s = build_spec(m.project, repo.name, root, g, route, script, pat)
            code = "\n".join(
                (root / f).read_text(encoding="utf-8", errors="replace") for f in s.files
            )
            s.credentials, s.login_note = derive_credentials(s, code, cols)
            every.append(s)
        link_logins(every)
        wanted = {s.route for s in every if not cfg.only or s.route in cfg.only}
        for s in every:  # the login an endpoint needs is ported with it (dependency first)
            if s.route in wanted and s.login:
                if s.login["route"] not in wanted:
                    log("login_dependency", {"unit": s.route, "login": s.login["route"]})
                wanted.add(s.login["route"])
        specs = []
        for s in sorted(every, key=lambda x: (x.credentials is None, x.route)):
            if s.route not in wanted:
                continue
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
        out = []
        if spec.credentials:
            c = spec.credentials
            out.append(
                f"login endpoint: checks {c['user_input']}/{c['pass_input']} against "
                f"{c['table']}.{c['user_col']}/{c['pass_col']} ({c['hash']}), writes session "
                f"{c['writes_session']}; synthetic users seeded with password lma-pass-<row>"
            )
        if spec.login:
            out.append(
                f"behind the login {spec.login['route']} (session {spec.login['keys']}): "
                "sequence cases log in first, one cookie jar, every step compared"
            )
        if spec.login_note:
            out.append(spec.login_note)
        https = [st["base"] for st in spec.stubs if st.get("scheme") == "https"]
        if https:
            out.append(
                f"HTTPS stubbed for {', '.join(https)} with a throwaway CA made for this run "
                "(trusted only inside the sandbox containers)"
            )
        if spec.static_findings:
            found = spec.static_findings
            out.append(
                f"PHPStan: {len(found)} finding(s) in the endpoint's files: "
                + ", ".join(f"{f['file']}:{f['line']} {f['category']}" for f in found[:8])
            )
        return out
