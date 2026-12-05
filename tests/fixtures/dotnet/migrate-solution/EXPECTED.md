# migrate-solution: expected outcome of `lma migrate` (B1, Mode A)

Synthetic .NET Framework 4.7.2 solution (no client code). Five projects:

| Unit | What it exercises | Expected status |
|---|---|---|
| Shop.Core | plain library; decimal rounding (`MidpointRounding.AwayFromZero`) | deterministic upgrade only; **verified** once Shop.Core.Tests passes |
| Shop.Data | `System.Data.SqlClient` + `ConfigurationManager` | deterministic rewrite to Microsoft.Data.SqlClient + System.Configuration.ConfigurationManager; **compiles** (no test covers it, so never "verified") |
| Shop.Export | `JavaScriptSerializer` (System.Web.Extensions: no .NET 10 equivalent) | build fails after the rule pack; the agent must port it keeping the exact JSON text; **verified** via OrderExporterTests |
| Shop.Core.Tests | NUnit 2.6.4 via packages.config + HintPath | NUnit 3.14 + NUnit3TestAdapter + Microsoft.NET.Test.Sdk; test code unchanged; **verified** (6 tests pass) |
| Shop.Web | Web Forms page + Web.config | **gated** (Web Forms needs a person; CLAUDE.md "Do not") |

The contract the agent cannot see but must keep: `OrderExporterTests.JsonIsExactlyWhatThePartnerParses`
expects `{"id":7,"customer":"Ada","total":12.5,"lines":1}` byte for byte, and `RoundTrip`
needs `(int)data["id"]` to keep working (JavaScriptSerializer typed integers as `int`).

Web.config has a synthetic password (`fixture-only-pw`) to prove redaction before any model call.
