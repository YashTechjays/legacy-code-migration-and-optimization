# Evidence: GET /api/customers/{id}/stats (verified)

Project `coreapi`, repo `orders-api`, unit `Controllers/CustomersController.cs` (endpoint). Path B2 .NET -> FastAPI (Mode B). Legacy cutoff ``, branch `main (output repo)`, commit `e504fa08b125`. Generated 2026-12-07T08:04:20+00:00.

## Verification ladder (only checks that ran count)

| # | Check | Result | Detail |
|---:|---|---|---|
| 1 | builds on .NET 10 in the sandbox | passed | compiles and imports |
| 2 | existing tests covering the unit pass, unchanged | not run | legacy tests exercise the C# code; they are not run against the Python port |
| 3 | characterization tests from recorded traffic | passed | 11/11 responses identical (incl. 3 hidden) |
| 4 | database diff | passed | 11/11 database change sets identical (timestamps normalised) |
| 5 | second-model review | not run | no second model approved by the client for this project (D25) |
| 6 | UI parity | not run | UI parity: response bodies are compared in rung 3; no browser run for this path |
| 7 | performance baseline | passed | median 0.7 ms vs legacy 1.8 ms over 11 requests (sandbox, synthetic data; not a production benchmark) |

## Guards

- none fired
- methods: 0 legacy, 0 migrated

## Deterministic changes (rule pack)

- none
- note: spec: inputs {'ROUTE': ['id'], 'QUERY': ['includeOpen']}, reads ['customers', 'orders'], writes [], response json
- note: B2 rule pack v1: decimal, math-round, json-web-defaults, api-controller-validation, datetime, culture, ado-net, di, async, binding-defaults
- note: parameters: id (int, route), includeOpen (bool, query)

## Agent

- attempt 1: errors before 11, after 0; 14 turns, 13 tool calls, $0.323, 76.8 s. I've ported `GET /api/customers/{id}/stats` to `app/routes/customer_stats.py`, and all 8 visible recorded cases now pass. The 3 hidden cases haven't been run yet.

**What the endpoint does:** it takes a customer id and an `includeOpen` flag (default `true`). It runs the same SQL as the legacy code, 

## Build

- final build: ok, 0 error(s), 0 warning(s)

## Files changed (8)

- `app/__init__.py`
- `app/db.py`
- `app/mail.py`
- `app/main.py`
- `app/netcompat.py`
- `app/routes/__init__.py`
- `app/routes/customer_stats.py`
- `app/session.py`
