# Evidence: /Checkout.aspx (needs-review)

Project `legacy-solution`, repo `shop`, unit `Shop.Web/Checkout.aspx` (page). Path F1 PHP templates / jQuery -> React + TypeScript. Legacy cutoff ``, branch `main (output repo)`, commit `674cbb97089f`. Generated 2026-12-07T07:41:12+00:00.

## Verification ladder (only checks that ran count)

| # | Check | Result | Detail |
|---:|---|---|---|
| 1 | builds on .NET 10 in the sandbox | passed | tsc --noEmit (strict) and vite build pass |
| 2 | existing tests covering the unit pass, unchanged | not run | the legacy page has no UI tests |
| 3 | characterization tests from recorded traffic | not run | F1 compares rendered screens (rung 6); backend responses are Mode B's rung 3 |
| 4 | database diff | not run | F1 changes no database code path; form posts go to the legacy actions |
| 5 | second-model review | not run | no second model approved by the client for this project (D25) |
| 6 | UI parity | not run | not run: needs the Windows host (the legacy page runs only on IIS / .NET Framework; the Windows VM is decided but not provisioned, D25) |
| 7 | performance baseline | not run | no frontend performance baseline |

## Guards

- **Web Forms page: a person reviews every port (CLAUDE.md); UI parity needs the Windows host**
- methods: 0 legacy, 0 migrated

## Deterministic changes (rule pack)

- none
- note: source webforms; files ['Shop.Web/Checkout.aspx', 'Shop.Web/Checkout.aspx.cs']; reads []; writes []; inputs {}
- note: markup from source: 1 form(s), 0 link(s), 0 behaviour(s) (jQuery / inline handlers)
- left for the agent: Web Forms page: the legacy page runs only on IIS / .NET Framework (needs the Windows host, not provisioned): no recording, UI parity not run

## Agent

- no agent attempt (the deterministic upgrade was enough, or no worker)

## Build

- final build: ok, 0 error(s), 0 warning(s)

## Files changed (7)

- `index.html`
- `server/routes/__init__.py`
- `server/routes/checkout.py`
- `src/api/checkout.ts`
- `src/main.tsx`
- `src/pages/Checkout.tsx`
- `src/pages/index.ts`
