# Evidence: /api/invoice (verified)

Project `juggling-demo`, repo `billing-api`, unit `api/invoice.php` (endpoint). Path B3 PHP -> FastAPI (Mode B). Legacy cutoff ``, branch `main (output repo)`, commit `6dd636313dc1`. Generated 2026-12-06T06:47:07+00:00.

## Verification ladder (only checks that ran count)

| # | Check | Result | Detail |
|---:|---|---|---|
| 1 | builds on .NET 10 in the sandbox | passed | compiles and imports |
| 2 | existing tests covering the unit pass, unchanged | not run | the legacy PHP code has no tests |
| 3 | characterization tests from recorded traffic | passed | 16/16 responses identical (incl. 5 hidden) |
| 4 | database diff | passed | 16/16 database change sets identical (timestamps normalised) |
| 5 | second-model review | not run | no second model approved by the client for this project (D25) |
| 6 | UI parity | not run | UI parity: response bodies are compared in rung 3; no browser run for this path |
| 7 | performance baseline | passed | median 1.6 ms vs legacy 2.2 ms over 16 requests (sandbox, synthetic data; not a production benchmark) |

## Guards

- none fired
- methods: 0 legacy, 0 migrated

## Deterministic changes (rule pack)

- none
- note: spec: inputs {'POST': ['order_id']}, reads ['orders'], writes ['invoices'], response json
- note: PHPStan: 1 finding(s) in the endpoint's files: api/invoice.php:16 loose-comparison

## Agent

- no agent attempt (the deterministic upgrade was enough, or no worker)

## Build

- final build: ok, 0 error(s), 0 warning(s)

## Files changed (5)

- `app/__init__.py`
- `app/db.py`
- `app/main.py`
- `app/routes/__init__.py`
- `app/routes/invoice.py`
