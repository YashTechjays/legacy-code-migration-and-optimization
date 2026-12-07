# Evidence: /checkout.php (failed)

Project `demo`, repo `shop-web`, unit `checkout.php` (page). Path F1 PHP templates / jQuery -> React + TypeScript. Legacy cutoff ``, branch `main (output repo)`, commit `4256344dea2d`. Generated 2026-12-07T07:42:37+00:00.

## Verification ladder (only checks that ran count)

| # | Check | Result | Detail |
|---:|---|---|---|
| 1 | builds on .NET 10 in the sandbox | passed | tsc --noEmit (strict) and vite build pass |
| 2 | existing tests covering the unit pass, unchanged | not run | the legacy page has no UI tests |
| 3 | characterization tests from recorded traffic | not run | F1 compares rendered screens (rung 6); backend responses are Mode B's rung 3 |
| 4 | database diff | not run | F1 changes no database code path; form posts go to the legacy actions |
| 5 | second-model review | not run | no second model approved by the client for this project (D25) |
| 6 | UI parity | FAILED | 0/3 screens identical (incl. 1 hidden): text 3, forms 0, links 3, interactions 1, screenshot 3 (worst 0.22%, threshold 1.00%) |
| 7 | performance baseline | not run | no frontend performance baseline |

## Guards

- none fired
- methods: 0 legacy, 0 migrated

## UI parity cases (rung 6)

| Case | Hidden | Result | Screenshot diff | Problems |
|---|---|---|---:|---|
| base | no | FAILED | 0.22% | form 0 method 'get' != legacy 'post' |
| form0-fill-submit | no | FAILED | 0.22% | form 0 method 'get' != legacy 'post'; submitted requests differ: legacy [{'method': 'POST', 'url': '/checkout.php', 'fields': [('total', 'lma total')]}], migrated [{'method': 'GET', 'url': '/checkout.php?total=lma+total', 'fields': []}] |
| form0-empty-submit | yes | FAILED | 0.22% | form 0 method 'get' != legacy 'post'; submitted requests differ: legacy [{'method': 'POST', 'url': '/checkout.php', 'fields': [('total', '')]}], migrated [{'method': 'GET', 'url': '/checkout.php?total=', 'fields': []}] |

## Deterministic changes (rule pack)

- none
- note: source php; files ['checkout.php', 'lib/notify.php', 'lib/billing.php', 'lib/db.php', 'config.php']; reads []; writes ['orders']; inputs {'SESSION': ['notify_channel', 'user_id'], 'SERVER': ['REQUEST_METHOD'], 'POST': ['total']}
- note: markup from source: 1 form(s), 0 link(s), 0 behaviour(s) (jQuery / inline handlers)
- note: base data: synthetic seed (3 rows per table, Mode B seed)
- note: determinism: two identical legacy visits matched (screenshot 0.00%)
- note: no database values are shown on this page and it reads no numbers: no data variants
- note: the page starts a session: recorded as a first-time visitor (empty session); signed-in views need session priming

## Agent

- no agent attempt (the deterministic upgrade was enough, or no worker)
- stopped: no worker configured

## Build

- final build: ok, 0 error(s), 0 warning(s)

## Files changed (5)

- `index.html`
- `server/routes/__init__.py`
- `src/main.tsx`
- `src/pages/Checkout.tsx`
- `src/pages/index.ts`
