"""Windows host settings, read from `.env` / the environment (names in .env.example)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from lma.config import Settings

if TYPE_CHECKING:
    from lma.winhost.base import WindowsHost
    from lma.winhost.runner import Runner

PROVIDERS = ("gcp",)
_PROJECT = re.compile(r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")  # GCP project id rules
_ZONE = re.compile(r"^[a-z]+-[a-z]+\d+-[a-z]$")


@dataclass(frozen=True)
class WinHostConfig:
    provider: str
    project: str
    zone: str = "us-central1-a"
    network: str = "default"
    machine_type: str = "e2-standard-4"
    image_family: str = "windows-2022"
    image_project: str = "windows-cloud"
    golden_family: str = ""
    disk_gb: int = 64
    max_minutes: int = 120
    operator_cidr: str = ""
    usd_per_hour: float | None = None

    @classmethod
    def from_settings(cls, s: Settings) -> WinHostConfig:
        return cls(
            provider=s.lma_winhost_provider.strip().lower(),
            project=s.lma_gcp_project.strip(),
            zone=s.lma_gcp_zone.strip(),
            network=s.lma_gcp_network.strip() or "default",
            machine_type=s.lma_winhost_machine_type.strip(),
            image_family=s.lma_winhost_image_family.strip(),
            image_project=s.lma_winhost_image_project.strip(),
            golden_family=s.lma_winhost_golden_family.strip(),
            disk_gb=s.lma_winhost_disk_gb,
            max_minutes=s.lma_winhost_max_minutes,
            operator_cidr=s.lma_winhost_operator_cidr.strip(),
            usd_per_hour=s.lma_winhost_usd_per_hour,
        )

    @property
    def configured(self) -> bool:
        return self.provider in PROVIDERS and bool(self.project)

    @property
    def region(self) -> str:
        return self.zone.rsplit("-", 1)[0]

    def problems(self) -> list[str]:
        """Why this configuration cannot be used (empty = usable)."""
        out = []
        if self.provider not in PROVIDERS:
            out.append(
                f"LMA_WINHOST_PROVIDER is {self.provider!r}: set it to one of {PROVIDERS}"
                if self.provider
                else "LMA_WINHOST_PROVIDER is not set (no Windows host configured)"
            )
        if not self.project:
            out.append("LMA_GCP_PROJECT is not set: the project is never taken from gcloud")
        elif not _PROJECT.match(self.project):
            out.append(f"LMA_GCP_PROJECT {self.project!r} is not a valid project id")
        if not _ZONE.match(self.zone):
            out.append(f"LMA_GCP_ZONE {self.zone!r} is not a zone (e.g. us-central1-a)")
        if not 15 <= self.max_minutes <= 24 * 60:
            out.append("LMA_WINHOST_MAX_MINUTES must be between 15 and 1440")
        if self.disk_gb < 50:
            out.append("LMA_WINHOST_DISK_GB must be at least 50 (Windows Server 2022 image)")
        return out


def configured_host(
    s: Settings, *, runner: Runner | None = None, work_root: str | None = None
) -> WindowsHost | None:
    """The configured Windows host, or None when no host is configured (behaviour as
    before: every Windows-only step stays gated). Raises ValueError on a half-made one."""
    cfg = WinHostConfig.from_settings(s)
    if not cfg.provider and not cfg.project:
        return None
    bad = cfg.problems()
    if bad:
        raise ValueError("Windows host configuration: " + "; ".join(bad))
    from pathlib import Path

    from lma.winhost.gcp import GcpHost
    from lma.winhost.runner import SubprocessRunner

    root = Path(work_root) if work_root else Path("runs") / "winhost"
    return GcpHost(cfg, runner or SubprocessRunner(), work_root=root)


RUNBOOK = "docs/evidence/windows-host/RUNBOOK.md"


def require_host(s: Settings) -> WindowsHost:
    """For `--windows-host`: the configured host, or a clear error (never a default)."""
    host = configured_host(s)
    if host is None:
        raise ValueError(f"--windows-host: no Windows host configured (see {RUNBOOK})")
    return host
