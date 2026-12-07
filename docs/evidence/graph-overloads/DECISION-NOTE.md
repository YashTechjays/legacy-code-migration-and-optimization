# Proposed decision note (for the lead to copy into DECISIONS.md)

## D28 (8 Dec 2026) - one graph Function node per C# overload

- Closes the D27 open decision. Each .NET method overload is its own Function node with id
  `Function:<repo>:Ns.Type::Method(int,string)`. `name` stays `Ns.Type::Method`, and the new
  `signature` property holds `Method(int,string)`. When there are several overloads, `overloads` = N.
- Parameter types use short names. Rules: `ref`/`out`/`in`/`params` are kept, generics are kept
  (`List<T>`), and IntPtr/UIntPtr become nint/nuint, so syntax mode and semantic mode give the
  same id. Constructors are `.ctor`/`.cctor`. Explicit interface members are `IFoo.M(..)`.
- Roslyn sidecar protocol 2 (image `lma-roslyn:2`). Each CALLS edge records how its target was
  chosen:
  - `bound` - the compiler's choice;
  - `arity` - the only overload that accepts the argument count;
  - `ambiguous` - one dynamic/low edge per candidate, carrying `candidates` = n. It never
    falls back to the first candidate.
- The compiler check in verify-graph understands overloads. It names "another overload" when
  an edge points at a sibling, and it reports results per binding.
- Spot-check prompt is spotcheck-v3. Its rule: confirm only if the call binds to the overload shown.
- Backward compatible:
  - an MCP lookup by the old id, by the plain name or by `Type::Method` returns the whole method
    group, with each overload listed and a note;
  - `get_callers`/`get_callees` say which overload (`of`).
  - PHP ids are unchanged; the canonical graphs are byte-identical.
- Measured on Orchard:
  - compiler-bound edges: 16,819 of 16,821 confirmed;
  - spot-check 73.0% raw / 91.2% weighted, against 68.7% / 76.0% in D27;
  - the old check let a collapsed graph through at 99.8%; the new check catches collapsed and
    sibling-moved edges.
  Evidence: docs/evidence/graph-overloads/.
- The lead must run `make roslyn` once after the merge, because the old `lma-roslyn:1` image
  no longer matches the protocol.

## CLAUDE.md lines that should change

- "Current state" .NET adapter bullet: add "one Function node per overload (id carries the
  parameter types, D28); sidecar protocol 2, image lma-roslyn:2".
- "Graph schema", after "Every node: ...": add "C# Function ids carry the parameter list
  (`Ns.Type::Method(int,string)`); `name` is the method group, `signature` the overload."
- "Agent tools (MCP server)": add "A method-group id or plain name returns every overload."
- DECISIONS.md line ~502 (D27 open item "Graph Function nodes per overload, or compare compiler
  and model checks by method name"): mark it closed by D28.
- docs/end-to-end.md line ~185 ("one Function node per Type::Method, so overloads share a
  node"): replace it with "one Function node per overload (D28)".
