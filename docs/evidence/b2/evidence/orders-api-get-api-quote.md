# Evidence: GET /api/Quote (verified)

Project `coreapi`, repo `orders-api`, unit `Controllers/QuoteController.cs` (endpoint). Path B2 .NET -> FastAPI (Mode B). Legacy cutoff ``, branch `main (output repo)`, commit `459d3536565a`. Generated 2026-12-07T08:13:34+00:00.

## Verification ladder (only checks that ran count)

| # | Check | Result | Detail |
|---:|---|---|---|
| 1 | builds on .NET 10 in the sandbox | passed | compiles and imports |
| 2 | existing tests covering the unit pass, unchanged | not run | legacy tests exercise the C# code; they are not run against the Python port |
| 3 | characterization tests from recorded traffic | passed | 41/41 responses identical (incl. 13 hidden) |
| 4 | database diff | passed | 41/41 database change sets identical (timestamps normalised) |
| 5 | second-model review | not run | no second model approved by the client for this project (D25) |
| 6 | UI parity | not run | UI parity: response bodies are compared in rung 3; no browser run for this path |
| 7 | performance baseline | passed | median 0.5 ms vs legacy 0.6 ms over 41 requests (sandbox, synthetic data; not a production benchmark) |

## Guards

- none fired
- methods: 0 legacy, 0 migrated

## Deterministic changes (rule pack)

- none
- note: spec: inputs {'QUERY': ['price', 'qty', 'taxRate', 'discountPct']}, reads [], writes [], response json
- note: B2 rule pack v1: decimal, math-round, json-web-defaults, api-controller-validation, di, binding-defaults, route-case
- note: parameters: price (decimal, query), qty (int, query), taxRate (decimal, query), discountPct (decimal, query)

## Agent

- attempt 1: errors before 41, after 0; 12 turns, 11 tool calls, $0.492, 110.3 s. I've ported `GET /api/Quote` to `app/routes/quote.py`, and all 28 visible recorded cases now pass. The 13 hidden cases haven't been run yet.

**What it does:** it reads `price`, `qty`, `taxRate` and `discountPct` from the query string and returns a quote: `unitPrice`, `quantity`, `subtotal`, `discou

## Build

- final build: ok, 0 error(s), 0 warning(s)

## Files changed (11)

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
- `app/session.py`
