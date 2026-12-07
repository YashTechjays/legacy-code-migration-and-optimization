"""Windows host for .NET Framework runs (D25: a cloud Windows Server VM, per run, over SSH).

One VM per run: created from a pinned image (the stock Windows Server 2022 family, or our
baked golden image), reached over SSH with a key made for that run only, through a
firewall that admits SSH from the operator's IP and denies everything else, deleted at
the end (and server-side after a maximum lifetime). Used for what Linux Docker cannot do:
MSBuild of .NET Framework solutions, legacy tests (rung 2 baseline), the legacy web app
under IIS for UI parity (rung 6) and B2 recordings (rung 3).

Nothing here runs unless a host is configured (`LMA_WINHOST_PROVIDER`, `LMA_GCP_PROJECT`)
and the command asked for it (`--windows-host`). `--dry-run` prints every command.
"""

from __future__ import annotations

from lma.winhost.base import HostError, Session, WindowsHost, host_session
from lma.winhost.config import WinHostConfig, configured_host

__all__ = [
    "HostError",
    "Session",
    "WinHostConfig",
    "WindowsHost",
    "configured_host",
    "host_session",
]
