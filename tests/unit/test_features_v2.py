"""Feature mapper v2 on a small osCommerce-shaped fixture (tests/fixtures/features/plugshop):
library cut-off (with its negative control), file-name prefix merge, plug-in families from
dynamic includes, reasons for unreached code, the resolver facts they need, and scoring."""

from __future__ import annotations

from pathlib import Path

import pytest

from lma.adapters.php.adapter import Const, Dyn, FileDir, Lit
from lma.graph.build import build_project
from lma.graph.resolve import include_pattern
from lma.graph.store import edge_row, node_row
from lma.ingest.manifest import load_manifest
from lma.summarise.feature_score import Truth, score
from lma.summarise.feature_store import feature_rows
from lma.summarise.features import V1, VARIANTS, FeatureMap, map_features
from lma.summarise.graphview import ProjectGraph
from lma.summarise.merge_rules import prefix_key
from lma.summarise.naming import Named, default_name
from lma.summarise.unreached import disk_texts, named_in_text

ROOT = Path(__file__).resolve().parents[1] / "fixtures" / "features" / "plugshop"


@pytest.fixture(scope="module")
def graph() -> ProjectGraph:
    ir, _ = build_project(load_manifest(ROOT / "manifest.yaml"))
    nodes = [node_row("plugshop", n) for n in ir.nodes.values()]
    edges = []
    for e in ir.edges.values():
        r = edge_row("plugshop", e)
        edges.append({**r["props"], "type": e.kind.value, "src": e.src, "dst": e.dst})
    return ProjectGraph.from_export("plugshop", nodes, edges)


def _by_entry(fm: FeatureMap) -> dict[str, str]:
    return {e.name: c.id for c in fm.clusters for e in c.entries}


def test_resolver_follows_php4_constructors_and_new_typed_variables(graph: ProjectGraph) -> None:
    calls = {(e.src, e.dst) for v in graph.out.values() for e in v if e.type == "CALLS"}
    main = "Function:shop:checkout_shipping.php#main"
    assert (main, "Function:shop:payment::payment") in calls  # PHP 4 constructor on `new`
    # $payment_modules = new payment(...); $payment_modules->selection(): payment's method,
    # although cod and card define selection() too
    assert (main, "Function:shop:payment::selection") in calls
    assert (main, "Function:shop:cod::selection") not in calls
    # $GLOBALS[$m]->selection() stays unknown: no edge to any plug-in
    assert not any(d.startswith("Function:shop:c") and "::selection" in d for _, d in calls)


def test_dynamic_include_keeps_a_path_pattern(graph: ProjectGraph) -> None:
    unresolved = [e for v in graph.out.values() for e in v if e.type == "UNRESOLVED"]
    assert [e.props.get("path_pattern") for e in unresolved] == ["includes/modules/payment/*.php"]
    assert include_pattern([Const("DIR_X"), Lit("payment/"), Dyn("$f")], "a") == "*payment/*"
    assert include_pattern([FileDir(1), Lit("/mods/"), Dyn("$f")], "inc/sub") == "inc/mods/*"


def test_library_code_does_not_merge_unrelated_pages(graph: ProjectGraph) -> None:
    v2 = _by_entry(map_features(graph))
    assert v2["ANY /contact_us.php"] != v2["ANY /orders.php"]  # both only use the mailer
    # negative control: without the cut-off the mailer library merges them (the D27 rule)
    for opts in (VARIANTS["no-cutoff"], V1):
        bad = _by_entry(map_features(graph, opts))
        assert bad["ANY /contact_us.php"] == bad["ANY /orders.php"]


def test_same_prefix_and_own_code_merge(graph: ProjectGraph) -> None:
    fm = map_features(graph)
    by = _by_entry(fm)
    assert by["ANY /checkout_shipping.php"] == by["ANY /checkout_payment.php"]
    c = next(c for c in fm.clusters if c.id == by["ANY /checkout_payment.php"])
    assert any("file-name prefix 'checkout'" in r for r in c.rule)
    assert (
        _by_entry(map_features(graph, VARIANTS["no-prefix"]))["ANY /checkout_payment.php"]
        != (_by_entry(map_features(graph, VARIANTS["no-prefix"]))["ANY /checkout_shipping.php"])
    )
    assert prefix_key("Endpoint", "ANY /ext/pay/express_payflow.php") == ("ext/pay", "express")
    assert prefix_key("Endpoint", "GET /api/{id}") is None
    assert prefix_key("Report", "daily") is None


def test_plugin_family_is_grouped_and_linked_as_a_candidate(graph: ProjectGraph) -> None:
    fm = map_features(graph)
    fam = next(c for c in fm.clusters if c.kind == "plugin")
    assert fam.id == "Feature:shop:plugins-includes-modules-payment"
    assert fam.plugin_dir == "shop/includes/modules/payment"
    assert fam.members == {
        "Function:shop:cod::cod", "Function:shop:cod::selection", "Function:shop:cod_fee",
        "Function:shop:card::selection", "Function:shop:card::charge",
    }  # fmt: skip
    checkout = _by_entry(fm)["ANY /checkout_shipping.php"]
    assert fam.loaded_by_features == [checkout]
    feature = next(c for c in fm.clusters if c.id == checkout)
    assert feature.loads_plugins == [fam.id]
    assert not feature.members & fam.members  # never merged into the feature: unresolved
    assert "configuration" in fam.rule[0]
    assert not any(c.kind == "plugin" for c in map_features(graph, VARIANTS["no-plugins"]).clusters)


def test_every_unreached_function_gets_a_reason(graph: ProjectGraph) -> None:
    fm = map_features(graph, texts=disk_texts(graph))
    assert set(fm.unreached) == set(fm.unreached_why)
    kinds = {f.split(":", 2)[2]: w.kind for f, w in fm.unreached_why.items()}
    assert kinds == {
        "cfg_select_option": "named_in_text",
        "dead_helper": "no_reference",
        "mailer::flush": "untyped_dispatch",
        "logger::flush": "untyped_dispatch",
        "mailer::__toString": "magic_method",
    }
    assert (
        fm.unreached_why["Function:shop:cfg_select_option"].cite == "[shop/install/data.sql:L1-L1]"
    )
    no_text = map_features(graph).unreached_why  # without the source text: not claimed
    assert no_text["Function:shop:cfg_select_option"].kind == "no_reference"
    assert map_features(graph, V1).unreached_why == {}  # D27 left them unexplained


def test_named_in_text_needs_the_quoted_name() -> None:
    texts = [("r", "a.sql", "x 'tep_cfg(' y"), ("r", "b.php", "usort($a, 'my_sort');\n// my_other")]
    found = named_in_text({"tep_cfg": [], "my_sort": [], "my_other": []}, texts)
    assert found == {"tep_cfg": "[r/a.sql:L1-L1]", "my_sort": "[r/b.php:L1-L1]"}


def test_score_counts_wrong_merges_and_reasons(graph: ProjectGraph) -> None:
    truth = Truth(
        features={"contact": {"area": "info"}, "orders": {"area": "admin"},
                  "checkout": {"area": "shop"},
                  "payment-modules": {"area": "shop", "dirs": ["shop/includes/modules/payment"]}},
        entry_label={"Endpoint:shop:ANY /contact_us.php": "contact",
                     "Endpoint:shop:ANY /orders.php": "orders",
                     "Endpoint:shop:ANY /checkout_shipping.php": "checkout",
                     "Endpoint:shop:ANY /checkout_payment.php": "checkout"},
        functions={"Function:shop:payment::selection": {"checkout"},
                   "Function:shop:mailer::send": {"contact", "orders", "shared"}},
        unreached={"Function:shop:cod::selection": {"kind": "plugin", "feature": "payment-modules"},
                   "Function:shop:dead_helper": {"kind": "dead"}},
    )  # fmt: skip
    good = score(map_features(graph), truth)
    assert (good["purity"], good["wrong_merges"], good["pair_recall"]) == (1.0, 0, 1.0)
    assert good["function_coverage"] == 1.0 and good["unreached_kind_accuracy"] == 1.0
    assert good["plugin_family_accuracy"] == 1.0
    bad = score(map_features(graph, V1), truth)
    assert bad["wrong_merges"] == 1 and bad["purity"] == 0.75
    assert bad["unreached_kind_accuracy"] == 0.0 and bad["unreached_sample_unexplained"] == 2


def test_plugin_rows_and_default_name(graph: ProjectGraph) -> None:
    fm = map_features(graph)
    fam = next(c for c in fm.clusters if c.kind == "plugin")
    assert default_name(fam) == "Plug-ins in shop/includes/modules/payment"
    nodes, edges = feature_rows(graph, [Named(fam, default_name(fam), "d")])
    assert (
        nodes[0]["feature_kind"] == "plugin" and nodes[0]["path"] == "includes/classes/payment.php"
    )
    assert nodes[0]["loaders"] and nodes[0]["loaded_by_features"]
    assert {e["props"]["role"] for e in edges} == {"plugin"}  # every family file is a seed
