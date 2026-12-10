---
name: feature-trace
description: Trace a feature or entry point end to end, across repos (what it calls, what it writes).
version: 1
---
Use this for "trace X end to end" and "what happens when X runs" questions.

1. Start from the entry point in the briefing (or find it with `search_code`).
2. Call `get_neighbourhood` on it (depth 2 is usually enough) to get its calls, its
   database reads and writes, and its outgoing HTTP calls.
3. Follow each HTTP call into the other repo: `find_cross_repo_links` gives the endpoint
   it reaches and the function that handles it. Continue from that function.
4. Present the path in execution order, one step per line: entry point, function calls,
   the HTTP hop (name both repos and the URL), then the tables read and written, each with
   its citation.
5. An UNRESOLVED edge on the path is part of the answer: say where the path cannot be
   followed and why, and stop that branch there.
6. Finish with the tables written, as a list. That is what a migration must preserve.
