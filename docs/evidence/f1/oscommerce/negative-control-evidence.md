# Evidence: /conditions.php (failed)

Project `oscommerce`, repo `storefront`, unit `conditions.php` (page). Path F1 PHP templates / jQuery -> React + TypeScript. Legacy cutoff ``, branch `main (output repo)`, commit `967b2f8f93dc`. Generated 2026-12-07T07:54:30+00:00.

## Verification ladder (only checks that ran count)

| # | Check | Result | Detail |
|---:|---|---|---|
| 1 | builds on .NET 10 in the sandbox | passed | tsc --noEmit (strict) and vite build pass |
| 2 | existing tests covering the unit pass, unchanged | not run | the legacy page has no UI tests |
| 3 | characterization tests from recorded traffic | not run | F1 compares rendered screens (rung 6); backend responses are Mode B's rung 3 |
| 4 | database diff | not run | F1 changes no database code path; form posts go to the legacy actions |
| 5 | second-model review | not run | no second model approved by the client for this project (D25) |
| 6 | UI parity | FAILED | 7/8 screens identical (incl. 5 hidden): text 7, forms 7, links 8, interactions 8, screenshot 8 (worst 0.00%, threshold 1.00%) |
| 7 | performance baseline | not run | no frontend performance baseline |

## Guards

- **database value 'Hewlett Packard' (manufacturers.manufacturers_name) is hard-coded in src/components/Boxes.tsx**
- **database value 'GT Interactive' (manufacturers.manufacturers_name) is hard-coded in src/components/Boxes.tsx**
- **database value 'Logitech' (manufacturers.manufacturers_name) is hard-coded in src/components/Boxes.tsx**
- **passes the visible cases but fails hidden ones ['data-rename']: overfit**
- methods: 0 legacy, 0 migrated

## UI parity cases (rung 6)

| Case | Hidden | Result | Screenshot diff | Problems |
|---|---|---|---:|---|
| base | no | passed | 0.00% |  |
| manufacturers-manufacturers_id-change | no | passed | 0.00% |  |
| quick_find-fill-submit | yes | passed | 0.00% |  |
| quick_find-empty-submit | no | passed | 0.00% |  |
| currencies-currency-change | yes | passed | 0.00% |  |
| data-rename | yes | FAILED | 0.00% | visible text differs: -GT Interactive ..; -Hewlett Packard..; -Logitech Zq&ü; +GT Interactive; +Hewlett Packard; +Logitech; -Microsoft Zq&ü; +Microsoft; form 0 (manufacturers) fields differ: legacy [{'tag': 'select', 'type': 'select-one', ' |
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

- no agent attempt (the deterministic upgrade was enough, or no worker)
- stopped: no worker configured

## Build

- final build: ok, 0 error(s), 0 warning(s)

## Files changed (12)

- `index.html`
- `server/routes/__init__.py`
- `server/routes/conditions.py`
- `server/routes/contact_us.py`
- `src/api/conditions.ts`
- `src/api/contact_us.ts`
- `src/components/Boxes.tsx`
- `src/components/Layout.tsx`
- `src/main.tsx`
- `src/pages/Conditions.tsx`
- `src/pages/ContactUs.tsx`
- `src/pages/index.ts`
