# Anti-forgery tokens, a live write on SQL Server, hashed logins (9 Dec 2026)

Three gaps from `docs/evidence/b2-sqlserver/README.md` and the D28 list, closed here
(D28 addendum 3).

## 1. Anti-forgery tokens for ASP.NET MVC actions (`lma/modeb/antiforgery.py`)

An action marked `[ValidateAntiForgeryToken]` only accepts a POST with a cookie and a hidden
form field the app issued itself. Mode B now:

- finds the page that issues the token (the GET action on the same route; none = gated);
- fetches that page before each case, takes the hidden field and posts it with the cookie;
- adds two cases: the field missing, and a field that was never issued;
- gives the migrated app `app/antiforgery.py` (same cookie and field names, HMAC pair) and
  `GET /antiforgery/token`, which the replay uses;
- never records or compares token values, only whether a token was issued.

Also fixed on the way: `[ActionName("Delete")]` now gives the route `/Catalog/Delete`
(the graph had `POST /Catalog/DeleteConfirmed`); MVC 5 actions are marked as HTML, and a
model bound from a form is gated instead of being sent as JSON.

ASP.NET's own error page (unhandled exception) is kept in a recording as a marker and its
title; for those cases status, content type and database changes are compared, not the page
text (it holds stack traces and server paths).

## 2. Live run: a recorded write on the VM's SQL Server 2019 Express

    uv run lma modeb real-targets/eshop-legacy --repo eshop-mvc --windows-host \
      --endpoint "POST /Catalog/Delete" --no-phpstan --no-rector

VM `lma-run-20261209-132555-f674`, about 20.5 min (about $0.11 at $0.33/h, from the operation
log, no bill read); deleted, no firewall rule left. Agent cost $0.35 API-equivalent (local
Claude login, claude-opus-5-5).

Result: `POST /Catalog/Delete` **verified**, one attempt, 11/11 cases (3 hidden).

| Cases | Legacy answer | Database |
|---|---|---|
| typical, c01, lower-path (valid token, existing id) | 302 to `/` | one `Catalog` row removed |
| c02, c03, c04 (valid token, no such id) | 500 error page "Value cannot be null" | nothing |
| c05, c06, c07 (valid token, id not an int / missing) | 500 error page (null `id`) | nothing |
| token-missing | 500 error page "required anti-forgery form field ... is not present" | nothing |
| token-wrong | 500 error page "anti-forgery token could not be decrypted" | nothing |

So 8 of the 11 cases are error pages: for those the body text was not compared. The three
row deletes were compared row by row.

Files: `run-report.md`, `eshop-mvc-post-catalog-delete.md` (evidence report),
`recording-post-catalog-delete.json`, `port/catalog_delete.py.txt`.

## 3. bcrypt and salted logins for PHP (`lma/modeb/login.py`)

The synthetic seed can now write credentials for `password_verify` (bcrypt, fixed synthetic
salt, stored as `$2y$`) and for md5 / sha1 / sha256 with one salt before or after the
password (a literal, a constant, a variable set to a literal, or a column of the row).
A password column too short for the hash, or a salt that is not fixed, is named and not
guessed. `lma-python:3.12` and the skeleton now include `bcrypt==5.1.0`.

## Tests

- `tests/integration/test_modeb_antiforgery.py` (Docker): token fetched from an HTML form
  on the "legacy" side and from JSON on the migrated side; negative control (a port that
  skips the token check) fails on both token cases. 1 passed.
- `tests/integration/test_modeb_login_hashes.py` (Docker, real PHP 5.6): the fixture
  `tests/fixtures/php/login-hashes` has a bcrypt login and a salt-column md5 login; PHP
  accepts the seeded users (200), faithful ports are verified, a port that accepts any
  password and one that drops the salt fail. 2 passed.
- Unit: `tests/unit/test_modeb_antiforgery.py` (7), `tests/unit/test_modeb_https_login.py`
  (3 new). `make verify`: 621 passed. The 11 existing Mode B Docker tests still pass.

## Limits

- A token issued by the legacy app is not accepted by the migrated app (that needs the
  machine key): a form page and its POST action have to cut over together.
- Only the form-page pattern is covered. Tokens sent in a header (AJAX), global filters and
  ASP.NET Core's antiforgery are not.
- `POST /Catalog/Create` and `/Catalog/Edit` stay gated: a model bound from a form, and a
  view rendered again on invalid input, are not built.
- The live run was done once. State the app keeps in memory is still not reset.
- Salts built by a function, pepper + salt together, and crypt() are not reproduced.
