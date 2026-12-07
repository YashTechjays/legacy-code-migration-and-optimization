# F1: legacy pages -> React + TypeScript, with UI parity (rung 6)

Path F1 ("Web Forms / MVC Razor / PHP templates / jQuery -> React + TypeScript",
like-for-like by default). Numbers on this page were measured in this repo on 2026-12-07.
The worker was ClaudeFixWorker on the local Claude Code login (no API key), model
claude-opus-5-5. All data is synthetic or the osCommerce installer's sample data.
Evidence: `docs/evidence/f1/`.

The rule is the same as Mode B: a page is accepted only on checks that ran. A page that
builds but was not compared in a browser is never "verified".

## Command

```
make ui-sidecar        # lma-ui:1: node 22, React 18, TypeScript 5.6, Vite 5, Playwright 1.49.1
lma frontend <target> --repo R [--page /route ...] [--worker claude|none]
    [--overlay REPO_PATH=FILE] [--data-fixture F.sql] [--database NAME]
    [--shot-threshold 0.01] [--unit-budget 3] [--run-budget 8] [--output DIR]
```

`--worker none` replays the existing port without calling a model (re-checks, negative
controls). Reports go to `runs/f1-<project>-<repo>-<ts>.{json,md}`. The port goes to
`workspaces/<project>/f1/<repo>-react` (a separate git repo, one commit per attempt).
The evidence for each page sits next to it in `evidence/`, with screenshots of the base
view (legacy, port, diff).

## Per page (the work unit)

1. **Screen spec** (`lma/frontend/spec.py`), deterministic, no model:
   - From the graph and the Mode B endpoint spec: route, legacy files, READS / WRITES
     tables, request inputs, session use.
   - Parsed from the source: forms, fields (+ required), links, script files, and jQuery
     behaviours (`$("sel").click(...)`, `.on(...)`, widgets such as `.button()`) plus
     inline `on*=` handlers, each with file:line.
   - Web Forms: server controls are mapped to what they render (asp:TextBox -> input,
     RequiredFieldValidator -> required, asp:HyperLink -> link, Label/GridView -> text).
     The spec also records the code-behind and the master page.
   - The status of the backend each form posts to (Mode B evidence, else "legacy").
2. **Recording** on the resolved legacy runtime (`lma-php:5.6/8.3`), reusing the Mode B
   stack (mariadb over a socket, `--network none`), in Chromium at 1280x900:
   - **Base data:** the schema files' own rows if they have any (an installer's sample
     data), else the Mode B synthetic seed. An optional operator fixture is applied on top
     (`--data-fixture`, its hash goes into the evidence).
   - **Stand-in files** (`--overlay`): for example the `configure.php` an installer would
     write. They are mounted read-only; the client checkout is never written.
   - **Determinism check:** the base view is recorded twice. If two identical visits
     differ (text, forms, links or screenshot), the page is **gated** with the diff.
   - **Captures:** visible text, forms and fields (incl. hidden values and select
     options), links, the DOM after the legacy scripts ran, and a full-page screenshot.
   - **Interactions:** fill + submit, submit empty, and selects that submit on change.
     During an interaction every non-GET request and every navigation is captured
     (method, URL, fields) and answered with 204. Nothing reaches a backend. Dialogs are
     captured too.
3. **Cases:** the base view, query values, the interactions, and **hidden data variants**.
   - `data-rename`: database text that the page shows gets ` Zq&ü` appended. Only values
     found in the recorded text are used.
   - `data-drop`: one shown row is deleted.
   - `data-bump`: numbers the page reads are increased.
   - Every case, including each variant, is recorded on the legacy page on its own data.
   - The agent never sees hidden cases or the variant SQL.
4. **Port** (`ClaudeFixWorker`, profile `f1`, prompt `f1-v1`), into a separate output repo.
   - **Write scope:** `src/**` (.ts/.tsx/.css/.json), `server/routes/*.py` and
     `index.html` only.
   - **Fixed toolchain:** `package.json`, `tsconfig.json` (strict), `vite.config.ts`,
     `src/main.tsx` and `server/main.py` are fixed. A hash check reports any change.
   - **Assets:** `copy_asset` copies legacy stylesheets, images and fonts byte for byte
     into `public/`. Scripts are never copied.
   - **Data:** comes from a typed JSON API that the agent declares (`src/api/<page>.ts`)
     and implements read-only (`server/routes/<page>.py`, SQLAlchemy Core on the same
     database). Pages that read nothing need no API.
   - **Client text:** every tool result that carries client text (files, search hits,
     the recorded DOM, the spec with recorded text, replay diffs, query rows) is redacted
     and goes through `lma.gateway.injection` (notice in front).
5. **Checks** (`lma/verification/ui_parity.py`, `lma/frontend/run.py`):
   - **Rung 1:** `tsc --noEmit` (strict) and `vite build` in `lma-ui:1`, offline.
   - **Rung 6:** the port is served on the same seeded data and every case is replayed
     in the same browser, hidden ones included. What must match:
     - visible text, in order;
     - forms (name, action, method, field names / types / required, hidden values,
       select options);
     - links (target + text, as a multiset);
     - interaction results (submitted method, URL and fields; dialogs; text afterwards);
     - the screenshot, within a pixelmatch threshold (default 1% of pixels).
   - **Normalised:** timestamps, 32+ hex ids, session-id parameters (`osCsid`,
     `PHPSESSID`, ...) in links, fields and submitted data, the local origin, whitespace
     and `&nbsp;`.
   - **Guards (needs-review):**
     - the port still references jQuery;
     - a database value shown on the page is hard-coded in `src/`;
     - the port passes the visible cases but fails hidden ones (overfit);
     - the page data API runs INSERT / UPDATE / DELETE (only executable strings count,
       not docstrings);
     - toolchain files changed;
     - legacy text addressed to an AI;
     - any Web Forms / Razor page.
   - **Status:** verified = rungs 1 and 6 ran and passed, guards clean. Rungs 2-5 and 7
     say why they did not run.
6. **Web Forms / Razor:** spec and port only. Rung 6 is "not run: needs the Windows
   host", and the status is at best needs-review: a person reviews every Web Forms port.

## Measured results

Live model spend for the whole session: **$2.67** (cap $8). Costs are as reported by the
Claude Agent SDK.

| Page | Cases (hidden) | Attempts / turns | Cost | Agent time | Result |
|---|---:|---:|---:|---:|---|
| demo shop-web `/checkout.php` | 3/3 (1) | 1 / 12 | $0.12 | 40 s | **verified**; screenshot diff 0.22% |
| osCommerce `/conditions.php` | 8/8 (5) | 1 / 60 | $1.65 | 240 s | **verified** after the guard fix below; screenshot diff 0.00% |
| osCommerce `/contact_us.php` | 9/9 (5) | 1 / 29 | $0.71 | 81 s | **verified** after the guard fix below; screenshot diff 0.00% |
| Web Forms fixture `/Checkout.aspx` | spec + port | 1 | $0.19 | - | **needs-review** (Web Forms; rung 6 not run: needs the Windows host) |

Evidence: `docs/evidence/f1/demo/`, `docs/evidence/f1/oscommerce/` and
`docs/evidence/f1/webforms/`. Each has the run report, the per-page evidence (JSON +
Markdown), and the legacy / port / diff screenshots of the base view.

- **The osCommerce hidden cases** were the currency select, Quick Find filled in or
  sent empty, and the three data variants: manufacturer and product names renamed, a
  product dropped, prices raised. All of them passed on both pages, on data the agent
  had not seen.
- **First runs were needs-review on a false alarm.** The jQuery guard matched any
  mention of "jquery". That included the jQuery UI theme stylesheet (the legacy CSS the
  page needs to look the same) and a code comment. The guard now looks only for real
  use: script tags, imports, `$(...)` / `jQuery(...)` calls, and `$.ajax`-style calls.
  Comments and CSS no longer count. The ports were then re-checked with
  `--worker none`, without a model and without changing them, and both were verified.
  Both runs are kept: `agent-run.md` and `*-agent-evidence.*`, then
  `recheck-after-jquery-guard-fix.md`.
- **The Web Forms run found a second false alarm.** The write guard fired on a docstring
  that described the legacy INSERT. Only executable string literals count now, and the
  page was re-checked (`webforms/checkout-aspx-recheck-after-guard-fix.md`).
- **The osCommerce storefront without the fixture is gated.** Two identical visits to
  `/conditions.php` showed different products in What's New and Specials
  (`oscommerce/gated-run-no-fixture.md`).
- **Negative controls.** Both ran on a scratch copy of the port, with `--worker none`.
  - *Demo*: the form method was changed from post to get. Result: **failed**, 0/3 cases.
    Text, links and screenshots all matched (3/3 each), but forms failed 3/3 and
    interactions failed 2/3. The screenshot alone would have passed it.
  - *osCommerce*: the manufacturer names were frozen from the base recording.
    Result: **failed**, 7/8 cases. Every visible case passed. The hidden `data-rename`
    case failed on text and forms. The overfit guard fired, and so did the hard-coded
    database value guard.
    The break: `oscommerce/negative-control-break.py.txt`.

## Limits

- **osCommerce needs stand-ins.** The storefront does not run from its checkout:
  `includes/configure.php` is written by the installer, so an operator stand-in is
  mounted (`docs/evidence/f1/oscommerce/storefront-configure.php`). What's New,
  Specials, Reviews and the banner pick a random row, so without
  `pin-random-boxes.sql` the determinism check gates the page (run above). With a client,
  that fixture is a client decision: it narrows what rung 6 compares.
- **Anonymous visits only.** Pages are recorded as a first-time visitor. Logged-in
  views, a filled cart and other session states are not recorded yet (Mode B session
  priming is not wired into F1).
- **Interactions are captured, not executed.** A submit is compared by what it sends
  (method, URL, fields), and the response is a 204. The page behind it is a separate
  unit, and the backend is Mode B's job.
- **The page data API is the agent's own** read-only FastAPI route over the same
  database. No page tried here had a Mode B endpoint to reuse. Writes in it are flagged,
  not tested (rung 4 is not run for F1).
- **Screenshot threshold.** 1% of pixels by default. The negative controls show the
  screenshot alone would not catch a wrong form or missing data; the text, form and
  interaction checks do.
- **Web Forms / Razor:** recording needs the Windows host (rung 6 not run). Razor pages
  get a spec only; no Razor page was ported here.
- **Cost.** Two osCommerce pages were ported in a single run that shared one output repo
  (shared layout and boxes). The second page reused the first page's components, so its
  cost is lower. Per-page costs from a different order were not measured.
