"""Re-records legacy-solution.semantic.json (`make roslyn-fixture`): the sidecar's semantic
mode on the fixture solution, no packages restored (so Newtonsoft.Json stays unbound)."""

from __future__ import annotations

import json
from pathlib import Path

from lma.adapters.dotnet.projects import load_projects, parse_solution, semantic_plan
from lma.adapters.dotnet.sidecar import run_semantic

HERE = Path(__file__).parent
ROOT = HERE / "legacy-solution"


def record() -> dict[str, object]:
    projects = load_projects(ROOT, parse_solution(ROOT, "Shop.sln"))
    plan = semantic_plan(projects, src_root="/src", packages_dir=None).plan
    return run_semantic(ROOT, plan)


if __name__ == "__main__":
    out = HERE / "legacy-solution.semantic.json"
    out.write_text(json.dumps(record(), indent=1, sort_keys=True) + "\n")
    print(f"wrote {out}")
