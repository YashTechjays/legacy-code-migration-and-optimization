"""Check a feature map against hand-written expectations (code-based, no model judge).

Spec (YAML), written from a target's EXPECTED.md:

    features:
      - entry: <Endpoint/Report id>          # the feature that holds this entry point
        same_feature: [<entry ids>]          # must be in the same feature
        members: [<function ids>]            # must belong to it
        tables_written: [..]   tables_read: [..]   # own tables, exact sets
        calls_entry: <entry id>              # it calls the feature holding this entry (HTTP)
        unresolved: [<raw>]                  # unresolved calls it must surface
        rule_lines: ["repo/path:LINE", ...]  # a kept rule must cite a range covering LINE
        forbid_in_rules: <regex>             # no kept rule may match (e.g. a guessed target)
    distinct_entries: [<entry ids>]          # each in a different feature
    not_members: [<function ids>]            # in no feature (e.g. only dynamic candidates)
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from lma.summarise.citations import CITE
from lma.summarise.features import Cluster, FeatureMap, own_tables
from lma.summarise.graphview import ProjectGraph
from lma.summarise.naming import Named


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    detail: str = ""


def load_spec(path: Path) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a mapping")
    return data


def _covers(token: str, ref: str) -> bool:
    m = CITE.fullmatch(token)
    where, _, line = ref.rpartition(":")
    if not m or not line.isdigit():
        return False
    a, b = int(m.group(3)), int(m.group(4) or m.group(3))
    return f"{m.group(1)}/{m.group(2)}" == where and a <= int(line) <= b


def check(
    g: ProjectGraph, fm: FeatureMap, spec: dict[str, Any], named: list[Named] | None = None
) -> list[Check]:
    by_entry: dict[str, Cluster] = {e.id: c for c in fm.clusters for e in c.entries}
    rules = {n.cluster.id: n.rules for n in named or []}
    out: list[Check] = []
    for f in spec.get("features") or []:
        entry = str(f["entry"])
        c = by_entry.get(entry)
        out.append(Check(f"feature for {entry}", c is not None, c.id if c else "not found"))
        if c is None:
            continue
        for other in f.get("same_feature") or []:
            oc = by_entry.get(other)
            out.append(Check(f"{other} in {c.id}", oc is c, oc.id if oc else "not found"))
        for m in f.get("members") or []:
            out.append(Check(f"{m} belongs to {c.id}", m in c.members))
        reads, writes = own_tables(g, c.members)
        for key, got in (("tables_written", writes), ("tables_read", reads)):
            if key in f:
                want = sorted(f[key] or [])
                out.append(Check(f"{c.id} {key} = {want}", sorted(got) == want, str(sorted(got))))
        if f.get("calls_entry"):
            target = by_entry.get(str(f["calls_entry"]))
            ok = target is not None and target.id in c.calls_features
            out.append(
                Check(
                    f"{c.id} calls {target.id if target else f['calls_entry']}",
                    ok,
                    str(c.calls_features),
                )
            )
        for raw in f.get("unresolved") or []:
            ok = any(r == raw for _, r, _ in c.unresolved)
            out.append(Check(f"{c.id} surfaces unresolved {raw}", ok))
        if named is not None:
            kept = rules.get(c.id, [])
            for ref in f.get("rule_lines") or []:
                ok = any(_covers(r["cite"], ref) for r in kept)
                out.append(Check(f"{c.id} has a rule citing {ref}", ok))
            if f.get("forbid_in_rules"):
                rx = re.compile(str(f["forbid_in_rules"]), re.I)
                bad = [r["text"] for r in kept if rx.search(r["text"])]
                out.append(
                    Check(
                        f"{c.id} rules do not guess ({f['forbid_in_rules']})",
                        not bad,
                        "; ".join(bad)[:200],
                    )
                )
    distinct = [by_entry.get(str(e)) for e in spec.get("distinct_entries") or []]
    ids = [c.id for c in distinct if c is not None]
    out.append(
        Check(
            "distinct entries are separate features",
            len(ids) == len(distinct) and len(set(ids)) == len(ids),
            str(ids),
        )
    )
    for m in spec.get("not_members") or []:
        holders = [c.id for c in fm.clusters if m in c.functions]
        out.append(Check(f"{m} is in no feature", not holders, str(holders)))
    return out
