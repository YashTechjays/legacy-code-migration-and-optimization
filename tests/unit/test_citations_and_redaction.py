from lma.agents.citations import check_citations
from lma.gateway.redact import redact

SEEN = [{"repo": "shop-web", "path": "checkout.php", "line_start": 8, "line_end": 20}]


def test_valid_and_invalid_citations() -> None:
    answer = (
        "Checkout writes orders in place_order [shop-web/checkout.php:L11-L11].\n"
        "It also calls a payment gateway [shop-web/pay.php:L1-L3].\n"
        "Lines outside the evidence span [shop-web/checkout.php:L40-L41]."
    )
    r = check_citations(answer, SEEN)
    assert (r.total, r.valid) == (3, 1)
    assert r.invalid == ["[shop-web/pay.php:L1-L3]", "[shop-web/checkout.php:L40-L41]"]
    assert not r.ok


def test_uncited_claims_detected() -> None:
    answer = (
        "## Flow\n"
        "- place_order writes the orders table and order_items table in the shop database\n"
        "- The audit URL comes from AUDIT_URL, which is unknown statically and not resolved\n"
        "- place_order [shop-web/checkout.php:L8-L20]"
    )
    r = check_citations(answer, SEEN)
    assert r.ok
    assert len(r.uncited_claims) == 1 and "order_items" in r.uncited_claims[0]


def test_redaction_patterns() -> None:
    cases = {
        "mysql_connect('h', 'u', 'pw12345')": "pw12345",
        "$cfg = array('password' => 'hunter22');": "hunter22",
        "define('DB_PASS', 'letmein1');": "letmein1",
        "mysql://app:p4ss@db/acme": "p4ss",
        "token sk-ant-api03-AbCdEfGhIjKlMnOpQrSt": "sk-ant-api03",
        "-----BEGIN RSA PRIVATE KEY-----\nMIIabc\n-----END RSA PRIVATE KEY-----": "MIIabc",
    }
    for text, secret in cases.items():
        r = redact(text)
        assert secret not in r.text and r.count >= 1, text


def test_redaction_leaves_code_alone() -> None:
    code = (
        "define('BILLING_API_URL', 'http://billing.acme.local');\n"
        'mysql_query("SELECT * FROM users WHERE id=$id");\n'
        "sha256 9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"
    )
    assert redact(code).text == code


def test_list_lead_in_needs_a_cite_or_a_bare_label() -> None:
    """Seen live (Q3, 2026-12-04): a lead-in sentence with a claim and no cite is rejected;
    the answerer-v6 rule allows a bare label ending in ':' above cited bullets."""
    bullet = "  - `notify_by_email` in lib [shop-web/checkout.php:L9-L9]"
    claim = "- Possible targets, not proven: `lib/notify.php` defines two matching functions."
    label = "- Possible targets, not proven (names fit the `notify_by_` pattern):"
    assert check_citations(f"{claim}\n{bullet}", SEEN).uncited_claims
    assert not check_citations(f"{label}\n{bullet}", SEEN).uncited_claims


def test_not_found_lines_need_no_cite_but_claims_still_do() -> None:
    """Golden case demo-refunds: an honest "nothing found" line was rejected twice."""
    seen = [{"repo": "shop-web", "path": "checkout.php", "line_start": 12, "line_end": 12}]
    ok = ("I couldn't find where refunds are processed in any of the three repos.\n"
          "- No refund function or table was found by search_code or find_db_usage.\n"
          "- Checkout writes orders [shop-web/checkout.php:L12-L12]")  # fmt: skip
    assert not check_citations(ok, seen).uncited_claims
    claim = "There is no index on orders.created_at, so the date filter scans the table."
    assert check_citations(claim, seen).uncited_claims  # a claim, not a search result
