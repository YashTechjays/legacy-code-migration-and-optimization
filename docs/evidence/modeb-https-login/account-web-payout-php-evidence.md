# Evidence: /payout.php (verified)

Project `mbx-demo`, repo `account-web`, unit `payout.php` (endpoint). Path B3 PHP -> FastAPI (Mode B). Legacy cutoff ``, branch `main (output repo)`, commit `fdd67bacb05a`. Generated 2026-12-07T20:08:18+00:00.

## Verification ladder (only checks that ran count)

| # | Check | Result | Detail |
|---:|---|---|---|
| 1 | builds on .NET 10 in the sandbox | passed | compiles and imports |
| 2 | existing tests covering the unit pass, unchanged | not run | the legacy PHP code has no tests |
| 3 | characterization tests from recorded traffic | passed | 21/21 responses identical (incl. 7 hidden) |
| 4 | database diff | passed | 21/21 database change sets identical (timestamps normalised) |
| 5 | second-model review | not run | no second model approved by the client for this project (D25) |
| 6 | UI parity | not run | UI parity: response bodies are compared in rung 3; no browser run for this path |
| 7 | performance baseline | passed | median 6.4 ms vs legacy 7.4 ms over 21 requests (sandbox, synthetic data; not a production benchmark) |

## Guards

- none fired
- methods: 0 legacy, 0 migrated

## Deterministic changes (rule pack)

- none
- note: spec: inputs {'SESSION': ['user_id'], 'SERVER': ['REQUEST_METHOD'], 'POST': ['amount']}, reads [], writes ['payouts'], response json
- note: behind the login /login.php (session ['user_id']): sequence cases log in first, one cookie jar, every step compared
- note: HTTPS stubbed for https://payouts.example.test with a throwaway CA made for this run (trusted only inside the sandbox containers)

## Agent

- attempt 1: errors before 21, after 0; 16 turns, 15 tool calls, $0.379, 89.8 s. I ported `/payout.php` to `app/routes/payout.py`, and all 14 visible recorded cases pass on replay. The 7 hidden cases haven't been run yet.

**What the endpoint does** (it accepts any method):
1. **Session check:** it starts the shared PHP session. If `user_id` is missing or empty, it returns a 302

## Build

- final build: ok, 0 error(s), 0 warning(s)

## Files changed (8)

- `app/__init__.py`
- `app/db.py`
- `app/mail.py`
- `app/main.py`
- `app/routes/__init__.py`
- `app/routes/login.py`
- `app/routes/payout.py`
- `app/session.py`
