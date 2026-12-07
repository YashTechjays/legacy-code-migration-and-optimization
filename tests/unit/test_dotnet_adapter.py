""".NET adapter: Roslyn sidecar JSON -> common IR. Uses the recorded sidecar output, so no
Docker is needed (tests/integration/test_roslyn_sidecar.py checks the recording is current)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from lma.adapters.dotnet.adapter import _join_route, convert
from lma.adapters.dotnet.sidecar import SidecarUnavailable, sidecar_command
from lma.graph.build import build_project
from lma.ingest.manifest import load_manifest
from lma.ir import Confidence, EdgeKind, IRGraph, NodeKind

FIXTURE = Path(__file__).parents[1] / "fixtures" / "dotnet"
GOLDEN = json.loads((FIXTURE / "legacy-orders.sidecar.json").read_text())
R = "legacy-orders"
NS = "LegacyOrders"


def fn(name: str) -> str:
    return f"Function:{R}:{NS}.{name}"


@pytest.fixture(scope="module")
def ir() -> IRGraph:
    return convert(R, GOLDEN).graph


def _edges(g: IRGraph, kind: EdgeKind) -> set[tuple[str, str]]:
    return {(e.src, e.dst) for e in g.edges_of(kind)}


def test_types_methods_and_semantic_calls(ir: IRGraph) -> None:
    assert ir.nodes[f"Class:{R}:{NS}.Controllers.OrdersController"].line_start == 7
    get = ir.nodes[fn("Controllers.OrdersController::Get(int)")]
    assert (get.path, get.line_start, get.line_end) == ("Controllers/OrdersController.cs", 12, 17)
    calls = _edges(ir, EdgeKind.CALLS)
    # `_repo.Find(id)`: Roslyn resolved the field's type, so the edge is exact
    assert (
        fn("Controllers.OrdersController::Get(int)"),
        fn("Data.OrderRepository::Find(int)"),
    ) in calls
    assert (fn("Controllers.OrdersController::Create(OrderDto)"),
            fn("Services.BillingClient::RequestInvoice(int)")) in calls  # fmt: skip
    assert "Ok" in get.props["external_calls"]  # framework call: not in source


def test_attribute_and_conventional_routes(ir: IRGraph) -> None:
    eps = {n.name: n for n in ir.by_kind(NodeKind.ENDPOINT)}
    assert set(eps) == {
        "GET /api/orders/{id}", "POST /api/orders", "ANY /Reports/Monthly",
        "ANY /Pages/Checkout.aspx", "POST /Services/OrderService.svc/PlaceOrder",
    }  # fmt: skip
    assert eps["GET /api/orders/{id}"].confidence == Confidence.STATIC  # {id:int} normalised
    conv = eps["ANY /Reports/Monthly"]
    assert conv.props["route_kind"] == "conventional" and conv.confidence == Confidence.DYNAMIC
    exposes = _edges(ir, EdgeKind.EXPOSES)
    assert (
        fn("Controllers.OrdersController::Get(int)"),
        f"Endpoint:{R}:GET /api/orders/{{id}}",
    ) in exposes


def test_sql_with_folded_constants_procs_and_dynamic_tables(ir: IRGraph) -> None:
    find, insert = (
        fn("Data.OrderRepository::Find(int)"),
        fn("Data.OrderRepository::Insert(OrderDto)"),
    )
    reads, writes = _edges(ir, EdgeKind.READS), _edges(ir, EdgeKind.WRITES)
    # `const string SelectOrder = "SELECT ... FROM " + Tables.Orders + " o JOIN " + ...`
    assert {(find, "DbTable:default:orders"), (find, "DbTable:default:customers")} <= reads
    assert (insert, "DbTable:default:orders") in writes  # $"INSERT INTO {Tables.Orders} ..."
    (w,) = [e for e in ir.edges_of(EdgeKind.WRITES) if e.src == insert]
    assert w.evidence is not None and w.evidence.cite() == f"[{R}/Data/OrderRepository.cs:L21-L21]"
    # new SqlCommand("dbo.usp_MonthlyRevenue") + CommandType.StoredProcedure
    assert (fn("Data.ReportData::Monthly(int)"), "StoredProc:default:usp_monthlyrevenue") in _edges(
        ir, EdgeKind.CALLS
    )
    assert ir.nodes[fn("Data.OrderRepository::Purge(string)")].props["dynamic_table_sql"] is True


def test_stats() -> None:
    st = convert(R, GOLDEN).stats
    assert (st["cs_files"], st["parse_errors"], st["routes"], st["http_calls"]) == (12, 0, 6, 1)
    assert st["calls_resolved"] >= 9 and st["sql_statements"] == 4


def test_cross_stack_http_and_shared_table_in_the_project() -> None:
    def runner(root: Path) -> dict[str, Any]:
        assert root.name == R
        return GOLDEN

    g, report = build_project(load_manifest(FIXTURE / "manifest.yaml"), dotnet_runner=runner)
    (link,) = g.edges_of(EdgeKind.CALLS_HTTP)
    assert link.src == fn("Services.BillingClient::RequestInvoice(int)")
    assert g.nodes[link.dst].repo == "billing-api" and link.props["method"] == "POST"
    assert link.props["cross_repo"] is True
    rw = g.edges_of(EdgeKind.READS) + g.edges_of(EdgeKind.WRITES)
    orders_users = {g.nodes[e.src].repo for e in rw if e.dst == "DbTable:default:orders"}
    assert orders_users == {R, "billing-api"}  # C# writes, PHP reads: a shared table
    assert report.repos[R]["routes"] == 6


def test_missing_sidecar_still_lists_files() -> None:
    def broken(root: Path) -> dict[str, Any]:
        raise SidecarUnavailable("image lma-roslyn:1 not built: run `make roslyn`")

    g, report = build_project(load_manifest(FIXTURE / "manifest.yaml"), dotnet_runner=broken)
    assert "make roslyn" in report.repos[R]["dotnet_error"]
    cs = [n for n in g.by_kind(NodeKind.FILE) if n.repo == R]
    assert len(cs) == 12 and all(n.props["parsed"] is False for n in cs)


def test_route_templates() -> None:
    assert _join_route("api/orders", "{id:int}") == "/api/orders/{id}"
    assert _join_route("api/orders", "~/health") == "/health"
    assert _join_route(None, "/v2/x/{slug?}") == "/v2/x/{slug}"
    assert _join_route("api/[controller]", "") == "/api/[controller]"


def test_sidecar_runs_offline_and_read_only(tmp_path: Path) -> None:
    argv = sidecar_command(tmp_path, "lma-roslyn:1", None)
    assert argv[:2] == ["docker", "run"]
    assert {"--network", "none", "--pull", "never"} <= set(argv)
    assert f"{tmp_path}:/src:ro" in argv
    assert sidecar_command(tmp_path, "img", "lma-roslyn --x") == [
        "lma-roslyn",
        "--x",
        str(tmp_path),
    ]


def test_entity_framework_tables_by_mapping(ir: IRGraph) -> None:
    place = fn("Services.OrderService::PlaceOrder(int)")
    ef = {(e.kind.value, e.dst.split(":")[-1], e.props["mapping"], e.evidence.line_start)
          for e in ir.edges.values() if e.src == place and e.props.get("via") == "entity_framework"
          and e.evidence is not None}  # fmt: skip
    assert ef == {
        ("READS", "customers", "[Table]", 14),       # ctx.Customers.First(...)
        ("WRITES", "orders", "ToTable", 16),         # ctx.Orders.Add(order)
        ("WRITES", "customers", "[Table]", 17),      # ctx.Entry(customer).State = Modified
        ("WRITES", "auditentries", "convention", 18),  # EF6 pluralising convention
    }  # fmt: skip
    conv = [e for e in ir.edges_of(EdgeKind.WRITES) if e.dst.endswith(":auditentries")]
    assert conv[0].confidence == Confidence.DYNAMIC  # a convention can be switched off


def test_web_forms_wcf_and_non_controllers(ir: IRGraph) -> None:
    exposes = _edges(ir, EdgeKind.EXPOSES)
    page = f"Endpoint:{R}:ANY /Pages/Checkout.aspx"
    assert (fn("Pages.Checkout::Page_Load(object,EventArgs)"), page) in exposes
    assert (fn("Pages.Checkout::btnPay_Click(object,EventArgs)"), page) in exposes  # event handler
    names = {n.name for n in ir.by_kind(NodeKind.ENDPOINT)}
    assert "POST /Services/OrderService.svc/Dispose" not in names  # not an OperationContract
    assert not any("MainController" in e for _, e in exposes)  # WinForms class: no routes


def test_ef6_pluralizer() -> None:
    from lma.adapters.dotnet.adapter import pluralize

    assert [pluralize(w) for w in ("Order", "Category", "Box", "Day", "Status")] == [
        "Orders", "Categories", "Boxes", "Days", "Statuses",
    ]  # fmt: skip
