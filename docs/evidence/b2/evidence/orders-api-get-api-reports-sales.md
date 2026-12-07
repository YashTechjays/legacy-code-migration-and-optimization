# Evidence: GET /api/reports/sales (verified)

Project `coreapi`, repo `orders-api`, unit `Controllers/ReportsController.cs` (endpoint). Path B2 .NET -> FastAPI (Mode B). Legacy cutoff ``, branch `main (output repo)`, commit `b4853d81992f`. Generated 2026-12-07T08:18:24+00:00.

## Verification ladder (only checks that ran count)

| # | Check | Result | Detail |
|---:|---|---|---|
| 1 | builds on .NET 10 in the sandbox | passed | compiles and imports |
| 2 | existing tests covering the unit pass, unchanged | not run | legacy tests exercise the C# code; they are not run against the Python port |
| 3 | characterization tests from recorded traffic | passed | 15/15 responses identical (incl. 5 hidden) |
| 4 | database diff | passed | 15/15 database change sets identical (timestamps normalised) |
| 5 | second-model review | not run | no second model approved by the client for this project (D25) |
| 6 | UI parity | not run | UI parity: response bodies are compared in rung 3; no browser run for this path |
| 7 | performance baseline | passed | median 1.8 ms vs legacy 2.6 ms over 15 requests (sandbox, synthetic data; not a production benchmark) |

## Guards

- none fired
- methods: 0 legacy, 0 migrated

## Deterministic changes (rule pack)

- none
- note: spec: inputs {'QUERY': ['from', 'to', 'culture']}, reads ['orders'], writes [], response json
- note: B2 rule pack v1: decimal, math-round, json-web-defaults, api-controller-validation, datetime, culture, linq-groupby, async, binding-defaults
- note: parameters: from (DateTime, query), to (DateTime?, query), culture (string, query)

## Agent

- attempt 1: errors before 15, after 1; 16 turns, 15 tool calls, $0.486, 114.3 s. I ported `GET /api/reports/sales` to `app/routes/reports_sales.py`, and all 10 visible cases now pass. The 5 hidden cases haven't been run.

**What it does:** it takes `from`, an optional `to` (defaults to `from` + 30 days) and `culture` (defaults to `en-US`). It reads the orders created in [from, t
- attempt 2: errors before 1, after 0; 24 turns, 23 tool calls, $0.657, 165.6 s. I changed `app/routes/reports_sales.py` and all 10 visible cases pass again. I can't see which hidden case failed last time, so the main fix below is my best guess, and the 5 hidden cases haven't been run against it.

**What the endpoint does:** `GET /api/reports/sales?from=&to=&culture=` totals ord

## Build

- final build: ok, 0 error(s), 0 warning(s)

## Files changed (12)

- `app/__init__.py`
- `app/db.py`
- `app/mail.py`
- `app/main.py`
- `app/netcompat.py`
- `app/routes/__init__.py`
- `app/routes/customer_stats.py`
- `app/routes/orders_create.py`
- `app/routes/orders_get.py`
- `app/routes/quote.py`
- `app/routes/reports_sales.py`
- `app/session.py`
