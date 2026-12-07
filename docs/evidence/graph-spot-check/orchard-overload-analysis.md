# Orchard spot-check: refutations vs overloaded callees (deterministic, post-hoc)

Input: `spotcheck-orchard-20261207T065432Z.json` (prompt spotcheck-v1) and the cached
Roslyn semantic output for the same commit
(`workspaces/orchard/.lma/semantic-orchard-5953441c0b9e-*.json`, `projects[].types[].methods[]`).

Method: for each answered edge, count the declarations of the callee's `Type::Method` name
in the semantic output (distinct path + start line; partial types count once per file).
"overloaded" = more than one declaration. No model is involved in this table.

| compiler verdict | model verdict | callee single | callee overloaded |
|---|---|---:|---:|
| confirmed | confirm | 52 | 12 |
| confirmed | refute | 0 | 16 |
| confirmed | cannot_tell | 3 | 1 |
| contradicted | confirm | 0 | 1 |
| contradicted | refute | 4 | 2 |
| contradicted | cannot_tell | 0 | 1 |
| unverifiable | confirm | 0 | 3 |
| unverifiable | cannot_tell | 0 | 4 |

Reading: every one of the 16 refutations of compiler-confirmed edges has an overloaded
callee, and none of the 55 compiler-confirmed edges with a single-declaration callee was
refuted. The graph keeps one Function node per `Type::Method` (overloads share it, with the
line range of one declaration), and the D17 compiler check compares the method name and
file, not the overload. The model was shown that one declaration and asked (v1) whether the
call binds to it. So these refutations say "the node's line range is a different overload",
not "the call goes to another method". Prompt v2 states the node granularity and asks the
overload question separately; orchard was not re-run on v2 (cost cap).
