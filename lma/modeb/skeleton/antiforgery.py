"""Anti-forgery tokens for form posts (the legacy app used ASP.NET's
[ValidateAntiForgeryToken]): a cookie and a form field with the legacy names. The field is
an HMAC of the cookie under ANTIFORGERY_KEY, so a request needs a pair this app issued.

Set ANTIFORGERY_KEY (the same value on every instance) in production; without it a random
key is used and tokens stop working when the process restarts."""

import hashlib
import hmac
import os
import secrets

from fastapi import APIRouter, Request, Response

FIELD = "__RequestVerificationToken"
COOKIE = FIELD
router = APIRouter()  # included by app/routes/antiforgery_token.py
_KEY = os.environ.get("ANTIFORGERY_KEY", "").encode() or secrets.token_bytes(32)


def _sign(cookie: str) -> str:
    return hmac.new(_KEY, cookie.encode(), hashlib.sha256).hexdigest()


def issue(request: Request, response: Response) -> str:
    """The form field value for this caller; sets the cookie when the caller has none."""
    cookie = request.cookies.get(COOKIE) or ""
    if not cookie:
        cookie = secrets.token_urlsafe(32)
        response.set_cookie(COOKIE, cookie, httponly=True, samesite="lax", path="/")
    return _sign(cookie)


def valid(request: Request, form_value: str | None) -> bool:
    """True when the form field belongs to the caller's cookie."""
    cookie = request.cookies.get(COOKIE) or ""
    if not cookie or not form_value:
        return False
    return hmac.compare_digest(_sign(cookie), str(form_value))


@router.get("/antiforgery/token")
def token(request: Request, response: Response) -> dict[str, str]:
    """A token pair for a form post: the cookie, and the field value in the JSON. The
    pages or the front end that hold the forms call it before they post."""
    response.headers["Cache-Control"] = "no-store"
    return {"field": FIELD, "token": issue(request, response)}
