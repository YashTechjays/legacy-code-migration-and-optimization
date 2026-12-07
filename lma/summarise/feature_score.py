"""Score a feature map against a hand-written ground truth (lma/evals/feature_truth/*.yaml).
Code-based, no model.

- Cluster label: the most common truth feature of its entry points; a plug-in family takes
  the truth feature whose `dirs` hold its directory; shared code is "shared".
- Entries: purity (entries in their cluster's majority feature / labelled entries), wrong
  merges (clusters mixing truth features; also counted per area), pair precision (co-clustered
  pairs that belong together) and pair recall (pairs that belong together and are together).
- Functions: a function is placed right when it belongs to a cluster whose label is one of
  its allowed features; precision over all its memberships; coverage = placed right.
- Unreached: the mapper's reason against the truth kind (plugin family, named in text, dead,
  dynamic name); a function the mapper still leaves without a reason counts as unexplained.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from itertools import combinations
from pathlib import Path
from typing import Any

import yaml

from lma.summarise.features import Cluster, FeatureMap

# mapper reason -> truth kind it supports
_KIND = {
    "plugin": "plugin",
    "named_in_text": "named_in_text",
    "no_reference": "dead",
    "third_party": "library",
    "magic_method": "magic",
    "untyped_dispatch": "dispatch",
}


@dataclass
class Truth:
    features: dict[str, dict[str, Any]]
    entry_label: dict[str, str]
    functions: dict[str, set[str]]
    unreached: dict[str, dict[str, Any]] = field(default_factory=dict)

    def area(self, feature: str | None) -> str | None:
        if feature in (None, "shared"):
            return feature
        return str(self.features.get(feature or "", {}).get("area") or feature)


def load_truth(path: Path) -> Truth:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    feats = data.get("features") or {}
    labels = {str(e): name for name, f in feats.items() for e in f.get("entries") or []}
    funcs = {str(k): set(v.get("allowed") or []) for k, v in (data.get("functions") or {}).items()}
    return Truth(feats, labels, funcs, dict(data.get("unreached") or {}))


def cluster_label(c: Cluster, truth: Truth) -> str | None:
    if c.kind == "shared":
        return "shared"
    if c.kind == "plugin" and c.plugin_dir:
        best = None
        for name, f in truth.features.items():
            for d in f.get("dirs") or []:
                if (c.plugin_dir == d or c.plugin_dir.startswith(d + "/")) and (
                    best is None or len(d) > best[0]
                ):
                    best = (len(d), name)
        return best[1] if best else None
    labels = Counter(truth.entry_label[e.id] for e in c.entries if e.id in truth.entry_label)
    if not labels:
        return None
    top = max(labels.values())
    return sorted(k for k, v in labels.items() if v == top)[0]


def _ratio(a: int, b: int) -> float | None:
    return round(a / b, 3) if b else None


def score(fm: FeatureMap, truth: Truth) -> dict[str, Any]:
    labels = {c.id: cluster_label(c, truth) for c in fm.clusters}
    # ---- entries
    where = {e.id: c for c in fm.clusters for e in c.entries}
    present = [e for e in truth.entry_label if e in where]
    pure = 0
    wrong: list[dict[str, Any]] = []
    wrong_area = 0
    for c in fm.clusters:
        got = Counter(truth.entry_label[e.id] for e in c.entries if e.id in truth.entry_label)
        if not got:
            continue
        pure += max(got.values())
        if len(got) > 1:
            wrong.append({"cluster": c.id, "truth": dict(sorted(got.items()))})
            if len({truth.area(k) for k in got}) > 1:
                wrong_area += 1
    together = same = both = 0
    for a, b in combinations(sorted(present), 2):
        t = truth.entry_label[a] == truth.entry_label[b]
        m = where[a] is where[b]
        together += m
        same += t
        both += t and m
    # ---- functions
    member_of: dict[str, list[Cluster]] = {}
    for c in fm.clusters:
        for f in c.members if c.kind != "shared" else c.functions:
            member_of.setdefault(f, []).append(c)
    right = placed = memberships = good = 0
    misplaced = []
    for f, allowed in sorted(truth.functions.items()):
        cl = member_of.get(f, [])
        lab = [x for c in cl if (x := labels[c.id]) is not None]
        memberships += len(lab)
        good += sum(x in allowed for x in lab)
        placed += bool(cl)
        if any(x in allowed for x in lab):
            right += 1
        bad = sorted({x for x in lab if x not in allowed})
        if bad or not cl:
            misplaced.append({"function": f, "allowed": sorted(allowed), "got": bad or "none"})
    # ---- unreached
    plug_of = {f: c for c in fm.clusters if c.kind == "plugin" for f in c.functions}
    reached = set(member_of) | {f for c in fm.clusters for f in c.functions}
    kinds_ok = family_ok = unexplained = 0
    rows = []
    for f, want in sorted(truth.unreached.items()):
        fam: str | None = None
        if f in plug_of:
            kind, fam = "plugin", labels[plug_of[f].id]
        elif f in fm.unreached_why:
            w = fm.unreached_why[f]
            k = w.root if w.kind == "called_by_unreached" else w.kind
            kind = _KIND.get(k or "", k or "")
        elif f in reached:
            kind = "reached"
        else:
            kind = "unexplained"
            unexplained += 1
        ok = kind == want["kind"]
        kinds_ok += ok
        if want["kind"] == "plugin":
            family_ok += fam == want.get("feature")
        rows.append({"function": f, "truth": want["kind"], "got": kind, "family": fam, "ok": ok})
    n_plugin_truth = sum(t["kind"] == "plugin" for t in truth.unreached.values())
    kinds = Counter(w.kind for w in fm.unreached_why.values())
    by_entries = {f for c in fm.clusters if c.kind != "plugin" for f in c.functions}
    in_families = {f for c in fm.clusters if c.kind == "plugin" for f in c.functions}
    return {
        "mapper": fm.mapper,
        "features": sum(c.kind == "feature" for c in fm.clusters),
        "plugin_families": sum(c.kind == "plugin" for c in fm.clusters),
        "entries_labelled": len(present),
        "entries_missing": sorted(set(truth.entry_label) - set(present)),
        "purity": _ratio(pure, len(present)),
        "wrong_merges": len(wrong),
        "wrong_merges_area": wrong_area,
        "wrong_merge_detail": wrong,
        "pair_precision": _ratio(both, together),
        "pair_recall": _ratio(both, same),
        "functions_labelled": len(truth.functions),
        "function_coverage": _ratio(right, len(truth.functions)),
        "function_placed": placed,
        "function_precision": _ratio(good, memberships),
        "function_misplaced": misplaced,
        "functions_reached_by_entries": len(by_entries),
        "functions_in_plugin_families_only": len(in_families - by_entries),
        "unreached_total": len(fm.unreached),
        "unreached_unexplained": len(fm.unreached) - len(fm.unreached_why),
        "unreached_kinds": dict(sorted(kinds.items())),
        "unreached_sample": len(truth.unreached),
        "unreached_kind_accuracy": _ratio(kinds_ok, len(truth.unreached)),
        "unreached_sample_unexplained": unexplained,
        "plugin_family_accuracy": _ratio(family_ok, n_plugin_truth),
        "unreached_detail": rows,
    }
