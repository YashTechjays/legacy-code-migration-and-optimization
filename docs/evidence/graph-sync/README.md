# Evidence: incremental graph update (11 Dec 2026, D31)

`lma ingest` used to delete a project's graph and load it again. It now compares the new
build with what Neo4j holds (a hash per node and per edge, `ingest_hash`) and writes only the
difference. `lma ingest --full` is the old behaviour.

[`ingest-runs.txt`](ingest-runs.txt) is the unedited output of six steps on a scratch copy of
`demo-targets/` (3 PHP repos, 72 nodes, 88 edges), each run once. After every change the graph
in Neo4j was exported and compared with a fresh build of the same source
(`lma/graph/verify/rebuild.py`, the comparison graph verification uses).

| Step | Nodes written | Edges written | Untouched | Differences vs a fresh build |
|---|---|---|---|---:|
| Nothing changed | 0 | 0 | 72 nodes, 88 edges | not compared |
| One function appended to a file | +1, 5 rewritten | +2, 1 rewritten | 67 nodes, 87 edges | 0 |
| One line edited in the same file | 6 rewritten | 2 rewritten | 67 nodes, 88 edges | 0 |
| One file deleted | 3 deleted, 1 rewritten | 8 deleted | 69 nodes, 82 edges | 0 |

Before the changes, a `triage` property was set on two Function nodes, the way `lma triage`
writes onto the graph. The one in an unchanged file (`place_order`) was still there after all
three changes. The one in the edited file (`notify_customer`) was dropped with the rewrite of
that file, which is intended: a note about code that has changed is stale.

Limits, stated plainly:
- All source files are still parsed on every ingest (0.03 s here). Only the Neo4j writes are
  incremental. On a large solution parsing is the larger cost, and it is not incremental yet.
- A changed file rewrites every node and edge that belongs to it, not only the changed
  function: Function nodes carry no hash of their body.
- Measured on the 72-node demo graph only. Not measured on osCommerce or Orchard.
- Nodes and edges that ingest did not create (Feature nodes, runtime-trace edges) carry no
  `ingest_hash` and are never deleted by a sync.
