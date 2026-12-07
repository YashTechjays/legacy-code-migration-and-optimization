"""Client sign-off of the freshness policy (Ed25519), the graph-based invalidation check and
`lma policy draft`. Every negative control must be rejected. Keys are generated per test
in memory or in tmp_path; none is committed."""

from __future__ import annotations

import base64
import json
import re
import shutil
import stat
from pathlib import Path
from typing import Any

import pytest
import yaml
from typer.testing import CliRunner

from lma.graph.build import build_project
from lma.ingest.manifest import FreshnessSigner, Manifest, load_manifest
from lma.optimize import signoff as so
from lma.optimize.draft import draft_policy
from lma.optimize.invalidation import invalidation_matrix
from lma.optimize.ladder import control_reports, recommend, report_tables
from lma.optimize.policy import FreshnessPolicy, PolicyError, load_policy

ROOT = Path(__file__).parents[2]
DEMO = ROOT / "demo-targets"
PROJECT = "demo"
ENTRY: dict[str, Any] = {
    "freshness": "max_staleness",
    "max_staleness_s": 3600,
    "vary_by": ["tenant", "role", "user"],
    "target_ms": 1000,
    "async_over_ms": 10000,
}


class Key:
    def __init__(self, name: str = "Example Client QA") -> None:
        self.sk = so.load_private_key(so.generate_keypair()[0])
        self.signer = FreshnessSigner(name=name, public_key=so.public_key_b64(self.sk))

    def block(self, report: str, entry: dict[str, Any], project: str = PROJECT) -> dict[str, str]:
        p = FreshnessPolicy(report, **entry)
        return so.sign(self.sk, project, report, p.fields(), self.signer.name, "2026-12-08")


def write(tmp: Path, reports: dict[str, Any]) -> Path:
    f = tmp / "policy.yaml"
    f.write_text(yaml.safe_dump({"reports": reports}, sort_keys=False))
    return f


def load(f: Path, report: str, signers: list[FreshnessSigner]) -> FreshnessPolicy:
    return load_policy(f, report, project=PROJECT, signers=signers)


def serving_rec(p: FreshnessPolicy) -> str:
    steps = [{"step": "cache", "status": "accepted", "per_request_ms": 0.1}]
    rec: str = recommend(steps, p, 100.0)[0]["recommendation"]
    return rec


# ------------------------------------------------------------------ positive
def test_signed_policy_verifies_and_unlocks_serving(tmp_path: Path) -> None:
    k = Key()
    f = write(tmp_path, {"r": {**ENTRY, "signoff": k.block("r", ENTRY)}})
    p = load(f, "r", [k.signer])
    assert p.approved and p.status is not None
    assert p.status.state == so.VERIFIED and p.status.signer == "Example Client QA"
    assert p.status.key_id == so.key_id(k.signer.public_key)
    assert serving_rec(p).startswith("recommended")


def test_canonical_form_ignores_number_spelling_and_scope_order() -> None:
    a = so.canonical("p", "r", ENTRY, "s", "d")
    b = so.canonical(
        "p", "r", {**ENTRY, "target_ms": 1000.0, "vary_by": ["user", "tenant", "role"]}, "s", "d"
    )
    assert a == b
    doc = json.loads(a)
    assert doc["format"] == so.FORMAT and doc["report"] == "r" and doc["project"] == "p"
    assert so.canonical("p", "r", {**ENTRY, "target_ms": 999}, "s", "d") != a


def test_narrowed_scope_is_accepted_only_when_signed(tmp_path: Path) -> None:
    k = Key()
    narrow = {**ENTRY, "vary_by": ["tenant", "role"]}
    f = write(tmp_path, {"r": {**narrow, "signoff": k.block("r", narrow)}})
    assert load(f, "r", [k.signer]).approved
    with pytest.raises(PolicyError, match="verified client signature"):
        load(f, "r", [])  # the same file without a registered signer


# ------------------------------------------------------------------ negative controls
@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("max_staleness_s", 300),
        ("freshness", "daily"),
        ("target_ms", 5000),
        ("async_over_ms", 20000),
    ],
)
def test_tampered_field_voids_the_approval(tmp_path: Path, field: str, value: Any) -> None:
    k = Key()
    block = k.block("r", ENTRY)
    f = write(tmp_path, {"r": {**ENTRY, field: value, "signoff": block}})
    p = load(f, "r", [k.signer])
    assert not p.approved and p.status is not None and p.status.state == so.BAD_SIGNATURE
    assert serving_rec(p).startswith("awaiting the client's signed sign-off (bad_signature")


def test_tampered_scope_is_refused(tmp_path: Path) -> None:
    k = Key()
    f = write(tmp_path, {"r": {**ENTRY, "vary_by": ["tenant"], "signoff": k.block("r", ENTRY)}})
    with pytest.raises(PolicyError, match="bad_signature"):
        load(f, "r", [k.signer])


def test_tampered_signoff_block_is_rejected(tmp_path: Path) -> None:
    k, other = Key(), Key("Second Client Approver")
    block = k.block("r", ENTRY)
    cases = {
        "date": {**block, "signed_on": "2027-01-01"},
        "signer renamed to another registered signer": {**block, "signer": other.signer.name},
        "flipped signature byte": {
            **block,
            "signature": base64.b64encode(
                bytes([base64.b64decode(block["signature"])[0] ^ 1])
                + base64.b64decode(block["signature"])[1:]
            ).decode(),
        },
    }
    for why, bad in cases.items():
        f = write(tmp_path, {"r": {**ENTRY, "signoff": bad}})
        p = load(f, "r", [k.signer, other.signer])
        assert not p.approved, why
        assert p.status is not None and p.status.state == so.BAD_SIGNATURE, why


def test_wrong_key_is_rejected(tmp_path: Path) -> None:
    registered, attacker = Key(), Key()  # same name, different key
    f = write(tmp_path, {"r": {**ENTRY, "signoff": attacker.block("r", ENTRY)}})
    p = load(f, "r", [registered.signer])
    assert not p.approved and p.status is not None and p.status.state == so.BAD_SIGNATURE


def test_unregistered_signer_is_rejected(tmp_path: Path) -> None:
    k = Key("Somebody Else")
    f = write(tmp_path, {"r": {**ENTRY, "signoff": k.block("r", ENTRY)}})
    p = load(f, "r", [Key().signer])
    assert not p.approved and p.status is not None and p.status.state == so.UNKNOWN_SIGNER
    assert not load(f, "r", []).approved  # no signers registered at all


def test_report_missing_from_the_policy_is_not_approved(tmp_path: Path) -> None:
    k = Key()
    f = write(tmp_path, {"r": {**ENTRY, "signoff": k.block("r", ENTRY)}})
    p = load(f, "other_report", [k.signer])
    assert p.freshness == "real_time" and not p.approved
    assert p.status is not None and p.status.state == so.NO_ENTRY
    assert serving_rec(p).startswith("not allowed")  # real-time: no cache at all
    q = load(tmp_path / "missing.yaml", "r", [k.signer])
    assert not q.approved and q.status is not None and q.status.state == so.NO_ENTRY


def test_signature_for_another_report_or_project_is_rejected(tmp_path: Path) -> None:
    k = Key()
    block = k.block("daily_revenue", ENTRY)  # identical fields, other report
    f = write(tmp_path, {"monthly_revenue": {**ENTRY, "signoff": block}})
    p = load(f, "monthly_revenue", [k.signer])
    assert not p.approved and p.status is not None and p.status.state == so.BAD_SIGNATURE
    f = write(tmp_path, {"r": {**ENTRY, "signoff": k.block("r", ENTRY, project="other")}})
    assert not load(f, "r", [k.signer]).approved


def test_malformed_signoff_is_rejected(tmp_path: Path) -> None:
    k = Key()
    block = k.block("r", ENTRY)
    for bad in ({**block, "signature": "not base64!"}, {**block, "extra": "x"}, "yes"):
        f = write(tmp_path, {"r": {**ENTRY, "signoff": bad}})
        p = load(f, "r", [k.signer])
        assert not p.approved and p.status is not None and p.status.state == so.MALFORMED


def test_free_text_approval_and_old_files_count_as_unsigned(tmp_path: Path) -> None:
    p = load(DEMO / "optimization-policy.yaml", "monthly_revenue", [Key().signer])
    assert not p.approved and p.status is not None and p.status.state == so.UNSIGNED
    f = write(tmp_path, {"r": {**ENTRY, "approved_by": "Client CFO", "approved_on": "2026-12-01"}})
    q = load(f, "r", [Key().signer])
    assert not q.approved and q.approved_by == "Client CFO"  # kept, informational only
    assert serving_rec(q).startswith("awaiting")


def test_manifest_signers_are_validated() -> None:
    ok = FreshnessSigner(name=" QA ", public_key=Key().signer.public_key)
    assert ok.name == "QA"
    with pytest.raises(ValueError, match="32-byte"):
        FreshnessSigner(name="QA", public_key=base64.b64encode(b"short").decode())
    with pytest.raises(ValueError, match="base64"):
        FreshnessSigner(name="QA", public_key="***")
    m = Manifest.model_validate({"project": "p", "repos": []})
    assert m.freshness_signers == []


# ------------------------------------------------------------------ the agent never signs
def test_only_the_client_side_cli_signs() -> None:
    """Signing code is reachable only from `lma policy keygen / sign` (client side). No
    workflow, worker, MCP tool or ladder module calls it."""
    allowed = {ROOT / "lma/optimize/signoff.py", ROOT / "lma/cli_policy.py"}
    # the policy signing API, wherever it is reached from (imports or module attribute);
    # other signing (e.g. Mode B's throwaway X.509 test CA, lma/modeb/tls.py) is unrelated
    imports = re.compile(
        r"from\s+lma\.optimize(?:\.signoff)?\s+import\s+\(?[^)\n]*"
        r"\b(?:sign|generate_keypair|load_private_key)\b"
    )
    calls = re.compile(
        r"\b(?:generate_keypair|load_private_key|Ed25519PrivateKey)\b|\b(?:so|signoff)\.sign\("
    )
    hits = [
        str(p.relative_to(ROOT))
        for p in (ROOT / "lma").rglob("*.py")
        if p not in allowed
        and (imports.search(t := p.read_text(encoding="utf-8")) or calls.search(t))
    ]
    assert hits == []
    # negative control: the same check does see a module that reaches the signing API
    assert imports.search("from lma.optimize.signoff import key_id, sign")
    assert calls.search("sk = load_private_key(pem)")
    assert calls.search("entry = so.sign(sk, project, report, fields)")


# ------------------------------------------------------------------ invalidation from the graph
def test_invalidation_matrix_on_the_demo_graph() -> None:
    m = load_manifest(DEMO / "manifest.yaml")
    g, _ = build_project(m)
    reads = report_tables(g)
    mx = invalidation_matrix(reads, ["invoices", "orders", "users"])
    assert mx["ok"], mx
    by = {r["table"]: r for r in mx["rows"]}
    assert by["users"]["entries_dropped_for"] == [] and by["users"]["kind"] == "unrelated table"
    assert by["orders"]["entries_dropped_for"] == ["daily_revenue", "monthly_revenue"]


def test_invalidation_matrix_exact_per_report() -> None:
    reads = {"a": ["orders"], "b": ["users"], "c": ["invoices", "orders"]}
    mx = invalidation_matrix(reads, ["invoices", "orders", "products", "users"])
    assert mx["ok"]
    by = {r["table"]: r for r in mx["rows"]}
    assert by["orders"]["entries_dropped_for"] == ["a", "c"]
    assert by["orders"]["entries_kept_for"] == ["b"]
    assert by["users"]["entries_dropped_for"] == ["b"]
    assert by["invoices"]["entries_dropped_for"] == ["c"]
    assert by["products"]["entries_dropped_for"] == []


def test_invalidation_matrix_negative_controls() -> None:
    reads = {"a": ["orders"], "b": ["users"], "c": ["invoices", "orders"]}
    missed = invalidation_matrix(reads, cache_reads={**reads, "c": ["orders"]})
    assert not missed["ok"]  # the cache misses invoices for c: stale c
    bad = {r["table"]: r for r in missed["rows"]}["invoices"]
    assert not bad["ok"] and bad["entries_dropped_for"] == []
    over = invalidation_matrix(reads, cache_reads={**reads, "b": ["users", "orders"]})
    assert not over["ok"]  # b dropped on an orders write: not "nothing else"
    gone = invalidation_matrix(reads, cache_reads={"a": ["orders"], "c": ["invoices", "orders"]})
    assert not gone["ok"] and gone["reports_without_cache_map"] == ["b"]


def test_live_control_entry_reads_only_the_unrelated_table() -> None:
    writes = [
        {"what": "insert into users (unrelated table)", "table": "users"},
        {"what": "insert into orders (table the report reads)", "table": "orders"},
    ]
    assert control_reports(writes, {"r": ["orders"]}) == {"lma_control_users": ["users"]}


# ------------------------------------------------------------------ draft + sheet
def test_draft_from_graph_and_ladder_results(tmp_path: Path) -> None:
    m = load_manifest(DEMO / "manifest.yaml")
    g, _ = build_project(m)
    res = tmp_path / "optimize" / "monthly_revenue"
    res.mkdir(parents=True)
    shutil.copy(ROOT / "docs/evidence/optimization/optimization.json", res)
    y, sheet, data = draft_policy(
        m,
        g,
        ["monthly_revenue", "daily_revenue"],
        tmp_path / "optimize",
        DEMO / "optimization-policy.yaml",
    )
    assert "signoff" not in y
    f = tmp_path / "draft.yaml"
    f.write_text(y)
    p = load_policy(f, "monthly_revenue", project="demo", signers=[Key().signer])
    assert p.freshness == "max_staleness" and p.max_staleness_s == 300  # carried over
    assert not p.approved and p.status is not None and p.status.state == so.UNSIGNED
    d = load_policy(f, "daily_revenue")
    assert d.freshness == "real_time"  # no current policy: the safe default
    info = data["reports"]["monthly_revenue"]["info"]
    assert info["invalidated_by_writes_to"] == ["invoices", "orders"]
    assert info["invalidation_check"]["ok"]
    assert info["writers"]["orders"] == ["[shop-web/checkout.php:L12-L12]"]
    assert info["measured"]["fastest_live"]["step"] == "summary_table"
    assert data["reports"]["daily_revenue"]["info"]["measured"] is None
    for text in ("monthly_revenue", "Always live", "Up to 5 minutes", "Once a day", "Signature"):
        assert text in sheet
    assert "not measured yet" in sheet  # daily_revenue has no ladder run
    with pytest.raises(ValueError, match="no Report node"):
        draft_policy(m, g, ["nope"], tmp_path)


# ------------------------------------------------------------------ CLI (client side)
def test_cli_keygen_sign_verify(tmp_path: Path) -> None:
    from lma.cli_policy import policy_app

    run = CliRunner()
    r = run.invoke(policy_app, ["keygen", "--name", "QA", "--out", str(ROOT / "runs" / "k")])
    assert r.exit_code != 0 and not (ROOT / "runs" / "k").exists()  # never inside the repo
    keys = tmp_path / "client-keys"
    r = run.invoke(policy_app, ["keygen", "--name", "Example Client QA", "--out", str(keys)])
    assert r.exit_code == 0, r.output
    pem = keys / "example-client-qa.ed25519.pem"
    assert stat.S_IMODE(pem.stat().st_mode) == 0o600
    pub = re.search(r"public_key: (\S+)", r.output)
    assert pub is not None
    man = tmp_path / "manifest.yaml"
    man.write_text(
        yaml.safe_dump(
            {
                "project": "demo",
                "repos": [],
                "freshness_signers": [{"name": "Example Client QA", "public_key": pub.group(1)}],
            }
        )
    )
    pol = write(tmp_path, {"monthly_revenue": dict(ENTRY)})
    args = ["sign", str(man), "--report", "monthly_revenue", "--key", str(pem)]
    args += ["--signer", "Example Client QA", "--policy", str(pol)]
    r = run.invoke(policy_app, args, input="wrong\n")
    assert r.exit_code == 1 and "signoff" not in pol.read_text()  # confirmation refused
    r = run.invoke(policy_app, args, input="monthly_revenue\n")
    assert r.exit_code == 0, r.output
    m = load_manifest(man)
    p = load_policy(pol, "monthly_revenue", project=m.project, signers=m.freshness_signers)
    assert p.approved
    r = run.invoke(policy_app, ["verify", str(man), "--policy", str(pol)])
    assert r.exit_code == 0 and "verified" in r.output
    raw = yaml.safe_load(pol.read_text())
    raw["reports"]["monthly_revenue"]["max_staleness_s"] = 7200
    pol.write_text(yaml.safe_dump(raw))
    r = run.invoke(policy_app, ["verify", str(man), "--policy", str(pol)])
    assert "bad_signature" in r.output
