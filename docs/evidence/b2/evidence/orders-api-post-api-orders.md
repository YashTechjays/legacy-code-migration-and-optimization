# Evidence: POST /api/orders (verified)

Project `coreapi`, repo `orders-api`, unit `Controllers/OrdersController.cs` (endpoint). Path B2 .NET -> FastAPI (Mode B). Legacy cutoff ``, branch `main (output repo)`, commit `a64aa50db63d`. Generated 2026-12-07T08:10:54+00:00.

## Verification ladder (only checks that ran count)

| # | Check | Result | Detail |
|---:|---|---|---|
| 1 | builds on .NET 10 in the sandbox | passed | compiles and imports |
| 2 | existing tests covering the unit pass, unchanged | not run | legacy tests exercise the C# code; they are not run against the Python port |
| 3 | characterization tests from recorded traffic | passed | 31/31 responses identical (incl. 10 hidden) |
| 4 | database diff | passed | 31/31 database change sets identical (timestamps normalised) |
| 5 | second-model review | not run | no second model approved by the client for this project (D25) |
| 6 | UI parity | not run | UI parity: response bodies are compared in rung 3; no browser run for this path |
| 7 | performance baseline | passed | median 0.5 ms vs legacy 2.5 ms over 31 requests (sandbox, synthetic data; not a production benchmark) |

## Guards

- none fired
- methods: 0 legacy, 0 migrated

## Deterministic changes (rule pack)

- none
- note: spec: inputs {'BODY': ['req']}, reads ['customers', 'products'], writes ['orders'], response json
- note: B2 rule pack v1: decimal, math-round, json-web-defaults, api-controller-validation, datetime, ef-include, ef-write, di, async, binding-defaults
- note: parameters: req (CreateOrderRequest, body)

## Agent

- attempt 1: errors before 31, after 0; 18 turns, 17 tool calls, $1.408, 385.0 s. I've ported POST /api/orders to `app/routes/orders_create.py`, and all 21 visible recorded cases pass on replay, with matching responses and database writes. The 10 hidden cases haven't been run yet.

**What the endpoint does:** it creates an order from `{customerId, lines:[{sku, quantity}], note}`.

## Build

- final build: ok, 0 error(s), 0 warning(s)

## Files changed (9)

- `app/__init__.py`
- `app/db.py`
- `app/mail.py`
- `app/main.py`
- `app/netcompat.py`
- `app/routes/__init__.py`
- `app/routes/customer_stats.py`
- `app/routes/orders_create.py`
- `app/session.py`
