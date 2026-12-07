"""Rector as a reviewer of PHP upgrade needs (dry run only, never edits code).

Deterministic: no model. Runs `lma-rector:2` (infra/sidecars/rector) with --network none on
a read-only mount and `process --dry-run --output-format=json`. The level sets go up to the
target PHP version (`--to`, default 8.3). The proposed diff is kept under runs/, never
written to the client's checkout.

Each change Rector proposes is a finding (file, line, rule). The rule is classified by a
fixed table (rector_rules.yaml): `removed` (the construct stops working at that PHP version),
`meaning-changed` (it runs but behaves differently), `deprecated`, `modernize` (style
only), `risky-modernize` (applying the change would itself change behaviour), else
`unclassified` (never guessed). `removed` findings bound the legacy runtime (the
environment resolver), `removed` / `meaning-changed` / `deprecated` ones in an endpoint's
files go into the Mode B spec notes.

Files Rector cannot parse are reported as `parse-error` findings and excluded on a re-run
(at most MAX_PASSES), never dropped silently.
"""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
import time
from collections import Counter
from dataclasses import asdict, dataclass, field
from functools import cache
from pathlib import Path
from typing import Any

import yaml

RECTOR_IMAGE = "lma-rector:2"
DEFAULT_TO = "8.3"
TARGETS = (
    "5.3",
    "5.4",
    "5.5",
    "5.6",
    "7.0",
    "7.1",
    "7.2",
    "7.3",
    "7.4",
    "8.0",
    "8.1",
    "8.2",
    "8.3",
    "8.4",
)
MAX_PASSES = 3
TIMEOUT_S = 1800
SKIP_DIRS = ("vendor", "node_modules")
SPEC_KINDS = ("removed", "meaning-changed", "deprecated")

RULES_FILE = Path(__file__).with_name("rector_rules.yaml")


@cache
def rules() -> tuple[dict[str, tuple[str, str, str]], frozenset[str]]:
    """LMA's rule table: short name -> (kind, version, note); and the style-only rules."""
    d = yaml.safe_load(RULES_FILE.read_text(encoding="utf-8"))
    table = {k: (str(v[0]), str(v[1]), str(v[2])) for k, v in d["rules"].items()}
    return table, frozenset(d["modernize"])


@dataclass
class Finding:
    file: str  # repo-relative
    line: int  # 0: Rector gave no line (a change derived from another one)
    rule: str  # short class name, e.g. EregToPregMatchRector
    rule_class: str
    kind: str
    version: str | None  # PHP version where it matters
    note: str


@dataclass
class RectorReport:
    ran: bool
    error: str = ""
    image: str = RECTOR_IMAGE
    to: str = DEFAULT_TO
    skip: list[str] = field(default_factory=list)
    seconds: float = 0.0
    files_scanned: int = 0
    files_changed: int = 0
    findings: list[Finding] = field(default_factory=list)
    excluded: list[dict[str, Any]] = field(default_factory=list)  # unparsable: file, line, msg
    diffs: dict[str, str] = field(default_factory=dict)  # file -> unified diff (never applied)

    @property
    def counts(self) -> dict[str, int]:
        return dict(Counter(f.kind for f in self.findings).most_common())

    def by_rule(self) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        for f in self.findings:
            r = out.setdefault(
                f.rule, {"kind": f.kind, "version": f.version, "changes": 0, "files": set()}
            )
            r["changes"] += 1
            r["files"].add(f.file)
        return {
            k: {**v, "files": len(v["files"])}
            for k, v in sorted(out.items(), key=lambda kv: -int(kv[1]["changes"]))
        }

    def by_file(self) -> dict[str, list[dict[str, Any]]]:
        out: dict[str, list[dict[str, Any]]] = {}
        for f in self.findings:
            out.setdefault(f.file, []).append(
                {"line": f.line, "rule": f.rule, "kind": f.kind, "version": f.version}
            )
        return out

    def for_files(
        self, files: list[str], *, kinds: tuple[str, ...] = SPEC_KINDS, limit: int = 40
    ) -> list[Finding]:
        """Findings in `files`, most severe kind first, one per (file, line, rule)."""
        want, seen, out = set(files), set(), []
        for f in sorted(
            self.findings, key=lambda f: kinds.index(f.kind) if f.kind in kinds else 99
        ):
            key = (f.file, f.line, f.rule)
            if f.file in want and f.kind in kinds and key not in seen:
                seen.add(key)
                out.append(f)
        return out[:limit]

    def runtime_bound(self) -> tuple[str | None, list[Finding]]:
        """The oldest version where some construct of the code was removed: the legacy
        runtime must be older (exclusive upper bound), with the findings as evidence."""
        removed = [f for f in self.findings if f.kind == "removed" and f.version]
        if not removed:
            return None, []
        lowest = min(removed, key=lambda f: _ver(f.version or "99"))
        v = lowest.version
        return v, [f for f in removed if f.version == v]

    def unified_diff(self) -> str:
        return "".join(self.diffs[f] for f in sorted(self.diffs))

    def as_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d.pop("diffs")
        d["counts"] = self.counts
        d["by_rule"] = self.by_rule()
        d["by_file"] = self.by_file()
        bound, ev = self.runtime_bound()
        d["runtime_bound"] = {
            "below": bound,
            "evidence": [f"{f.file}:{f.line} {f.rule}" for f in ev[:20]],
        }
        return d


def _ver(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in v.split(".") if x.isdigit())


def classify(rule_class: str) -> tuple[str, str | None, str]:
    """(kind, version, note) for a Rector rule class; unknown rules are `unclassified`."""
    short = rule_class.rsplit("\\", 1)[-1]
    table, modernize = rules()
    if short in table:
        return table[short]
    m = re.search(r"\\Php(\d)(\d)\\", rule_class)
    version = f"{m.group(1)}.{m.group(2)}" if m else None
    if short in modernize:
        return "modernize", version, "style only; same behaviour"
    return "unclassified", version, "not in LMA's rule table: read the diff"


def php_set_arg(to: str) -> str:
    if to not in TARGETS:
        raise ValueError(f"--to must be one of {', '.join(TARGETS)}")
    return "php" + to.replace(".", "")


def config(to: str, skip: list[str], excluded: list[str]) -> str:
    """rector.php: level sets up to `to`; skipped rules (class names) and unparsable files."""
    skips = [f"'/src/{f}'" for f in excluded] + [f"'*/{d}/*'" for d in SKIP_DIRS]
    for s in skip:
        if not re.fullmatch(r"[A-Za-z0-9_\\]+", s):
            raise ValueError(f"not a Rector rule class: {s!r}")
        skips.append(f"\\{s.lstrip(chr(92))}::class")
    return (
        "<?php\n\nuse Rector\\Config\\RectorConfig;\n\n"
        "return RectorConfig::configure()\n"
        "    ->withPaths(['/src'])\n"
        f"    ->withSkip([{', '.join(skips)}])\n"
        f"    ->withPhpSets({php_set_arg(to)}: true)\n"
        "    ->withCache('/tmp/rector-cache');\n"
    )


def _docker(root: Path, cfg: Path, image: str) -> dict[str, Any]:
    cmd = [
        "docker",
        "run",
        "--rm",
        "--pull",
        "never",
        "--network",
        "none",
        "--read-only",
        "--tmpfs",
        "/tmp:size=1g",  # noqa: S108
        "-v",
        f"{root}:/src:ro",
        "-v",
        f"{cfg}:/cfg/rector.php:ro",
        image,
        "process",
        "--dry-run",
        "--output-format=json",
        "--no-progress-bar",
        "--config",
        "/cfg/rector.php",
    ]
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT_S, check=False)  # noqa: S603
    try:
        data: dict[str, Any] = json.loads(out.stdout)
    except json.JSONDecodeError as e:
        raise RuntimeError((out.stderr or out.stdout or "no output").strip()[-400:]) from e
    return data


def rel(path: str) -> str:
    return path.removeprefix("/").removeprefix("src/")


def _git_diff(file: str, diff: str) -> str:
    body = re.sub(r"\A--- Original\n\+\+\+ New\n", "", diff)
    return f"--- a/{file}\n+++ b/{file}\n{body}" + ("" if body.endswith("\n") else "\n")


def parse_output(data: dict[str, Any], rep: RectorReport) -> list[str]:
    """Fill findings and diffs from Rector's JSON; returns newly unparsable files."""
    bad: list[str] = []
    for e in data.get("errors") or []:
        f = rel(str(e.get("file") or ""))
        if not f or any(x["file"] == f for x in rep.excluded):
            continue
        rep.excluded.append(
            {"file": f, "line": int(e.get("line") or 0), "message": str(e.get("message"))[:300]}
        )
        rep.findings.append(
            Finding(
                f,
                int(e.get("line") or 0),
                "parse",
                "",
                "parse-error",
                None,
                str(e.get("message"))[:300],
            )
        )
        bad.append(f)
    if bad:
        return bad
    for fd in data.get("file_diffs") or []:
        f = rel(str(fd["file"]))
        rep.diffs[f] = _git_diff(f, str(fd.get("diff") or ""))
        changes = fd.get("changes") or [{"rector": r, "line": 0} for r in fd["applied_rectors"]]
        for c in changes:
            kind, version, note = classify(str(c["rector"]))
            rep.findings.append(
                Finding(
                    f,
                    max(int(c.get("line") or 0), 0),
                    str(c["rector"]).rsplit("\\", 1)[-1],
                    str(c["rector"]),
                    kind,
                    version,
                    note,
                )
            )
    return []


def count_php(root: Path) -> int:
    return sum(
        1
        for p in root.rglob("*.php")
        if p.is_file() and not set(SKIP_DIRS) & set(p.relative_to(root).parts[:-1])
    )


def run_rector(
    root: Path, *, to: str = DEFAULT_TO, skip: list[str] | None = None, image: str = RECTOR_IMAGE
) -> RectorReport:
    """Dry-run Rector over the repo at `root` (read-only). Never raises: errors go in the
    report. Never writes inside `root`."""
    root = root.resolve()
    rep = RectorReport(False, image=image, to=to, skip=list(skip or []))
    t0 = time.perf_counter()
    try:
        cfg_text = config(to, rep.skip, [])
        with tempfile.TemporaryDirectory(prefix="lma-rector-") as tmp:
            cfg = Path(tmp) / "rector.php"
            for _ in range(MAX_PASSES):
                cfg.write_text(cfg_text, encoding="utf-8")
                rep.diffs.clear()
                rep.findings = [f for f in rep.findings if f.kind == "parse-error"]
                bad = parse_output(_docker(root, cfg, image), rep)
                if not bad:
                    break
                cfg_text = config(to, rep.skip, [x["file"] for x in rep.excluded])
            else:
                rep.error = f"still unparsable files after {MAX_PASSES} passes"
    except (OSError, subprocess.SubprocessError, RuntimeError, ValueError) as e:
        rep.error = f"Rector did not run: {str(e)[:300]}"
        rep.seconds = round(time.perf_counter() - t0, 1)
        return rep
    rep.ran = not rep.error
    rep.files_scanned = count_php(root)
    rep.files_changed = len(rep.diffs)
    rep.seconds = round(time.perf_counter() - t0, 1)
    return rep


def load_report(path: Path) -> RectorReport | None:
    """A report saved by `lma rector` (runs/rector-<project>-<repo>.json), or None."""
    if not path.is_file():
        return None
    d = json.loads(path.read_text(encoding="utf-8"))
    rep = RectorReport(bool(d.get("ran")), d.get("error", ""), to=d.get("to", DEFAULT_TO))
    rep.findings = [Finding(**f) for f in d.get("findings", [])]
    rep.excluded = d.get("excluded", [])
    return rep
