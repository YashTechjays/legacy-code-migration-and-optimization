# Evidence: POST /Catalog/Delete (verified)

Project `eshop-legacy`, repo `eshop-mvc`, unit `src/eShopLegacyMVC/Controllers/CatalogController.cs` (endpoint). Path B2 .NET -> FastAPI (Mode B). Legacy cutoff ``, branch `main (output repo)`, commit `2353a4076c63`. Generated 2026-12-09T13:46:10+00:00.

## Verification ladder (only checks that ran count)

| # | Check | Result | Detail |
|---:|---|---|---|
| 1 | builds on .NET 10 in the sandbox | passed | compiles and imports |
| 2 | existing tests covering the unit pass, unchanged | not run | legacy tests exercise the C# code; they are not run against the Python port |
| 3 | characterization tests from recorded traffic | passed | 11/11 responses identical (incl. 3 hidden) |
| 4 | database diff | passed | 11/11 database change sets identical (timestamps normalised); data: the legacy app's own database on SQL Server on the Windows host (gcp:lma-windows-host/us-central1-a e2-standard-4), as the app created and seeded it (baseline read before the first case) |
| 5 | second-model review | not run | no second model approved by the client for this project (D25) |
| 6 | UI parity | not run | UI parity: response bodies are compared in rung 3; no browser run for this path |
| 7 | performance baseline | not run | not comparable: the migrated app reaches the legacy database through an SSH tunnel, the legacy app runs beside it |

## Guards

- none fired
- methods: 0 legacy, 0 migrated

## Deterministic changes (rule pack)

- none
- note: spec: inputs {'QUERY': ['id']}, reads ['catalog'], writes ['catalog'], response html
- note: B2 rule pack v2: json-web-defaults, ef-include, ef-write, di, binding-defaults, route-case
- note: anti-forgery: token from GET /Catalog/Delete on the legacy app and from GET /antiforgery/token on the migrated app; token values are not compared; a legacy-issued token is not accepted by the migrated app (the form page and its POST cut over together)
- note: parameters: id (int, query)

## Agent

- attempt 1: errors before 11, after 0; 13 turns, 12 tool calls, $0.348, 181.3 s. I ported POST /Catalog/Delete to `app/routes/catalog_delete.py`, and all 8 visible recorded cases now pass on status, headers, body and database changes. The 3 hidden cases haven't been run yet.

**What the endpoint does** (legacy `CatalogController.DeleteConfirmed(int id)`, ASP.NET MVC 5):
1. **Tok

## Build

- final build: ok, 0 error(s), 0 warning(s)

## Files changed (12)

- `app/__init__.py`
- `app/antiforgery.py`
- `app/db.py`
- `app/mail.py`
- `app/main.py`
- `app/netcompat.py`
- `app/routes/__init__.py`
- `app/routes/antiforgery_token.py`
- `app/routes/brands_delete.py`
- `app/routes/brands_get.py`
- `app/routes/catalog_delete.py`
- `app/session.py`
