# legacy-solution: expected results (written before the code that produces them)

A tiny .NET Framework 4.8 solution (`Shop.sln`, 4 old-style C# projects). It is
synthetic, and every case in it is planted on purpose. The unit tests check the
results against this file.

## Projects (Module nodes) and references

| Project | Type | Project references | Other references |
|---|---|---|---|
| Shop.Core | library | none | framework: System, System.Core |
| Shop.Data | library | Shop.Core | framework: System, System.Configuration, System.Data |
| Shop.Web | Web Forms (web application GUID, `Checkout.aspx`) | Shop.Core, Shop.Data | NuGet Newtonsoft.Json 13.0.3 (packages.config); binary-only `..\lib\Acme.Legacy.dll` (not in the repo) |
| Shop.Services | WCF service (WCF GUID, `OrderService.svc`) | Shop.Data | framework: System.ServiceModel, System.Runtime.Serialization |

The solution folder "Solution Items" is not a project.

## Triage (B1: .NET Framework → .NET 10)

**How lines are counted.** Each line inside a type is counted once, by the
innermost method or type around it. Markup files count all their lines.

**How a unit is classed.** A method takes its own API tags plus its type's tags; a
type takes its own. The unit's class is the most severe of its tags:
rewrite > refactor > reuse.

| Project | Lines: rewrite / refactor / reuse | Bucket | needs_human |
|---|---|---|---|
| Shop.Core | 0 / 0 / all | reuse (100% reuse) | no |
| Shop.Data | 0 / 26 / 5 (83.9% refactor) | refactor | no |
| Shop.Web | 25 / 10 / 7 (59.5% rewrite) | rewrite | yes: webforms, binary-only reference |
| Shop.Services | 15 / 6 / 0 (71.4% rewrite) | rewrite | yes: wcf-server |

Where each project's lines come from:

- **Shop.Data:** `OrderStore` spans lines 7–37 (31 lines). Its three methods (26 lines)
  use SqlClient and ConfigurationManager, so they are refactor. The other 5 lines of
  the class have no tags, so they are reuse.
- **Shop.Web:** `Checkout.aspx` is 13 lines of rewrite markup. The `Checkout`
  code-behind (lines 11–22, 12 lines) is rewrite: its file is `*.aspx.cs` and its base
  is `System.Web.UI.Page`. `Text` (lines 3–9, 7 lines) is reuse. `Web.config` is
  10 lines of refactor.
- **Shop.Services:** `OrderService.svc` is 1 line of rewrite. `OrderService.svc.cs`
  (lines 5–18, 14 lines) is rewrite (WCF service code-behind). `IOrderService`
  (lines 5–10, 6 lines) is refactor because of its `[ServiceContract]` and
  `[OperationContract]` attributes.

**Bind coverage.** Shop.Web has unbound references: `Gateway` comes from a missing
binary DLL, and `JsonConvert` from a package that is not restored. Its bind coverage
is therefore below 100%. The other three projects bind fully.

Correction (2026-12-06): two hand counts above were fixed after the recorded spans
showed them wrong. OrderStore ends at line 37, not 39, and Web.config has 10 lines,
not 11. No bucket changed.

## Hotspots

- `Shop.Core.PriceCalculator` and `Shop.Core.DiscountPolicy` form a dependency cycle
  (SCC size 2):
  - `PriceCalculator::Total` calls `DiscountPolicy::Apply`.
  - `DiscountPolicy::Apply` calls `PriceCalculator::Round`.
- Every other class has SCC size 1.

## Graph verification

Today's graph compiles every `.cs` file of the repo as one compilation. Two
consequences:

- `Shop.Common.Text` is defined in both Shop.Core and Shop.Web, so it becomes one
  Function node per method, located in Shop.Core (the first file in path order).
- The graph's edge `Checkout::Page_Load -> Shop.Common.Text::Slug` points at that node.

The per-project compiler resolves the same call (Shop.Web, `Checkout.aspx.cs:17`) to
**Shop.Web**/Text.cs, because Shop.Web's own source type wins over the referenced
one. The check must report that edge as **contradicted** (a merged duplicate).

The other in-source calls must be **confirmed**:

| Caller | Callee |
|---|---|
| Page_Load | PriceCalculator::Total |
| Page_Load | OrderStore::Save |
| PriceCalculator::Total | DiscountPolicy::Apply |
| DiscountPolicy::Apply | PriceCalculator::Round |
| OrderStore::Save | OrderStore::ConnectionString |
| OrderStore::Total | OrderStore::ConnectionString |
| OrderService::GetTotal | OrderStore::Total |

`Gateway.Charge` (binary-only DLL) binds to nothing in either build, so the graph
has no edge for it.

## Overloads (added 2026-12-08, protocol 2)

`PriceCalculator` has two overloads of `Round`: `Round(decimal)` (lines 15-18) and
`Round(decimal, int)` (lines 21-24). Each is its own Function node:

- `Function:<repo>:Shop.Core.PriceCalculator::Round(decimal)` and
  `...::Round(decimal,int)`; both have `name` `Shop.Core.PriceCalculator::Round`,
  `signature` `Round(decimal)` / `Round(decimal,int)`, `overloads` 2, and their own lines.
- `DiscountPolicy::Apply` calls `Round(decimal)` (one argument), not `Round(decimal,int)`.
- `Round(decimal)` calls `Round(decimal,int)` (line 17). Both edges are **confirmed**.
- A lookup by the old id `Function:<repo>:Shop.Core.PriceCalculator::Round` or by the
  name `Shop.Core.PriceCalculator::Round` returns both overloads.
- Shop.Core stays all reuse; the cycle is unchanged.
- Negative controls: an `Apply` edge pointed at `Round(decimal,int)`, or both overloads
  collapsed into one node, must be reported **contradicted** by the compiler check.
