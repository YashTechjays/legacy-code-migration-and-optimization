# Evidence: `lma triage` runs

Unedited reports from `runs/` (gitignored), copied here. Each `.md` names its command,
commit and rule-pack version; the `.json.gz` is the full result (every project, reason,
function tag and hotspot). Summary and reading guide: `docs/triage-and-verification.md`.

| File | Command |
|---|---|
| `orchard.{md,json.gz}` | `lma triage real-targets/orchard --solution src/Orchard.sln` |
| `eshop-mvc.{md,json.gz}` | `lma triage real-targets/eshop-legacy --repo eshop-mvc --solution eShopLegacyMVC.sln` |
| `eshop-webforms.{md,json.gz}` | `lma triage real-targets/eshop-legacy --repo eshop-webforms --solution eShopLegacyWebForms.sln` |
| `eshop-ntier.{md,json.gz}` | `lma triage real-targets/eshop-legacy --repo eshop-ntier --solution eShopLegacyNTier.sln` |
| `fixture-legacy-solution.{md,json}` | `lma triage tests/fixtures/dotnet/legacy-solution.manifest.yaml --solution Shop.sln --no-write` |

Prerequisites: `make roslyn && make up`, then `lma fetch <target> --packages` and
`lma ingest <target>`. Quick look:
```bash
zcat < docs/evidence/triage/orchard.json.gz | jq '.summary'
zcat < docs/evidence/triage/orchard.json.gz | jq -c '.projects[] | {name, bucket, pct, needs_human}'
```
