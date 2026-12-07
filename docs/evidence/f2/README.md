# F2 evidence (7 Dec 2026)

These are copies of the files `lma ui-port` wrote, with local paths made relative to the
repo. The write-up is in `docs/frontend-f2.md`.

| File | What |
|---|---|
| `eshop-mvc-evidence.md` / `.json` | eShopLegacyMVC on Mode A's branch: `compiles`, 1 agent attempt, $0.076, render check passed (13 pages) |
| `eshop-mvc-run.md` | Run report for that run |
| `mode-a-eshop-render-check.txt` | The render check against Mode A's own eShop build (MVC 5 views unchanged): links carry `?class=` (`attr-in-url`) |
| `eshop-webforms-evidence.md`, `eshop-webforms-spec.md`, `eshop-webforms-run.md` | eShopLegacyWebForms: `gated`, spec + Razor Pages draft (10 markup files, 99 server controls, 12 handlers) |
| `legacy-solution-webforms-evidence.md`, `legacy-solution-webforms-run.md` | Fixture Shop.Web (Checkout.aspx): `gated` |
| `mvc-views-fixture-evidence.md` / `.json`, `mvc-views-fixture-run.md` | Fixture Shop.Mvc, legacy cutoff + B1 upgrade: `needs-review`, 1 agent attempt, $0.309 |
