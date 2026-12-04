"""Crontab adapter: scheduled jobs become entry points (Section 25 #9)."""

from __future__ import annotations

import re
from dataclasses import dataclass

_SCRIPT = re.compile(r"[\w./-]+\.php\b")
_ENV_LINE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\s*=")


@dataclass(frozen=True)
class CronEntry:
    schedule: str
    command: str
    scripts: list[str]
    line: int


def parse_crontab(text: str) -> list[CronEntry]:
    entries: list[CronEntry] = []
    for i, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#") or _ENV_LINE.match(line):
            continue
        if line.startswith("@"):
            schedule, _, command = line.partition(" ")
        else:
            fields = line.split(None, 5)
            if len(fields) < 6:
                continue
            schedule, command = " ".join(fields[:5]), fields[5]
        entries.append(CronEntry(schedule, command.strip(), _SCRIPT.findall(command), i))
    return entries


def match_script(script: str, candidates: list[str]) -> str | None:
    """Map an absolute deploy path (/opt/app/cron/x.php) to a repo-relative path by suffix."""
    parts = script.strip("/").split("/")
    for start in range(len(parts)):
        suffix = "/".join(parts[start:])
        hits = [c for c in candidates if c == suffix]
        if len(hits) == 1:
            return hits[0]
    return None
