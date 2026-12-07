# Proposed D28 entry (freshness sign-off)

## D28 · 2026-12-08 · Signed freshness policy per report (ladder (d) cache, (e) pre-generation)
- A report's freshness policy counts as signed off only when its `signoff` block holds an
  Ed25519 signature that verifies against a signer in the manifest's `freshness_signers`
  (name + public key) over a canonical form of project, report, freshness,
  max_staleness_s, vary_by, target_ms, async_over_ms, signer and date. Changing any of
  them voids it. `lma/optimize/signoff.py`, `lma/optimize/policy.py`.
- `approved_by` / `approved_on` are informational only. Old policy files load unchanged
  and count as unsigned.
- `lma policy draft` writes a draft (graph read tables = invalidation events, writers with
  file:line, measured ladder numbers) and a one-page plain-language sign-off sheet.
  `lma policy keygen` / `lma policy sign` are client-side; the private key stays with the
  client. The agent has no private key, never signs and never writes an approval (a unit
  test checks that no other module calls the signing code). `lma policy verify` shows the state.
- Invalidation is checked from the graph for every report (generated cache code, in memory),
  and live with a synthetic control entry, so one cached report is dropped and another kept
  on the same write. Negative controls (wrong map) are rejected.
- Evidence: docs/evidence/freshness-policy/ (signed run: cache recommended; tampered run:
  bad_signature, not recommended; 13 sign-off negative controls).

## CLAUDE.md lines that should change
- "Current state", add under D27: "D28 (8 Dec): signed freshness policy (`lma policy draft |
  keygen | sign | verify`, Ed25519, `freshness_signers` in the manifest); free-text approval is
  informational only. Evidence: docs/evidence/freshness-policy/."
- "Optimization track", point 4: "Freshness: per-report policy signed off by the client
  (Ed25519 signature by a signer registered in the manifest, over the exact policy in use;
  any change voids it). Invalidation is event-based: ..."
- "Commands": add "`lma policy draft <target> --report R` | `lma policy keygen --name N --out
  DIR` (client) | `lma policy sign <target> --report R --key K --signer N` (client) |
  `lma policy verify <target>`".
- "Open decisions": remove "Signed freshness policy per report before cache /
  pre-generation is recommended (D27)" from DECISIONS.md open items once merged.
