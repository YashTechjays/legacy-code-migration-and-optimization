"""Anti-forgery (CSRF) tokens in Mode B, for ASP.NET MVC actions marked
[ValidateAntiForgeryToken].

The legacy app only accepts such a POST with a token pair it issued itself: a cookie and a
hidden form field (`__RequestVerificationToken`), both written by `@Html.AntiForgeryToken()`
on the page that holds the form. Token values are random per issue, so they are never
recorded or compared. Instead:

  - the spec names the page that issues the token: the action of the same route that
    answers GET (MVC's form page). No such page: the endpoint is gated, not guessed.
  - the driver fetches that page just before the request (same cookie jar), takes the
    hidden field from the HTML and adds it to the form. Two extra cases send the request
    with the cookie but no field, and with a field that was not issued.
  - the migrated app checks tokens with app/antiforgery.py (same cookie and field names).
    Its tokens come from GET /antiforgery/token (JSON), which the driver uses on replay.

Not covered: tokens issued by the legacy app and checked by the migrated one (that needs
the machine key), so a form page and its POST action have to cut over together.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from lma.ir import IRGraph
    from lma.modeb.spec import Case, EndpointSpec

FIELD = "__RequestVerificationToken"
ISSUER = "/antiforgery/token"  # the migrated app's token endpoint (skeleton)
_ATTR = re.compile(r"\[[^\]]*\bValidateAntiForgeryToken(?:Attribute)?\b[^\]]*\]")
NO_PAGE = (
    "checks an anti-forgery token but no GET action on the same route issues one: "
    "needs a person to name the form page"
)
CONTRACT = (
    f"Anti-forgery: the legacy action is [ValidateAntiForgeryToken]. Check the token with "
    f"app.antiforgery.valid(request, form_value): the cookie and the form field are both "
    f'named {FIELD} (FastAPI: `token: str | None = Form(None, alias="{FIELD}")`; a '
    f"parameter cannot start with an underscore). A request whose token is missing or "
    f"wrong must change nothing and "
    f"answer like the recorded `antiforgery: missing` / `wrong` cases. Tokens are issued "
    f"by GET {ISSUER} (already in the app; do not change app/antiforgery.py or "
    f"app/routes/antiforgery_token.py). Cases marked `antiforgery: valid` were sent with a "
    f"fresh token pair; token values are never part of a recorded response."
)


def required(action_source: str, method: str, class_source: str = "") -> bool:
    """[ValidateAntiForgeryToken] on the action (its attribute lists, before the method
    name) or on the controller class (before the `class` keyword)."""
    own = re.split(rf"\b{re.escape(method)}\s*\(", action_source, maxsplit=1)[0]
    cls = re.split(r"\bclass\b", class_source, maxsplit=1)[0] if class_source else ""
    return bool(_ATTR.search(own) or _ATTR.search(cls))


def form_page(g: IRGraph, repo: str, route: str, action: str) -> str | None:
    """The action function that serves the form: same route, same controller, answering
    GET (or any verb). None when there is not exactly one."""
    cls = g.nodes[action].name.rpartition("::")[0]
    hits = []
    for e in g.edges.values():
        if e.kind.value != "EXPOSES" or e.src == action or e.src not in g.nodes:
            continue
        ep = g.nodes.get(e.dst)
        if ep is None or ep.repo != repo:
            continue
        verb, _, path = ep.name.partition(" ")
        same = g.nodes[e.src].name.rpartition("::")[0] == cls
        if same and path.lower() == route.lower() and verb in ("GET", "ANY"):
            hits.append(e.src)
    return hits[0] if len(hits) == 1 else None


def add_cases(spec: EndpointSpec, cases: list[Case]) -> list[Case]:
    """Every case carries a valid token; two more send the typical request without the
    form field and with a field that was never issued."""
    from dataclasses import replace

    for c in cases:
        c.antiforgery = "valid"
    typical = cases[0]
    extra = [
        replace(typical, id="token-missing", antiforgery="missing",
                why="anti-forgery cookie sent, form field missing"),
        replace(typical, id="token-wrong", antiforgery="wrong",
                why="anti-forgery form field that was never issued"),
    ]  # fmt: skip
    return cases + extra


def payload(spec: EndpointSpec, target: bool) -> dict[str, Any] | None:
    """What the driver needs: the field name and where this side issues tokens."""
    af = getattr(spec, "antiforgery", None)
    if not af:
        return None
    return {"field": af["field"], "page": {"path": ISSUER, "query": {}} if target else af["page"]}
