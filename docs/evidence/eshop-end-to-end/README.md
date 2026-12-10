# eShop MVC end to end: forms, HTML pages, every runnable endpoint (10 Dec 2026)

Step 3 of the plan: migrate one complete small app. Target: `real-targets/eshop-legacy`, repo
`eshop-mvc` (ASP.NET MVC 5 + Web API 2 on .NET Framework, EF6, SQL Server), path B2 (.NET ->
FastAPI), legacy side on the Windows host with the app's own SQL Server database (D28
addendum 5).

    LMA_WINHOST_MAX_MINUTES=480 uv run lma modeb real-targets/eshop-legacy --repo eshop-mvc \
      --windows-host --no-phpstan --no-rector

## Result (run 4, `run-report.md`)

| Endpoint | Status | Cases identical |
|---|---|---:|
| GET /api/Brands | verified | 9/9 |
| DELETE /api/Brands | verified | 9/9 |
| /Catalog/Index (HTML) | verified | 16/16 |
| /Catalog/Details (HTML) | verified | 9/9 |
| /Catalog/Create (HTML form) | verified | 2/2 |
| POST /Catalog/Create (form-bound model) | verified | 75/75, 1 not compared |
| /Catalog/Edit (HTML form) | verified | 9/9 |
| POST /Catalog/Edit (form-bound model) | verified | 75/75, 1 not compared |
| /Catalog/Delete (HTML) | verified | 9/9 |
| POST /Catalog/Delete | verified | 11/11 |
| GET /api/Files | gated | BinaryFormatter payload: needs a person |
| GET /items/{catalogItemId}/pic | gated | static files for the migrated app are not built |

10 of the 12 endpoints of the legacy app are verified (rungs 1, 3 and 4: compiles, every
compared case gives the identical response and the identical database changes). Rungs 2, 5,
6 and 7 did not run (reasons in each report under `endpoints/`). The four endpoints of
`eShopPorted/` (the upstream repo's own ASP.NET Core half-port) are gated as "not part of the
legacy app".

This took four runs on fresh VMs; each one re-recorded the legacy app and replayed every
case. Verified once in the final state (run 4, no agent work needed in it). It is not yet
repeated on a second fresh VM in that state.

| Run | Verified | What stopped the rest |
|---|---:|---|
| 1 | 2 | VM deleted itself at its 120 min limit; footer (machine name, clock) differed |
| 2 | 7 | picture link carries the IIS port (8080), not the request's port |
| 3 | 8 | case c17 on both forms: the legacy app gave another answer than before |
| 4 | 10 | - |

Agent cost $12.61 API-equivalent over the four runs ($3.32 + $4.63 + $4.66 + $0.00; local
Claude login, claude-opus-5-5). VM time about 8.6 h over six VMs including two recording-only
runs, about $2.85 at $0.33/h (from start and end times, no bill read). All VMs deleted, no
firewall rule left (checked after each run).

## What was built for it

- **Form-bound models** (`lma/modeb/sources/dotnet_spec.py`): an MVC action that takes a model
  from the form gets its fields from the class (`[Bind(Include=...)]` respected) and cases
  from its validation attributes: one valid form, then one field changed at a time (missing,
  wrong type, range edges, decimal comma, markup, unknown foreign key). 76 cases for eShop's
  `CatalogItem`. Invalid input that re-renders the view is recorded as that page.
- **HTML pages compared by structure** (`lma/modeb/compare.py`, `lma/uiport/structure.py`):
  every element, attribute and text in order; attribute order, whitespace and comments do not
  count; class names are a set; the anti-forgery token must be there, its value is not
  compared. The target ports the Razor views to Jinja2 templates.
- **Values that differ per run, each handled narrowly:** the app's own address (the request's
  and the IIS site's) is replaced on both sides, a hard-coded legacy address still fails; a
  date-time in .NET's default format within a day of the request is the clock and is compared
  as present, a stored date is compared as written; the machine name is given to the migrated
  app as `MACHINE_NAME`.
- **Cases the legacy app answers two ways** (`mark_unstable`): each recording is compared with
  the previous one of the same endpoint; a case sent unchanged and answered differently is
  marked, left out of the comparison and listed in the evidence for a person. Measured here:
  `unstable-case-c17.json` (price -1 breaks two validation rules; which message is shown
  changed between two starts of the legacy app).
- **Gates instead of guesses:** BinaryFormatter responses, `Server.MapPath` file responses,
  specs outside the served .NET Framework project.
- **Long runs:** driver timeouts scale with the number of cases; a failed recording gates that
  endpoint only; a VM past its time limit gates the rest with that reason; the SQL Server
  reset goes over the tunnel in a few batches and reconnects after a dropped connection
  (recording all endpoints: about 1 h 50 min before, the whole run 4 about 50 min after).

## Limits

- An unstable case is only found when the legacy app flips between two recordings. One
  recording cannot show it.
- Clock masking covers .NET's default en-US date-time text only.
- `GET /api/Files` and `GET /items/{id}/pic` are not migrated. So the picture on the Details
  page points at an endpoint the migrated app does not serve yet.
- Static assets (CSS, scripts, images) are not served by the migrated app.
- Not built, as before: reset of in-memory app state, legacy-issued tokens accepted by the
  port, synthetic boundary seed rows for SQL Server (the app's own seed is the data).

## Files

`run-report.md`, `endpoints/*.md` (evidence report per endpoint), `port/*.txt` (the migrated
routes and templates), `unstable-case-c17.json`.

## Tests

`tests/unit/test_modeb_mvc_forms.py` (11 tests); `make verify`: 639 unit tests pass.
