"""Per-report freshness policy for the optimization ladder steps (c)-(f).

The client signs the policy off (CLAUDE.md "Optimization track", 4). A report counts as
signed off only when its `signoff` block carries an Ed25519 signature that verifies
against a signer registered in the workspace manifest (`freshness_signers`) AND over the
policy fields in use (lma/optimize/signoff.py). Until then the serving steps (cache,
pre-generation) are measured on the sandbox but never recommended. The agent never signs.

File format (YAML):

    reports:
      monthly_revenue:
        freshness: max_staleness      # real_time | max_staleness | daily
        max_staleness_s: 300          # max_staleness only
        vary_by: [tenant, role, user] # cache / blob scope; all three unless signed off
        target_ms: 500                # per-request latency the client wants
        async_over_ms: 10000          # run as an async job above this p95
        approved_by: ""               # informational only: approves nothing
        approved_on: ""               # informational only
        info: {...}                   # informational (from `lma policy draft`), not signed
        signoff:                      # written by `lma policy sign` on the client side
          signer: Jane Doe (Finance)
          signed_on: 2026-12-08
          signature: <base64>

Files written before signatures existed load unchanged and count as unsigned.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import yaml

from lma.optimize import signoff as so

MODES = ("real_time", "max_staleness", "daily")
SCOPE_DIMS = ("tenant", "role", "user")
DAY_S = 86_400


class PolicyError(ValueError):
    pass


@dataclass
class FreshnessPolicy:
    report: str
    freshness: str = "real_time"
    max_staleness_s: int = 0
    vary_by: list[str] = field(default_factory=lambda: list(SCOPE_DIMS))
    target_ms: float | None = None
    async_over_ms: float = 10_000.0
    approved_by: str = ""  # informational only (free text approves nothing)
    approved_on: str = ""  # informational only
    info: dict[str, Any] | None = None  # informational, not signed
    signoff: dict[str, Any] | None = None  # the raw signoff block from the file
    source: str | None = None  # file the policy came from; None = built-in default
    status: so.SignoffStatus | None = None  # set by load_policy; None = not verified

    @property
    def approved(self) -> bool:
        """True only for a verified signature over this policy (see load_policy)."""
        return self.status is not None and self.status.approved

    def fields(self) -> dict[str, Any]:
        """The fields a signature covers."""
        return {k: getattr(self, k) for k in so.SIGNED_FIELDS}

    @property
    def staleness_s(self) -> int:
        """How old a served result may be. 0 = must be live (no cache, no pre-generation)."""
        if self.freshness == "daily":
            return DAY_S
        if self.freshness == "max_staleness":
            return self.max_staleness_s
        return 0

    def as_of(self, now_epoch: int) -> int:
        """The instant a cached / pre-generated result is computed for: the start of the
        staleness bucket that contains `now`. Everybody inside one bucket gets the result
        as of the same instant, and that result is identical to the legacy SQL run with
        its clock pinned to that instant."""
        s = self.staleness_s
        return now_epoch if s <= 0 else now_epoch - now_epoch % s

    def allows(self, step: str) -> tuple[bool, str]:
        """Whether the policy permits a ladder step at all (sign-off is separate)."""
        if step in ("cache", "pre_generate") and self.staleness_s <= 0:
            return False, f"freshness is {self.freshness}: results must be live"
        if step == "pre_generate" and self.staleness_s < 3600:
            return False, (
                f"staleness {self.staleness_s} s is too short for scheduled pre-generation "
                "(needs >= 1 h)"
            )
        return True, f"freshness {self.freshness}, staleness {self.staleness_s} s"

    def as_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["status"] = self.status.as_dict() if self.status else None
        return d | {"approved": self.approved, "staleness_s": self.staleness_s}


def _validate_fields(p: FreshnessPolicy) -> FreshnessPolicy:
    if p.freshness not in MODES:
        raise PolicyError(f"{p.report}: freshness must be one of {', '.join(MODES)}")
    if p.freshness == "max_staleness" and p.max_staleness_s <= 0:
        raise PolicyError(f"{p.report}: max_staleness needs max_staleness_s > 0")
    bad = [d for d in p.vary_by if d not in SCOPE_DIMS]
    if bad:
        raise PolicyError(f"{p.report}: unknown vary_by {bad}; allowed {list(SCOPE_DIMS)}")
    for k in ("target_ms", "async_over_ms"):
        v = getattr(p, k)
        if v is not None and (not isinstance(v, int | float) or not math.isfinite(v) or v <= 0):
            raise PolicyError(f"{p.report}: {k} must be a positive number")
    return p


def read_entries(path: Path) -> dict[str, Any]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    reports = raw.get("reports") if isinstance(raw, dict) else None
    if reports is not None and not isinstance(reports, dict):
        raise PolicyError(f"{path}: `reports` must be a mapping")
    return dict(reports or {})


def parse_entry(report: str, entry: Mapping[str, Any], source: str | None) -> FreshnessPolicy:
    """One report entry -> policy, fields checked; no approval decided here."""
    known = set(FreshnessPolicy.__dataclass_fields__) - {"report", "source", "status"}
    unknown = sorted(set(entry) - known)
    if unknown:
        raise PolicyError(f"{report}: unknown policy keys {unknown}")
    vals: dict[str, Any] = dict(entry)
    for k in ("approved_by", "approved_on"):
        vals[k] = str(vals.get(k) or "")
    if "vary_by" in vals and not isinstance(vals["vary_by"], list):
        raise PolicyError(f"{report}: vary_by must be a list")
    return _validate_fields(FreshnessPolicy(report, **vals, source=source))


def load_policy(
    path: Path | None,
    report: str,
    *,
    project: str = "",
    signers: Iterable[so.SignerLike] = (),
) -> FreshnessPolicy:
    """The policy for one report, with its sign-off verified against the registered
    signers. No file or no entry -> real-time, unapproved (the safe default: nothing is
    served from a cache or a blob). Narrowing vary_by below tenant+role+user without a
    verified signature is refused."""
    if path is None or not path.is_file():
        p = FreshnessPolicy(report)
        p.status = so.SignoffStatus(so.NO_ENTRY, "no policy file")
        return p
    entry = read_entries(path).get(report)
    if not isinstance(entry, dict):
        p = FreshnessPolicy(report, source=str(path))
        p.status = so.SignoffStatus(so.NO_ENTRY, f"{report} is not in the policy file")
        return p
    p = parse_entry(report, entry, str(path))
    try:
        p.status = so.verify(project, report, p.fields(), p.signoff, list(signers))
    except so.SignoffError as e:
        p.status = so.SignoffStatus(so.MALFORMED, str(e))
    if not p.approved and set(p.vary_by) != set(SCOPE_DIMS):
        raise PolicyError(
            f"{report}: narrowing vary_by below tenant+role+user needs a verified client "
            f"signature ({p.status.state}: {p.status.detail})"
        )
    return p
