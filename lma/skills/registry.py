"""Skill registry: packaged how-to guides for the agent, loaded on demand.

A skill is one Markdown file in `lma/skills/library/` with a small header:

    ---
    name: report-optimization
    description: one line, shown to the agent so it can decide whether to load the skill
    version: 1
    scope: qa          # which agent sees it: qa (question workflow, the default),
                       # dotnet (Mode A fix worker), modeb (PHP -> Python worker)
    ---
    <instructions>

How it is used (progressive disclosure): the agent's task carries only the index (name +
description, a few hundred characters in total). When a skill matches the question, the
agent calls the `load_skill` MCP tool and gets the instructions. Know-how that most
questions do not need therefore costs no context on those questions.

Skills are written by the LMA team and checked into this repository. They are trusted
instructions, unlike text from client repositories, and they never contain client code.
They are not per project: nothing here may name a client. Framework-free.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

LIBRARY = Path(__file__).parent / "library"
NAME = re.compile(r"^[a-z][a-z0-9-]{1,48}$")
MAX_DESCRIPTION = 240  # the index is in every task: keep each line short
MAX_BODY = 4000  # a skill is a page, not a manual
SCOPES = ("qa", "dotnet", "modeb")
_HEADER = re.compile(r"\A---\n(.*?)\n---\n(.*)\Z", re.S)


class SkillError(ValueError):
    """A skill file that does not follow the format (caught by a unit test, not at run time)."""


@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    version: int
    body: str
    scope: str = "qa"

    @property
    def index_line(self) -> str:
        return f"- {self.name}: {self.description}"


def parse_skill(text: str, source: str = "<skill>") -> Skill:
    m = _HEADER.match(text.replace("\r\n", "\n"))
    if not m:
        raise SkillError(f"{source}: missing the '---' header")
    head = yaml.safe_load(m.group(1)) or {}
    if not isinstance(head, dict):
        raise SkillError(f"{source}: the header must be a mapping")
    name, description = str(head.get("name", "")), str(head.get("description", "")).strip()
    body = m.group(2).strip()
    if not NAME.match(name):
        raise SkillError(f"{source}: name {name!r} must match {NAME.pattern}")
    if not description or len(description) > MAX_DESCRIPTION or "\n" in description:
        raise SkillError(f"{source}: description must be one line of 1-{MAX_DESCRIPTION} chars")
    if not body or len(body) > MAX_BODY:
        raise SkillError(f"{source}: body must be 1-{MAX_BODY} chars (is {len(body)})")
    try:
        version = int(head.get("version", 1))
    except (TypeError, ValueError) as e:
        raise SkillError(f"{source}: version must be a number") from e
    scope = str(head.get("scope", "qa"))
    if scope not in SCOPES:
        raise SkillError(f"{source}: scope {scope!r} must be one of {SCOPES}")
    return Skill(name=name, description=description, version=version, body=body, scope=scope)


def load_skills(folder: Path = LIBRARY) -> dict[str, Skill]:
    """Every skill in a folder, by name (sorted). Raises SkillError on a bad file."""
    out: dict[str, Skill] = {}
    for f in sorted(folder.glob("*.md")):
        skill = parse_skill(f.read_text(encoding="utf-8"), f.name)
        if skill.name != f.stem:
            raise SkillError(f"{f.name}: name {skill.name!r} must equal the file name")
        out[skill.name] = skill
    return out


@lru_cache(maxsize=1)
def _all() -> dict[str, Skill]:
    return load_skills()


def library(scope: str = "qa") -> dict[str, Skill]:
    """The skills one kind of agent may load."""
    return {n: s for n, s in _all().items() if s.scope == scope}


def index_text(skills: dict[str, Skill] | None = None) -> str:
    """The lines the agent sees in every task."""
    skills = library() if skills is None else skills
    return "\n".join(s.index_line for s in skills.values())


WORKER_NOTE = """

Skills: short how-to guides written by the LMA team (trusted, unlike the client's code).
If one matches the problem in front of you, call load_skill with its name before you edit,
and follow it; the rules above still win. Load at most two.
{index}"""


def worker_prompt(system: str, scope: str) -> str:
    """A worker's system prompt with the skill index of its scope (unchanged if none)."""
    skills = library(scope)
    return system + WORKER_NOTE.format(index=index_text(skills)) if skills else system
