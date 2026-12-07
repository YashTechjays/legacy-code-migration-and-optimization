# Evidence: /login.php (verified)

Project `mbx-demo`, repo `account-web`, unit `login.php` (endpoint). Path B3 PHP -> FastAPI (Mode B). Legacy cutoff ``, branch `main (output repo)`, commit `1cb8f3390946`. Generated 2026-12-07T20:06:30+00:00.

## Verification ladder (only checks that ran count)

| # | Check | Result | Detail |
|---:|---|---|---|
| 1 | builds on .NET 10 in the sandbox | passed | compiles and imports |
| 2 | existing tests covering the unit pass, unchanged | not run | the legacy PHP code has no tests |
| 3 | characterization tests from recorded traffic | passed | 15/15 responses identical (incl. 5 hidden) |
| 4 | database diff | passed | 15/15 database change sets identical (timestamps normalised) |
| 5 | second-model review | not run | no second model approved by the client for this project (D25) |
| 6 | UI parity | not run | UI parity: response bodies are compared in rung 3; no browser run for this path |
| 7 | performance baseline | passed | median 3.6 ms vs legacy 5.3 ms over 15 requests (sandbox, synthetic data; not a production benchmark) |

## Guards

- none fired
- methods: 0 legacy, 0 migrated

## Deterministic changes (rule pack)

- none
- note: spec: inputs {'SERVER': ['REQUEST_METHOD'], 'POST': ['username', 'password']}, reads ['user_logins'], writes ['user_logins'], response html
- note: login endpoint: checks username/password against user_logins.username/password_md5 (md5), writes session ['user_id']; synthetic users seeded with password lma-pass-<row>

## Agent

- attempt 1: errors before 15, after 0; 14 turns, 13 tool calls, $0.220, 67.0 s. I migrated `/login.php` to `app/routes/login.py`, and all 10 visible cases pass on replay (status, body and database changes). The 5 hidden cases haven't been run yet.

**What it does:** the endpoint answers any method. Like PHP's `session_start()`, every request first loads the shared PHPSESSID ses

## Build

- final build: ok, 0 error(s), 0 warning(s)

## Files changed (7)

- `app/__init__.py`
- `app/db.py`
- `app/mail.py`
- `app/main.py`
- `app/routes/__init__.py`
- `app/routes/login.py`
- `app/session.py`
