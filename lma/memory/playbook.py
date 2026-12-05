"""Memory (CLAUDE.md layer 9): project memory and the cross-project playbook.

- Project memory, `workspaces/<project>/memory/project.json`: this client's verified fixes
  (unit, the gap the rule pack left, the agent's redacted summary, API-level changes, the
  evidence file) and human decisions (approvals). It never leaves the project.
- Cross-project playbook, `workspaces/_playbook/playbook.json`: API-level facts only. The
  key is a gap the rule pack could not map (e.g. `System.Web.Extensions`); the entry holds
  the namespaces and packages a verified fix moved to, how often, and in how many projects
  (counted by a one-way hash of the project id). No client code, names or text, so
  projects stay isolated (CLAUDE.md principle 6).
- Promotion rule: only a unit whose status is `verified` and that needed the agent is
  learned from. `compiles` / `needs-review` / `failed` never are.
- Run state is the job table (lma/migrate/jobs.py), not here.

Lessons are given to the fix worker as hints in its prompt; the checks after it decide.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from lma.gateway.redact import redact

PLAYBOOK_DIR = "_playbook"
MAX_LESSONS = 6


def trigger_key(missing: str) -> str:
    """`System.Web.Extensions: JavaScriptSerializer ...` -> `System.Web.Extensions`;
    `package Foo 1.2: ...` -> `package Foo`."""
    head = missing.split(":", 1)[0].strip()
    if head.startswith("package "):
        parts = head.split()
        return " ".join(parts[:2])
    if head.startswith("binary reference "):
        return " ".join(head.split()[:3])
    return head


def _pid(project: str) -> str:
    return hashlib.sha256(project.encode()).hexdigest()[:12]


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _load(path: Path, empty: dict[str, Any]) -> dict[str, Any]:
    if not path.is_file():
        return empty
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def _save(path: Path, data: dict[str, Any]) -> None:
    """Atomic write (a crash never leaves half a memory file)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, sort_keys=True)
    os.replace(tmp, path)


class Memory:
    def __init__(self, root: Path, project: str) -> None:
        self.root = root
        self.project = project
        self.project_file = root / project / "memory" / "project.json"
        self.playbook_file = root / PLAYBOOK_DIR / "playbook.json"

    def project_memory(self) -> dict[str, Any]:
        return _load(self.project_file, {"project": self.project, "fixes": {}, "decisions": []})

    def playbook(self) -> dict[str, Any]:
        return _load(self.playbook_file, {"version": 1, "entries": {}})

    # ------------------------------------------------------------------ write
    def record_outcomes(self, evidence_dir: Path) -> dict[str, int]:
        """Learn from every evidence file: verified agent fixes only. Idempotent (one entry
        per unit commit)."""
        pm, pb = self.project_memory(), self.playbook()
        learned = promoted = 0
        for f in sorted(evidence_dir.glob("*.json")) if evidence_dir.is_dir() else []:
            ev = json.loads(f.read_text(encoding="utf-8"))
            if ev.get("kind") != "unit-evidence" or ev.get("status") != "verified":
                continue
            if not ev.get("attempts"):
                continue  # the rule pack alone did it: nothing for the agent to learn
            key = f"{ev['unit']['path']}@{str(ev.get('commit') or '')[:12]}"
            if key in pm["fixes"]:
                continue
            gaps = sorted({trigger_key(m) for m in ev.get("deterministic", {}).get("missing", [])})
            api = ev.get("agent_api_changes") or {}
            summary = redact(str(ev["attempts"][-1].get("summary", ""))[:1500]).text
            pm["fixes"][key] = {
                "unit": ev["unit"]["name"],
                "gaps": gaps,
                "api": api,
                "summary": summary,
                "evidence": str(f),
                "learned_at": _now(),
            }
            learned += 1
            for g in gaps:
                e = pb["entries"].setdefault(g, {"fixes": {}, "projects": [], "units": 0})
                sig = json.dumps(
                    {
                        k: api.get(k, [])
                        for k in ("usings_added", "usings_removed", "packages_added")
                    },
                    sort_keys=True,
                )
                e["fixes"][sig] = e["fixes"].get(sig, 0) + 1
                e["units"] += 1
                if _pid(self.project) not in e["projects"]:
                    e["projects"].append(_pid(self.project))
                e["updated"] = _now()
                promoted += 1
        _save(self.project_file, pm)
        _save(self.playbook_file, pb)
        return {"learned": learned, "promoted": promoted}

    def record_decision(self, kind: str, subject: str, by: str, detail: str = "") -> None:
        pm = self.project_memory()
        pm["decisions"].append(
            {"kind": kind, "subject": subject, "by": by, "detail": detail, "at": _now()}
        )
        _save(self.project_file, pm)

    # ------------------------------------------------------------------ read
    def lessons(self, missing: list[str]) -> list[str]:
        gaps = {trigger_key(m) for m in missing}
        if not gaps:
            return []
        out: list[str] = []
        for fix in self.project_memory()["fixes"].values():
            hit = gaps & set(fix["gaps"])
            if hit:
                out.append(
                    f"In this project, {fix['unit']} had the same gap ({', '.join(sorted(hit))}) "
                    f"and was verified after this fix: {fix['summary'][:400]}"
                )
        for g in sorted(gaps):
            e = self.playbook()["entries"].get(g)
            if not e:
                continue
            for sig, n in sorted(e["fixes"].items(), key=lambda kv: -kv[1])[:2]:
                api = json.loads(sig)
                parts = []
                if api.get("usings_removed"):
                    parts.append("removed namespaces " + ", ".join(api["usings_removed"]))
                if api.get("usings_added"):
                    parts.append("used namespaces " + ", ".join(api["usings_added"]))
                if api.get("packages_added"):
                    parts.append("added packages " + ", ".join(api["packages_added"]))
                out.append(
                    f"Playbook ({g}): verified fixes {'; '.join(parts) or 'changed code only'} "
                    f"({n} unit(s), {len(e['projects'])} project(s))"
                )
        return out[:MAX_LESSONS]


def playbook_for(root: Path, project: str) -> Callable[[Any, list[str], list[str]], list[str]]:
    mem = Memory(root, project)

    def lessons(_unit: Any, missing: list[str], _codes: list[str]) -> list[str]:
        return mem.lessons(missing)

    return lessons


def record_outcomes(root: Path, project: str, evidence_dir: Path) -> dict[str, int]:
    return Memory(root, project).record_outcomes(evidence_dir)
