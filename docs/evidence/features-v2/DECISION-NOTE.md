# Proposed D28 (feature mapper v2, local embeddings)

## D28 - Feature mapper v2 and local embeddings (8 Dec 2026)
- Feature mapper v2 is the default (`lma features --mapper v2`). Shared library code
  (bootstrap-loaded files, files included by 2+ files, plug-in candidates, tables written by
  many pages) is never merge evidence; pages merge on a shared class, shared own code, or a
  file-name prefix plus own code / an uncommon table. Clusters never cross repos.
- Plug-in directories loaded by dynamic includes become plug-in families, linked to their
  loading feature as candidates only; the dynamic include stays UNRESOLVED.
- Every function outside all clusters carries a reason (named_in_text with cite, dispatch,
  magic, third party, called_by_unreached, no_reference). Dynamic names are not guessed.
- Measured on osCommerce against a hand-written truth: purity 0.954 -> 1.0, wrong merges
  3 -> 0, unreached without a reason 2,092 -> 0. Without the cut-off the 3 wrong merges
  return (negative control). Pair recall stays low (0.024): v2 is conservative.
- Embeddings: local fastembed model BAAI/bge-small-en-v1.5 (ONNX, CPU, offline after a
  one-time download; model id includes the ONNX sha256). Table lma_embeddings (pgvector),
  incremental by text hash. MCP tool semantic_search in ALL_TOOLS, not in DEMO_TOOLS.
  recall@5 on 23 labelled queries: 0.913 vs search_code 0.478 (random-vector control
  0.130, bag-of-words ablation 0.391).
- Embeddings are not a mapper signal: the only gain came at one threshold tuned on the
  evaluation truth, with wrong merges 0.03 below it.

## CLAUDE.md lines to change
- Current state, add: "D28 (8 Dec): feature mapper v2 (library cut-off, prefix merge,
  plug-in families, reasons for unreached code; truth lma/evals/feature_truth/oscommerce.yaml,
  `lma features --truth`), local embeddings (`lma embed`, lma/summarise/embed.py, table
  lma_embeddings), MCP semantic_search. Evidence: docs/evidence/features-v2."
- Not built: remove "embeddings".
- Agent tools: "Also built: get_summary, list_features, semantic_search (14 tools)."
- Commands, add: "`lma embed -p <project> [--download]` | `uv run python -m
  lma.evals.semantic_recall [--control random|bow]`".
- Layout, knowledge layer: "Postgres with pgvector (metadata, summaries, embeddings from a
  local model)".
