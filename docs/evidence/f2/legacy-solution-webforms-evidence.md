# Evidence: Shop.Web (gated)

Project `legacy-solution`, repo `shop`, unit `Shop.Web/Shop.Web.csproj` (webforms (UI)). Path F2 .NET UI -> ASP.NET Core Razor (.NET 10). Legacy cutoff `3c6ec3b6e647`, branch `lma/unit/ui-shop-web`, commit `28f587788914`. Generated 2026-12-07T07:29:30+00:00.

## Verification ladder (only checks that ran count)

| # | Check | Result | Detail |
|---:|---|---|---|
| 1 | builds on .NET 10 in the sandbox | not run | Web Forms: spec and draft only, not built (CLAUDE.md: never migrated without a person) |
| 2 | existing tests covering the unit pass, unchanged | not run | Web Forms: waits for a person |
| 3 | characterization tests from recorded traffic | not run | no recorded traffic for this project (traffic recording is not approved) |
| 4 | database diff | not run | no database snapshot (DB snapshots are not approved; the database is kept as is) |
| 5 | second-model review | not run | no second model approved by the client for this project (D25) |
| 6 | UI parity | not run | not run: UI parity needs the legacy .NET Framework UI running, which needs the Windows host (D25: cloud Windows VM, account still open). The render check covers the new side only |
| 7 | performance baseline | not run | no performance baseline (optimization comes after parity) |

## Guards

- **Web Forms: a person ports the page from the spec and the draft**
- methods: 0 legacy, 0 migrated

## Deterministic changes (rule pack)

- `Shop.Web/Pages/Checkout.cshtml` (draft): Razor Pages draft (not built)
- `Shop.Web/Pages/Checkout.cshtml.cs` (draft): Razor Pages draft (not built)
- note: spec: ui-shop-web-spec.md

## Agent

- no agent attempt (the deterministic upgrade was enough, or no worker)
- stopped: Web Forms always go to a person

## Build

- final build: FAILED, 0 error(s), 0 warning(s)

## Files changed (0)


# Web Forms spec (for a person; the agent never migrates Web Forms)

## `Shop.Web/Checkout.aspx` (page)

- directive: CodeBehind=Checkout.aspx.cs, Inherits=Shop.Web.Checkout
- button: `asp:Button#Pay` (line 10)
- display: `asp:Label#Status` (line 9)
- html-server: `head` (line 4), `form#checkoutForm` (line 8)
- handlers: `Page_Load` (Shop.Web/Checkout.aspx.cs:13-21; page lifecycle)
- page-lifecycle: `Shop.Web/Checkout.aspx.cs:13`
- response-write: `Shop.Web/Checkout.aspx.cs:20`
