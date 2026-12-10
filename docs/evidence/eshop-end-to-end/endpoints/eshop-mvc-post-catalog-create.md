# Evidence: POST /Catalog/Create (verified)

Project `eshop-legacy`, repo `eshop-mvc`, unit `src/eShopLegacyMVC/Controllers/CatalogController.cs` (endpoint). Path B2 .NET -> FastAPI (Mode B). Legacy cutoff ``, branch `main (output repo)`, commit `acfbe7586794`. Generated 2026-12-10T13:29:11+00:00.

## Verification ladder (only checks that ran count)

| # | Check | Result | Detail |
|---:|---|---|---|
| 1 | builds on .NET 10 in the sandbox | passed | compiles and imports |
| 2 | existing tests covering the unit pass, unchanged | not run | legacy tests exercise the C# code; they are not run against the Python port |
| 3 | characterization tests from recorded traffic | passed | 75/75 responses identical (incl. 24 hidden); 11 answered by the legacy runtime's own error page: status and content type compared, not the page text; 1 case(s) not compared, the legacy app answered them differently in two recordings: c17 (for a person) |
| 4 | database diff | passed | 75/75 database change sets identical (timestamps normalised); data: the legacy app's own database on SQL Server on the Windows host (gcp:lma-windows-host/us-central1-a e2-standard-4), as the app created and seeded it (baseline read before the first case) |
| 5 | second-model review | not run | no second model approved by the client for this project (D25) |
| 6 | UI parity | not run | UI parity: response bodies are compared in rung 3; no browser run for this path |
| 7 | performance baseline | not run | not comparable: the migrated app reaches the legacy database through an SSH tunnel, the legacy app runs beside it |

## Guards

- none fired
- methods: 0 legacy, 0 migrated

## Deterministic changes (rule pack)

- none
- note: spec: inputs {'FORM': ['catalogItem']}, reads ['catalogbrand', 'catalogtype'], writes ['catalog'], response html
- note: B2 rule pack v2: json-web-defaults, ef-write, di, binding-defaults, route-case
- note: anti-forgery: token from GET /Catalog/Create on the legacy app and from GET /antiforgery/token on the migrated app; token values are not compared; a legacy-issued token is not accepted by the migrated app (the form page and its POST cut over together)
- note: parameters: catalogItem (CatalogItem, form)

## Agent

- no agent attempt (the deterministic upgrade was enough, or no worker)

## Build

- final build: ok, 0 error(s), 0 warning(s)

## Files changed (27)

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
- `app/routes/catalog_create.py`
- `app/routes/catalog_create_post.py`
- `app/routes/catalog_delete.py`
- `app/routes/catalog_delete_get.py`
- `app/routes/catalog_details.py`
- `app/routes/catalog_edit.py`
- `app/routes/catalog_edit_post.py`
- `app/routes/catalog_index.py`
- `app/session.py`
- `app/templates/_layout.html`
- `app/templates/catalog/create.html`
- `app/templates/catalog/create_invalid.html`
- `app/templates/catalog/delete.html`
- `app/templates/catalog/details.html`
- `app/templates/catalog/edit.html`
- `app/templates/catalog/edit_invalid.html`
- `app/templates/catalog/index.html`
