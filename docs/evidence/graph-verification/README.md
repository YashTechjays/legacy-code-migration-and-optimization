# Evidence: `lma verify-graph` runs

Unedited reports from `runs/` (gitignored), copied here. The `.json.gz` lists every CALLS
edge with its verdict (confirmed / contradicted / unverifiable) and every missing edge.
Summary and reading guide: `docs/triage-and-verification.md`.

| File | Command |
|---|---|
| `orchard.{md,json.gz}` | `lma verify-graph real-targets/orchard` |
| `eshop-legacy.{md,json.gz}` | `lma verify-graph real-targets/eshop-legacy` |
| `fixture-legacy-solution.{md,json}` | `lma verify-graph tests/fixtures/dotnet/legacy-solution.manifest.yaml --no-neo4j` |

Quick look:
```bash
zcat < docs/evidence/graph-verification/orchard.json.gz | jq -c '.compiler[] | {repo, checked, counts}'
zcat < docs/evidence/graph-verification/orchard.json.gz | jq -c '.rebuild[] | {label, differences}'
```
