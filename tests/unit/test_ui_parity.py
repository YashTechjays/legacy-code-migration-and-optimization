"""UI parity comparison (rung 6): normalisation and per-check verdicts, no browser."""

from __future__ import annotations

import copy
from typing import Any

from lma.verification.ui_parity import (
    compare_all,
    compare_capture,
    norm_url,
    parse_body,
    rung6_detail,
)


def _cap(**kw: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": "base",
        "text": ["Checkout", "Generated 2026-12-07 10:01:02", "Total\xa0 due"],
        "forms": [
            {
                "name": "quick_find",
                "action": "http://127.0.0.1:8000/search.php",
                "method": "get",
                "fields": [
                    {"tag": "input", "type": "text", "name": "keywords", "required": False},
                    {"tag": "input", "type": "hidden", "name": "osCsid", "value": "ab" * 16},
                    {
                        "tag": "select",
                        "type": "select-one",
                        "name": "currency",
                        "options": [{"value": "USD", "label": "U.S. Dollar"}],
                    },
                ],
            }
        ],
        "links": [
            {"href": "http://127.0.0.1:8000/index.php?cPath=1&osCsid=" + "c" * 32, "text": "HW"},
            {"href": "http://www.oscommerce.com/", "text": "osCommerce"},
        ],
        "shot_diff": {"ratio": 0.001},
    }
    base.update(kw)
    return base


def _port(legacy: dict[str, Any]) -> dict[str, Any]:
    """The same page as the port shows it: other origin, no session ids, other timestamp."""
    p = copy.deepcopy(legacy)
    p["text"] = ["Checkout", "Generated 2026-12-07 11:22:33", "Total due"]
    p["forms"][0]["action"] = "http://127.0.0.1:8001/search.php"
    p["forms"][0]["fields"] = [f for f in p["forms"][0]["fields"] if f["name"] != "osCsid"]
    p["links"][0]["href"] = "/index.php?cPath=1"
    return p


def test_norm_url_strips_local_origin_and_session_ids() -> None:
    assert norm_url("http://127.0.0.1:8000/a.php?x=1&osCsid=" + "f" * 32) == "/a.php?x=1"
    assert norm_url("http://localhost:8001/a.php?PHPSESSID=1") == "/a.php"
    assert norm_url("http://www.oscommerce.com") == "http://www.oscommerce.com/"
    assert norm_url("/b.php#top") == "/b.php#top"


def test_same_page_on_another_origin_without_session_ids_passes() -> None:
    legacy = _cap()
    res = compare_capture(legacy, _port(legacy))
    assert res.ok, res.problems


def test_missing_field_renamed_link_and_text_change_fail_their_checks() -> None:
    legacy = _cap()
    port = _port(legacy)
    port["forms"][0]["fields"].pop(0)
    port["links"][0]["href"] = "/index.php?cPath=2"
    port["text"][0] = "Check out"
    res = compare_capture(legacy, port)
    assert not res.ok
    assert res.checks == {
        "text": False, "forms": False, "links": False, "interactions": True, "screenshot": True,
    }  # fmt: skip
    assert any("Check out" in p for p in res.problems)


def test_select_options_and_hidden_values_count() -> None:
    legacy = _cap()
    port = _port(legacy)
    port["forms"][0]["fields"][1]["options"] = [{"value": "EUR", "label": "Euro"}]
    assert not compare_capture(legacy, port).checks["forms"]


def test_screenshot_threshold_and_missing_diff() -> None:
    legacy = _cap()
    port = _port(legacy)
    port["shot_diff"] = {"ratio": 0.05, "size_legacy": [1280, 900], "size_new": [1280, 950]}
    res = compare_capture(legacy, port, shot_threshold=0.01)
    assert not res.checks["screenshot"] and res.shot_ratio == 0.05
    port.pop("shot_diff")
    assert not compare_capture(legacy, port).checks["screenshot"]


def test_interactions_compare_submitted_fields_and_dialogs() -> None:
    sent = {"method": "POST", "url": "http://127.0.0.1:8000/checkout.php",
            "body": "total=12.50&osCsid=" + "a" * 32,
            "content_type": "application/x-www-form-urlencoded"}  # fmt: skip
    legacy = _cap(interaction={"steps": [{"n": 0, "ok": True}], "requests": [sent],
                               "dialogs": [], "text": ["Checkout"]})  # fmt: skip
    port = _port(legacy)
    port["interaction"]["requests"] = [sent | {"url": "/checkout.php", "body": "total=12.50"}]
    assert compare_capture(legacy, port).ok
    port["interaction"]["requests"][0]["body"] = "amount=12.50"
    port["interaction"]["dialogs"] = ["Please enter a total"]
    res = compare_capture(legacy, port)
    assert not res.checks["interactions"]
    assert any("submitted" in p for p in res.problems) and any("dialogs" in p for p in res.problems)


def test_parse_body_formats() -> None:
    assert parse_body("a=1&b=", "application/x-www-form-urlencoded") == [("a", "1"), ("b", "")]
    mp = '--XX\r\nContent-Disposition: form-data; name="q"\r\n\r\nhi\r\n--XX--\r\n'
    assert parse_body(mp, "multipart/form-data; boundary=XX") == [("q", "hi")]
    assert parse_body('{"x": 1}', "application/json") == [("x", "1")]


def test_compare_all_counts_hidden_failures_and_detail() -> None:
    legacy = _cap()
    hidden = _cap(id="data-rename", hidden=True, text=["Checkout Zq"])
    bad = _port(hidden)
    bad["text"] = ["Checkout"]
    rep = compare_all([legacy, hidden], [_port(legacy), bad])
    assert rep["passed"] == 1 and rep["hidden_failed"] == ["data-rename"]
    assert rep["visible_failed"] == []
    assert rep["per_check"]["text"] == 1
    assert rung6_detail(rep).startswith("1/2 screens identical (incl. 1 hidden)")
    missing = compare_all([legacy], [])
    assert missing["passed"] == 0 and "no capture" in missing["cases"][0]["problems"][0]


def test_volatile_values_do_not_hide_real_differences() -> None:
    from lma.verification.ui_parity import mask_machine, norm_field, norm_text

    assert norm_text("LMA, 12/8/2026 10:43:07 AM") == norm_text("LMA, 12/8/2026 9:01:59 PM")
    assert norm_text("due 12/8/2026") != norm_text("due 12/9/2026")  # a plain date is kept
    tok = {"tag": "input", "type": "hidden", "name": "__RequestVerificationToken"}
    assert norm_field({**tok, "value": "abc"}) == norm_field({**tok, "value": "xyz"})
    other = {"tag": "input", "type": "hidden", "name": "Id"}
    assert norm_field({**other, "value": "1"}) != norm_field({**other, "value": "2"})
    a = mask_machine({"text": ["LMA-BAKE-202612, hi"]}, ["LMA-BAKE-202612", "lma-render"])
    b = mask_machine({"text": ["lma-render, hi"]}, ["LMA-BAKE-202612", "lma-render"])
    assert a == b and mask_machine({"text": ["other-box, hi"]}, ["lma-render"]) != b
    assert mask_machine({"t": "a b"}, ["", "ab"]) == {"t": "a b"}  # short / empty: no mask


def test_generated_token_position_is_ignored_but_field_order_is_not() -> None:
    from lma.verification.ui_parity import norm_form

    tok = {"tag": "input", "type": "hidden", "name": "__RequestVerificationToken", "value": "x"}
    a = {"tag": "input", "type": "text", "name": "Name"}
    b = {"tag": "input", "type": "text", "name": "Price"}
    assert norm_form({"fields": [tok, a, b]}) == norm_form(
        {"fields": [a, b, {**tok, "value": "y"}]}
    )
    assert norm_form({"fields": [tok, a, b]}) != norm_form({"fields": [tok, b, a]})
    assert norm_form({"fields": [tok, a, b]}) != norm_form({"fields": [a, b]})  # token missing
