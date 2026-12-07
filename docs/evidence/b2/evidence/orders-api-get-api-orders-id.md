# Evidence: GET /api/orders/{id} (verified)

Project `coreapi`, repo `orders-api`, unit `Controllers/OrdersController.cs` (endpoint). Path B2 .NET -> FastAPI (Mode B). Legacy cutoff ``, branch `main (output repo)`, commit `126fb352e89a`. Generated 2026-12-07T08:11:38+00:00.

## Verification ladder (only checks that ran count)

| # | Check | Result | Detail |
|---:|---|---|---|
| 1 | builds on .NET 10 in the sandbox | passed | compiles and imports |
| 2 | existing tests covering the unit pass, unchanged | not run | legacy tests exercise the C# code; they are not run against the Python port |
| 3 | characterization tests from recorded traffic | passed | 7/7 responses identical (incl. 2 hidden) |
| 4 | database diff | passed | 7/7 database change sets identical (timestamps normalised) |
| 5 | second-model review | not run | no second model approved by the client for this project (D25) |
| 6 | UI parity | not run | UI parity: response bodies are compared in rung 3; no browser run for this path |
| 7 | performance baseline | passed | median 0.8 ms vs legacy 2.7 ms over 7 requests (sandbox, synthetic data; not a production benchmark) |

## Guards

- none fired
- methods: 0 legacy, 0 migrated

## Deterministic changes (rule pack)

- none
- note: spec: inputs {'ROUTE': ['id']}, reads ['orders'], writes [], response json
- note: B2 rule pack v1: json-web-defaults, api-controller-validation, ef-include, di, async
- note: parameters: id (int, route)

## Agent

- attempt 1: errors before 7, after 0; 15 turns, 14 tool calls, $0.252, 37.1 s. I ported `GET /api/orders/{id}` to `app/routes/orders_get.py`, and all 5 visible recorded cases now pass on replay. The 2 hidden cases haven't been run yet. The endpoint only reads, and replay showed no database changes.

**What it does:** it loads one order with its customer name and its lines, inc

## Build

- final build: ok, 0 error(s), 0 warning(s)

## Files changed (10)

- `app/__init__.py`
- `app/db.py`
- `app/mail.py`
- `app/main.py`
- `app/netcompat.py`
- `app/routes/__init__.py`
- `app/routes/customer_stats.py`
- `app/routes/orders_create.py`
- `app/routes/orders_get.py`
- `app/session.py`
