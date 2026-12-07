# Evidence: /conditions.php (needs-review)

Project `oscommerce`, repo `storefront`, unit `conditions.php` (page). Path F1 PHP templates / jQuery -> React + TypeScript. Legacy cutoff ``, branch `main (output repo)`, commit `96f7d3fa5785`. Generated 2026-12-07T07:47:02+00:00.

## Verification ladder (only checks that ran count)

| # | Check | Result | Detail |
|---:|---|---|---|
| 1 | builds on .NET 10 in the sandbox | passed | tsc --noEmit (strict) and vite build pass |
| 2 | existing tests covering the unit pass, unchanged | not run | the legacy page has no UI tests |
| 3 | characterization tests from recorded traffic | not run | F1 compares rendered screens (rung 6); backend responses are Mode B's rung 3 |
| 4 | database diff | not run | F1 changes no database code path; form posts go to the legacy actions |
| 5 | second-model review | not run | no second model approved by the client for this project (D25) |
| 6 | UI parity | passed | 8/8 screens identical (incl. 5 hidden): text 8, forms 8, links 8, interactions 8, screenshot 8 (worst 0.00%, threshold 1.00%) |
| 7 | performance baseline | not run | no frontend performance baseline |

## Guards

- **the port still references jQuery**
- methods: 0 legacy, 0 migrated

## UI parity cases (rung 6)

| Case | Hidden | Result | Screenshot diff | Problems |
|---|---|---|---:|---|
| base | no | passed | 0.00% |  |
| manufacturers-manufacturers_id-change | no | passed | 0.00% |  |
| quick_find-fill-submit | yes | passed | 0.00% |  |
| quick_find-empty-submit | no | passed | 0.00% |  |
| currencies-currency-change | yes | passed | 0.00% |  |
| data-rename | yes | passed | 0.00% |  |
| data-drop | yes | passed | 0.00% |  |
| data-bump | yes | passed | 0.00% |  |

## Deterministic changes (rule pack)

- none
- note: source php; files ['conditions.php', 'includes/application_top.php', 'includes/classes/action_recorder.php', 'includes/configure.php']; reads ['categories_description', 'configuration', 'manufacturers', 'products', 'products_notifications']; writes ['action_recorder', 'products_notifications']; inputs {}
- note: markup from source: 0 form(s), 0 link(s), 0 behaviour(s) (jQuery / inline handlers)
- note: fixture pin-random-boxes.sql sha256 20dfc52a326c3a84
- note: stand-in includes/configure.php (sha256 5ed18a8ac25d416f)
- note: base data: the schema files' own rows (installer sample data) + fixture pin-random-boxes.sql
- note: determinism: two identical legacy visits matched (screenshot 0.00%)
- note: the page starts a session: recorded as a first-time visitor (empty session); signed-in views need session priming

## Agent

- attempt 1: errors before 8, after 0; 60 turns, 59 tool calls, $1.648, 239.6 s. I've migrated `/conditions.php` to React, and all 3 visible cases pass replay: text, forms, links, interactions and screenshot (pixel difference about 1e-6, threshold 0.01). The 5 hidden cases haven't been run.

**What the page does:** it's the static "Conditions of Use" page with a Continue button,

## Build

- final build: ok, 0 error(s), 0 warning(s)

## Files changed (9)

- `index.html`
- `server/routes/__init__.py`
- `server/routes/conditions.py`
- `src/api/conditions.ts`
- `src/components/Boxes.tsx`
- `src/components/Layout.tsx`
- `src/main.tsx`
- `src/pages/Conditions.tsx`
- `src/pages/index.ts`
