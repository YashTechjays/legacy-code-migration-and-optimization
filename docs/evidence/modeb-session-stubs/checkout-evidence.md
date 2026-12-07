# Evidence: /checkout.php (verified)

Project `demo`, repo `shop-web`, unit `checkout.php` (endpoint). Path B3 PHP -> FastAPI (Mode B). Legacy cutoff ``, branch `main (output repo)`, commit `27e984665427`. Generated 2026-12-07T07:22:48+00:00.

## Verification ladder (only checks that ran count)

| # | Check | Result | Detail |
|---:|---|---|---|
| 1 | builds on .NET 10 in the sandbox | passed | compiles and imports |
| 2 | existing tests covering the unit pass, unchanged | not run | the legacy PHP code has no tests |
| 3 | characterization tests from recorded traffic | passed | 11/11 responses identical (incl. 3 hidden) |
| 4 | database diff | passed | 11/11 database change sets identical (timestamps normalised) |
| 5 | second-model review | not run | no second model approved by the client for this project (D25) |
| 6 | UI parity | not run | UI parity: response bodies are compared in rung 3; no browser run for this path |
| 7 | performance baseline | passed | median 7.9 ms vs legacy 7.8 ms over 11 requests (sandbox, synthetic data; not a production benchmark) |

## Guards

- none fired
- methods: 0 legacy, 0 migrated

## Deterministic changes (rule pack)

- none
- note: spec: inputs {'SESSION': ['notify_channel', 'user_id'], 'SERVER': ['REQUEST_METHOD'], 'POST': ['total']}, reads [], writes ['orders'], response html

## Agent

- no agent attempt (the deterministic upgrade was enough, or no worker)

## Build

- final build: ok, 0 error(s), 0 warning(s)

## Files changed (7)

- `app/__init__.py`
- `app/db.py`
- `app/mail.py`
- `app/main.py`
- `app/routes/__init__.py`
- `app/routes/checkout.py`
- `app/session.py`
