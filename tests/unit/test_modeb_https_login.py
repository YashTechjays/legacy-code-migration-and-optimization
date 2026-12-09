"""Mode B HTTPS stubs and login flows: throwaway certificates, the TLS stub, address
resolution, credentials, sequence cases, compare, session helper."""

from __future__ import annotations

import socket
import ssl
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from cryptography import x509

from lma.graph.build import build_project
from lma.ingest.manifest import load_manifest
from lma.modeb.compare import compare_all, compare_case
from lma.modeb.login import (
    derive_credentials,
    link_logins,
    login_scheme,
    password_hash,
    password_scheme,
)
from lma.modeb.outbound import find_outbound
from lma.modeb.run import ModeBConfig, guards, visible_spec
from lma.modeb.skeleton import session as sess
from lma.modeb.sources.php import PhpSource
from lma.modeb.spec import EndpointSpec, http_stubs, seed_rows
from lma.modeb.stack import STUBS_PY
from lma.modeb.tls import make_tls, php_trust_flags, python_trust_env

ROOT = Path(__file__).parents[2]
HOST, OTHER = "payouts.example.test", "rates.example.test"


# ---------------------------------------------------------------- certificates
def test_make_tls_writes_a_fresh_ca_and_host_certs_but_never_the_ca_key(tmp_path: Path) -> None:
    files = make_tls(tmp_path / "tls", [HOST, OTHER])
    names = sorted(p.name for p in (tmp_path / "tls").iterdir())
    assert names == sorted(["ca.pem", f"{HOST}.pem", f"{HOST}.key.pem", f"{OTHER}.pem",
                            f"{OTHER}.key.pem"])  # fmt: skip
    ca = x509.load_pem_x509_certificate(files.ca.read_bytes())
    leaf = x509.load_pem_x509_certificate(files.certs[HOST][0].read_bytes())
    assert ca.extensions.get_extension_for_class(x509.BasicConstraints).value.ca
    san = leaf.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    assert san.get_values_for_type(x509.DNSName) == [HOST]
    assert leaf.issuer == ca.subject
    leaf.verify_directly_issued_by(ca)  # signed by this run's CA
    assert (leaf.not_valid_after_utc - leaf.not_valid_before_utc).days <= 2
    assert (files.certs[HOST][1].stat().st_mode & 0o777) == 0o600
    again = make_tls(tmp_path / "tls", [HOST])  # a new run: new CA, old material gone
    assert again.ca.read_bytes() != ca.public_bytes(encoding=_pem())
    assert not (tmp_path / "tls" / f"{OTHER}.pem").exists()
    with pytest.raises(ValueError):
        make_tls(tmp_path / "x", ["bad host/../"])


def _pem() -> Any:
    from cryptography.hazmat.primitives.serialization import Encoding

    return Encoding.PEM


def test_trust_flags_point_only_the_sandbox_at_the_ca() -> None:
    assert php_trust_flags("/lma/tls/ca.pem") == [
        "-d", "curl.cainfo=/lma/tls/ca.pem", "-d", "openssl.cafile=/lma/tls/ca.pem"
    ]  # fmt: skip
    env = python_trust_env("/lma/tls/ca.pem")
    assert set(env) == {"SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE"}


# ---------------------------------------------------------------- TLS stub
def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _start(ns: dict[str, Any], tls_dir: Path, stubs: list[dict[str, Any]]) -> list[Any]:
    return list(ns["start_stubs"](stubs, str(tls_dir)))


def _https(port: int, host: str, ctx: ssl.SSLContext, body: bytes = b"account=acct-1") -> bytes:
    with (
        socket.create_connection(("127.0.0.1", port), timeout=5) as raw,
        ctx.wrap_socket(raw, server_hostname=host) as s,
    ):
        s.sendall(
            b"POST /v1/payouts HTTP/1.1\r\nHost: " + host.encode()
            + b"\r\nContent-Type: application/x-www-form-urlencoded\r\nContent-Length: "
            + str(len(body)).encode() + b"\r\nConnection: close\r\n\r\n" + body
        )  # fmt: skip
        out = b""
        while chunk := s.recv(4096):
            out += chunk
        return out


def _stub_ns() -> dict[str, Any]:
    ns: dict[str, Any] = {}
    exec(compile(STUBS_PY, "stubs", "exec"), ns)  # noqa: S102 - our own driver code
    return ns


def test_tls_stub_serves_trusted_clients_picks_certs_by_sni_and_records(tmp_path: Path) -> None:
    files = make_tls(tmp_path, [HOST, OTHER])
    ns, port = _stub_ns(), _free_port()
    resp = {"method": "ANY", "path": "/v1/payouts", "status": 200,
            "content_type": "application/json", "body": '{"id":"po_1"}'}  # fmt: skip
    servers = _start(ns, tmp_path, [
        {"host": HOST, "port": port, "scheme": "https", "responses": [resp]},
        {"host": OTHER, "port": port, "scheme": "https", "responses": []},
    ])  # fmt: skip
    try:
        assert len(servers) == 1  # one server per port, several hosts
        trusted = ssl.create_default_context(cafile=str(files.ca))
        out = _https(port, HOST, trusted)
        assert out.startswith(b"HTTP/1.0 200") and out.endswith(b'{"id":"po_1"}')
        out = _https(port, OTHER, trusted)  # SNI: the other host's certificate verifies too
        assert out.endswith(b"{}")
        calls = ns["calls"]
        want = {"method": "POST", "scheme": "https", "host": HOST, "path": "/v1/payouts"}
        assert calls[0] == want | {"query": {}, "body": {"account": "acct-1"}}
        assert calls[1]["host"] == OTHER
        # a client that does not trust the run's CA fails, and the stub records it
        with pytest.raises(ssl.SSLCertVerificationError):
            _https(port, HOST, ssl.create_default_context())
        time.sleep(0.2)
        assert "tls_error" in calls[-1]
        # a certificate for one host does not pass for a name it was not made for
        with pytest.raises(ssl.SSLCertVerificationError):
            _https(port, "evil.example.test", trusted)
    finally:
        for s in servers:
            s.shutdown()
            s.server_close()


# ---------------------------------------------------------------- addresses
CONFIG = """<?php
define('PAYOUT_HOST', 'payouts.example.test');
define('PAYOUT_URL', 'https://' . PAYOUT_HOST . '/v1'); // built from constants
function payout_api($path, $fields) {
    $ch = curl_init(PAYOUT_URL . $path);
    curl_setopt($ch, CURLOPT_POSTFIELDS, http_build_query($fields));
}
function request_payout() { return payout_api('/payouts', array()); }
"""


def test_addresses_built_from_constants_resolve_and_runtime_ones_stay_gated() -> None:
    out = find_outbound(CONFIG)
    assert list(out.stubs) == [("https", HOST, 443)] and not out.problems and out.verifies_tls
    wrapper = """function get_json($url) { $ch = curl_init($url); }
    define('RATES', 'http://rates.internal:8080');
    get_json(RATES . '/eur'); get_json(RATES . '/usd');"""
    assert list(find_outbound(wrapper).stubs) == [("http", "rates.internal", 8080)]
    gated = {
        "$ch = curl_init(getenv('PAY_URL') . '/x');": "environment variable PAY_URL",
        "$ch = curl_init($_GET['callback']);": "taken from the request",
        "$ch = curl_init('https://' . $tenant . '.example.test/x');": "$tenant",
        "$u = 'http://a.test'; $u = 'http://b.test'; curl_init($u);": "assigned 2 different",
        "function f($u) { curl_init($u); } f($_POST['u']);": "parameter of f()",
        "$fp = fsockopen('mail.example.test', 25);": "raw socket",
    }
    for code, why in gated.items():
        problems = find_outbound(code).problems
        assert problems and why in problems[0], (code, problems)
    # local files and php://input are not calls to another service
    assert find_outbound("file_get_contents('php://input'); fopen($path, 'r');").sites == 0


def test_client_certs_pinning_and_own_ca_bundles_stay_with_a_person() -> None:
    base = "$ch = curl_init('https://bank.example.test/pay');\n"
    for opt, why in (
        ("curl_setopt($ch, CURLOPT_SSLCERT, '/etc/client.pem');", "client certificate"),
        ("curl_setopt($ch, CURLOPT_PINNEDPUBLICKEY, 'sha256//abc');", "pins"),
        ("curl_setopt($ch, CURLOPT_CAINFO, '/etc/bank-ca.pem');", "own CA bundle"),
    ):
        _, problem = http_stubs(base + opt, [])
        assert why in problem and "needs a person" in problem
    off = find_outbound(base + "curl_setopt($ch, CURLOPT_SSL_VERIFYPEER, false);")
    assert not off.problems and not off.verifies_tls


# ---------------------------------------------------------------- login
def test_password_schemes_are_reproduced_or_named() -> None:
    p = "$pw = $_POST['password'];\n"
    assert password_scheme(p + "if ($row['h'] === md5($pw))", "password") == ("md5", "", None)
    assert password_scheme("sha1($_POST['password'])", "password")[0] == "sha1"
    assert password_scheme(p + "hash('sha256', $pw)", "password")[0] == "sha256"
    assert password_scheme(p + "if ($row['pw'] == $pw)", "password")[0] == "plain"
    assert password_scheme(p + "password_verify($pw, $row['h'])", "password")[0] == "bcrypt"
    hashed, why, _ = password_scheme(p + "crypt($pw, $row['h'])", "password")
    assert hashed is None and "does not reproduce" in why


def test_salted_schemes_literal_constant_variable_and_column() -> None:
    p = "$pw = $_POST['password'];\n"
    before = {"text": "s3:", "side": "before"}
    assert password_scheme(p + "md5('s3:' . $pw)", "password") == ("md5", "", before)
    assert password_scheme(p + "define('SALT', 's3:');\nsha1(SALT . $pw)", "password") == (
        "sha1", "", before)  # fmt: skip
    assert password_scheme(p + "$salt = \"s3:\";\nhash('sha256', $pw . $salt)", "password") == (
        "sha256", "", {"text": "s3:", "side": "after"})  # fmt: skip
    col = {"col": "salt", "side": "before"}
    assert password_scheme(p + "md5($row['salt'] . $pw)", "password") == ("md5", "", col)
    assert password_scheme(p + "$s = $row->salt;\nmd5($s . $pw)", "password") == ("md5", "", col)
    # a salt that is not one fixed text, an unknown algorithm, a nested call: named, not guessed
    for code, word in (
        ("md5(SALT . $pw)", "SALT is not one fixed text"),
        ("$s = make_salt();\nmd5($s . $pw)", "$s is not one fixed text"),
        ("hash('whirlpool', 'x' . $pw)", "whirlpool"),
        ("md5($a . $b . $pw)", "not reproduced"),
    ):
        hashed, why, salt = password_scheme(p + code, "password")
        assert hashed is None and salt is None and word in why, (code, why)


def test_seeded_hashes_match_what_the_code_computes() -> None:
    import hashlib

    import bcrypt

    cred = {"hash": "md5", "salt": {"text": "s3:", "side": "before"}}
    assert password_hash(cred, 2) == hashlib.md5(b"s3:lma-pass-2").hexdigest()  # noqa: S324
    cred = {"hash": "sha1", "salt": {"col": "salt", "side": "after"}}
    assert password_hash(cred, 1) == hashlib.sha1(b"lma-pass-1salt-1").hexdigest()  # noqa: S324
    assert login_scheme(cred) == "sha1, salt column salt after the password"
    stored = password_hash({"hash": "bcrypt"}, 1)
    assert stored.startswith("$2y$04$") and len(stored) == 60
    assert stored == password_hash({"hash": "bcrypt"}, 1)  # fixed salt: the same seed every run
    assert bcrypt.checkpw(b"lma-pass-1", stored.encode())
    assert not bcrypt.checkpw(b"lma-pass-2", stored.encode())


def _login_spec() -> EndpointSpec:
    return EndpointSpec("p", "r", "/login.php", "login.php", "", "ANY",
                        inputs={"POST": ["username", "password"]}, reads=["users"],
                        session_writes=["uid"])  # fmt: skip


def test_bcrypt_and_salt_column_credentials_need_columns_that_fit() -> None:
    code = ("$row = q(\"SELECT id, password_hash FROM users WHERE username = '$u'\");\n"
            "if (password_verify($_POST['password'], $row['password_hash'])) "
            "{ $_SESSION['uid'] = 1; }")  # fmt: skip
    cols = {
        "users": [("id", "INT"), ("username", "VARCHAR(64)"), ("password_hash", "VARCHAR(255)")]
    }
    cred, why = derive_credentials(_login_spec(), code, cols)
    assert cred is not None and cred["hash"] == "bcrypt" and "salt" not in cred, why
    cols["users"][2] = ("password_hash", "CHAR(32)")
    cred, why = derive_credentials(_login_spec(), code, cols)
    assert cred is None and "too short" in why
    salted = ("$row = q(\"SELECT id, salt, password_hash FROM users WHERE username = '$u'\");\n"
              "if ($row['password_hash'] === md5($row['salt'] . $_POST['password'])) "
              "{ $_SESSION['uid'] = 1; }")  # fmt: skip
    cols = {"users": [("id", "INT"), ("username", "VARCHAR(64)"), ("salt", "VARCHAR(16)"),
                      ("password_hash", "CHAR(32)")]}  # fmt: skip
    cred, why = derive_credentials(_login_spec(), salted, cols)
    assert cred is not None and cred["salt"] == {"col": "salt", "side": "before"}, why
    cols["users"][2] = ("salt", "INT")
    cred, why = derive_credentials(_login_spec(), salted, cols)
    assert cred is None and "salt column" in why


@pytest.fixture(scope="module")
def account() -> list[EndpointSpec]:
    m = load_manifest(ROOT / "demo-targets/manifest-account.yaml")
    g, _ = build_project(m)
    repo = next(r for r in m.repos if r.name == "account-web")
    prep = PhpSource().prepare(m, repo, m.repo_root(repo), g, ModeBConfig(phpstan=False),
                               lambda _e, _d: None)  # fmt: skip
    return prep.specs


def test_demo_login_endpoint_and_its_dependent_are_derived(account: list[EndpointSpec]) -> None:
    login, payout = account  # the login endpoint comes first (dependency order)
    assert login.route == "/login.php" and login.session_writes == ["user_id"]
    assert "SESSION" not in login.inputs  # written there, not read: nothing to prime
    c = login.credentials or {}
    assert (c["table"], c["user_col"], c["pass_col"], c["hash"]) == (
        "user_logins", "username", "password_md5", "md5"
    )  # fmt: skip
    assert c["users"][0] == {"row": 1, "username": "username-1", "password": "lma-pass-1"}
    ids = {x.id for x in login.cases}
    assert {"login-ok-1", "login-bad-password", "login-unknown-user", "login-upper"} <= ids
    assert payout.login and payout.login["route"] == "/login.php"
    assert payout.login["keys"] == ["user_id"]
    seq = [x for x in payout.cases if x.steps]
    assert [x.id for x in seq] == ["login-seq-1", "login-seq-2", "login-seq-bad-password",
                                   "login-seq-unknown-user"]  # fmt: skip
    assert all(x.session is None for x in seq)  # no priming: the jar carries the session
    step = seq[0].steps[0] if seq[0].steps else {}
    assert step["path"] == "/login.php"
    assert step["form"] == {"username": "username-1", "password": c["users"][0]["password"]}
    assert any(x.hidden for x in seq) and not all(x.hidden for x in seq)
    assert [st["base"] for st in payout.stubs] == ["https://payouts.example.test"]
    assert not payout.unsupported


def test_only_the_endpoint_pulls_in_its_login(account: list[EndpointSpec]) -> None:
    m = load_manifest(ROOT / "demo-targets/manifest-account.yaml")
    g, _ = build_project(m)
    repo = next(r for r in m.repos if r.name == "account-web")
    seen: list[Any] = []
    prep = PhpSource().prepare(m, repo, m.repo_root(repo), g,
                               ModeBConfig(phpstan=False, only={"/payout.php"}),
                               lambda e, d: seen.append((e, d)))  # fmt: skip
    assert [s.route for s in prep.specs] == ["/login.php", "/payout.php"]
    assert ("login_dependency", {"unit": "/payout.php", "login": "/login.php"}) in seen


def test_seed_stores_the_synthetic_password_as_the_code_hashes_it(
    account: list[EndpointSpec],
) -> None:
    cred = account[0].credentials or {}
    cols = {"user_logins": [("id", "INT"), ("username", "VARCHAR(64)"),
                            ("password_md5", "CHAR(32)")]}  # fmt: skip
    rows = seed_rows(cols, 3, credentials=cred)
    assert password_hash(cred, 1) == "857e029a7469bdf13195229fa54a1832"  # md5("lma-pass-1")
    assert rows[0].endswith("VALUES (1, 'username-1', '857e029a7469bdf13195229fa54a1832')")


def test_link_logins_does_not_pick_between_two_logins() -> None:
    def spec(route: str, **kw: Any) -> EndpointSpec:
        s = EndpointSpec("p", "r", route, route.lstrip("/"), "^x", "ANY")
        for k, v in kw.items():
            setattr(s, k, v)
        return s

    cred = {"route": "/a.php", "users": []}
    a = spec("/a.php", credentials=cred, session_writes=["uid"], session=True)
    b = spec("/b.php", credentials=dict(cred, route="/b.php"), session_writes=["uid"],
             session=True)  # fmt: skip
    t = spec("/t.php", session=True, inputs={"SESSION": ["uid"]})
    link_logins([a, b, t])
    assert t.login is None and "/a.php, /b.php" in t.login_note
    link_logins([a, t])
    assert t.login and t.login["route"] == "/a.php"


def test_derive_credentials_names_what_it_cannot_reproduce() -> None:
    s = EndpointSpec("p", "r", "/l.php", "l.php", "^l", "ANY")
    s.inputs = {"POST": ["user", "pass"]}
    s.session_writes = ["uid"]
    s.reads = ["accounts"]
    cols = {"accounts": [("id", "INT"), ("user", "VARCHAR(20)"), ("pass_hash", "CHAR(40)")]}
    code = "$p = $_POST['pass']; password_verify($p, $row['pass_hash']); $row['user'];"
    cred, why = derive_credentials(s, code, cols)
    assert cred is None and "bcrypt" in why
    s.session_writes = []
    assert derive_credentials(s, code, cols) == (None, "")  # not a login: no session write


# ---------------------------------------------------------------- compare
def _r(**kw: Any) -> dict[str, Any]:
    return {"status": 200, "content_type": "text/html", "location": None, "body": "ok",
            "db_diff": {}} | kw  # fmt: skip


def test_sequences_are_compared_step_by_step() -> None:
    login_ok = _r(method="POST", path="/login.php", status=302, location="payout.php",
                  session_after={"user_id": "1"})  # fmt: skip
    rec = _r(id="login-seq-1", steps=[login_ok], session_after={"user_id": "1"})
    assert compare_case(rec, _r(id="login-seq-1", steps=[dict(login_ok)],
                                session_after={"user_id": 1})) == []  # fmt: skip
    failed = {"user_logins": {"added": [{"failed_logins": 11}], "removed": []}}
    wrong_step = dict(login_ok, status=401, session_after={}, db_diff=failed)
    problems = compare_case(rec, _r(id="login-seq-1", steps=[wrong_step],
                                    session_after={"user_id": "1"}))  # fmt: skip
    assert problems[0] == "step 1 (POST /login.php): status 401 != recorded 302"
    assert any("step 1 (POST /login.php): session after" in p for p in problems)
    missing = compare_case(rec, _r(id="login-seq-1", session_after={"user_id": "1"}))
    assert missing == ["sequence: 0 step(s) answered, recorded 1"]
    # a database problem inside a step counts as a database problem
    only_db = dict(login_ok, db_diff={"user_logins": {"added": [{"x": 1}], "removed": []}})
    out = compare_all([rec], [_r(id="login-seq-1", steps=[only_db],
                                 session_after={"user_id": "1"})])  # fmt: skip
    assert out["responses_ok"] and not out["db_ok"]


def test_outbound_scheme_is_compared_but_old_recordings_still_match() -> None:
    call = {"method": "POST", "host": HOST, "path": "/v1/payouts", "query": {}, "body": {}}
    rec = _r(outbound=[dict(call, scheme="https")])
    assert compare_case(rec, _r(outbound=[dict(call, scheme="https")])) == []
    assert compare_case(rec, _r(outbound=[dict(call, scheme="http")]))
    assert compare_case(rec, _r(outbound=[{"tls_error": "unknown ca", "port": 443}]))
    old = _r(outbound=[call])  # recorded before the scheme was recorded
    assert compare_case(old, _r(outbound=[dict(call, scheme="http")])) == []


# ---------------------------------------------------------------- new app helpers
class _Resp:
    def __init__(self) -> None:
        self.cookies: dict[str, str] = {}

    def set_cookie(self, name: str, value: str, path: str = "/") -> None:
        self.cookies[name] = value


def test_session_helper_starts_and_regenerates_sessions(tmp_path: Path, monkeypatch: Any) -> None:
    monkeypatch.setenv("SESSION_DIR", str(tmp_path))
    req = SimpleNamespace(cookies={}, state=SimpleNamespace())
    resp = _Resp()
    sess.save(req, {"user_id": "1"}, resp)  # type: ignore[arg-type]
    sid = resp.cookies["PHPSESSID"]
    assert len(sid) == 26 and (tmp_path / f"sess_{sid}").read_bytes() == b'user_id|s:1:"1";'
    req2 = SimpleNamespace(cookies={"PHPSESSID": sid}, state=SimpleNamespace())
    resp2 = _Resp()
    sess.regenerate(req2, resp2)  # type: ignore[arg-type]
    new = resp2.cookies["PHPSESSID"]
    assert new != sid and not (tmp_path / f"sess_{sid}").exists()
    assert sess.load(req2) == {"user_id": "1"}  # type: ignore[arg-type]
    sess.save(SimpleNamespace(cookies={}, state=SimpleNamespace()), {"x": 1})  # type: ignore[arg-type]
    assert len(list(tmp_path.iterdir())) == 1  # no cookie, no response: nothing written


def test_contract_and_guard_for_https_and_login(account: list[EndpointSpec]) -> None:
    login, payout = account
    rec = {"results": [], "seed": [], "tables": []}
    contract = " ".join(visible_spec(payout, rec)["contract"])
    assert "certificate checks ON" in contract and "Login flow" in contract
    assert "regenerate" in " ".join(visible_spec(login, rec)["contract"])
    replay = {"hidden_failed": [], "visible_failed": []}
    code = "httpx.post(url, data=d, verify=False)"
    fired = guards(payout, rec, code + " payouts", replay)
    assert fired == ["the port switches TLS certificate checks off; the legacy code keeps them on"]
    assert guards(payout, rec, "httpx.post(url, data=d) payouts", replay) == []
