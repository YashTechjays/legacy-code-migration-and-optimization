"""PHPStan (with the strict rules) on a legacy PHP repo, in Docker, offline (D25).

Deterministic static analysis: no model. Runs `lma-phpstan:2` (infra/sidecars/phpstan)
with --network none on a read-only mount. Findings are grouped into categories; the ones
about PHP type juggling feed the Mode B endpoint spec and add edge-value test cases.

A file PHPStan cannot parse (PHP 5 syntax removed in PHP 8, such as `$s{0}`) stops the
whole analysis, so it is excluded and re-run (at most MAX_PASSES times); excluded files
are reported as `parse-error` findings, never dropped silently.
"""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
import time
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

PHPSTAN_IMAGE = "lma-phpstan:2"
STRICT_RULES = "/composer/vendor/phpstan/phpstan-strict-rules/rules.neon"
LEVEL = 3
MAX_PASSES = 5
TIMEOUT_S = 900

JUGGLING = {
    "loose-comparison",
    "truthiness",
    "empty",
    "short-ternary",
    "non-strict-call",
    "switch-loose",
}
_REMOVED = re.compile(
    r"Function (mysql_\w+|ereg\w*|eregi\w*|split|spliti|each|create_function|"
    r"call_user_method\w*|set_magic_quotes_runtime|magic_quotes_runtime) not found"
)


@dataclass
class Finding:
    file: str  # repo-relative
    line: int
    rule: str  # PHPStan identifier, e.g. equal.notAllowed
    category: str
    message: str


@dataclass
class PhpstanReport:
    ran: bool
    error: str = ""
    image: str = PHPSTAN_IMAGE
    level: int = LEVEL
    seconds: float = 0.0
    files_with_findings: int = 0
    findings: list[Finding] = field(default_factory=list)
    excluded: list[str] = field(default_factory=list)  # unparsable files

    @property
    def counts(self) -> dict[str, int]:
        return dict(Counter(f.category for f in self.findings).most_common())

    def for_files(self, files: list[str], *, limit: int = 60) -> list[Finding]:
        want = set(files)
        hits = [f for f in self.findings if f.file in want and f.category != "other"]
        return hits[:limit]

    def as_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["counts"] = self.counts
        d["findings"] = d["findings"][:500]
        return d


def category(rule: str, message: str) -> str:
    if rule in ("equal.notAllowed", "notEqual.notAllowed"):
        return "loose-comparison"
    if rule.endswith("NotBoolean") or rule.endswith(".condNotBoolean"):
        return "truthiness"
    if rule == "empty.notAllowed":
        return "empty"
    if rule == "ternary.shortNotAllowed":
        return "short-ternary"
    if rule == "function.strict":
        return "non-strict-call"
    if rule.startswith("switch.") or "switch" in rule:
        return "switch-loose"
    if rule.endswith(".dynamicName"):
        return "dynamic-name"
    if rule == "function.notFound" and _REMOVED.search(message):
        return "removed-api"
    if rule == "phpstan.parse":
        return "parse-error"
    return "other"


def _config(excluded: list[str]) -> str:
    lines = [
        "includes:",
        f"  - {STRICT_RULES}",
        "parameters:",
        f"  level: {LEVEL}",
        "  reportUnmatchedIgnoredErrors: false",
        "  tmpDir: /tmp/phpstan",
    ]
    if excluded:
        lines += ["  excludePaths:", "    analyseAndScan:"]
        lines += [f"      - /src/{f}" for f in excluded]
    return "\n".join(lines) + "\n"


def _docker(root: Path, cfg: Path, image: str) -> dict[str, Any]:
    cmd = [
        "docker", "run", "--rm", "--pull", "never", "--network", "none", "--read-only",
        "--tmpfs", "/tmp:size=1g", "-v", f"{root}:/src:ro", "-v", f"{cfg}:/cfg/lma.neon:ro",  # noqa: S108
        image, "analyse", "-c", "/cfg/lma.neon", "--memory-limit=2G",
        "--error-format=json", "--no-progress", "/src",
    ]  # fmt: skip
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT_S, check=False)  # noqa: S603
    try:
        data: dict[str, Any] = json.loads(out.stdout)
    except json.JSONDecodeError as e:
        raise RuntimeError((out.stderr or out.stdout or "no output").strip()[-400:]) from e
    return data


def run_phpstan(root: Path, image: str = PHPSTAN_IMAGE) -> PhpstanReport:
    """Analyse the whole repo at `root` (read-only). Never raises: errors go in the report."""
    root = root.resolve()
    rep = PhpstanReport(False, image=image)
    t0 = time.perf_counter()
    excluded: list[str] = []
    try:
        with tempfile.TemporaryDirectory(prefix="lma-phpstan-") as tmp:
            cfg = Path(tmp) / "lma.neon"
            data: dict[str, Any] = {}
            for _ in range(MAX_PASSES):
                cfg.write_text(_config(excluded), encoding="utf-8")
                data = _docker(root, cfg, image)
                bad = sorted(
                    _rel(f)
                    for f, v in data.get("files", {}).items()
                    if any(m.get("identifier") == "phpstan.parse" for m in v["messages"])
                )
                if not bad:
                    break
                for f in bad:
                    v = data["files"][f"/src/{f}"]
                    first = v["messages"][0]
                    rep.findings.append(
                        Finding(f, int(first.get("line") or 0), "phpstan.parse", "parse-error",
                                first.get("message", "")[:300])
                    )  # fmt: skip
                excluded += bad
            else:
                rep.error = f"still unparsable files after {MAX_PASSES} passes"
    except (OSError, subprocess.SubprocessError, RuntimeError) as e:
        rep.error = f"PHPStan did not run: {str(e)[:300]}"
        rep.seconds = round(time.perf_counter() - t0, 1)
        return rep
    rep.ran, rep.excluded = True, excluded
    for f, v in data.get("files", {}).items():
        for m in v["messages"]:
            rule = m.get("identifier") or "unknown"
            msg = m.get("message", "")
            rep.findings.append(
                Finding(_rel(f), int(m.get("line") or 0), rule, category(rule, msg), msg[:300])
            )
    rep.files_with_findings = len({f.file for f in rep.findings})
    rep.seconds = round(time.perf_counter() - t0, 1)
    return rep


def _rel(path: str) -> str:
    return path.removeprefix("/src/")
