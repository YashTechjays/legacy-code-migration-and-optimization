---
name: report-optimization
description: Why a report, view or stored procedure is slow, and how to optimize it.
version: 1
---
Use this for "why is X slow" and "how would you optimize X" questions about a report, a
SQL view or a stored procedure.

1. Call `analyze_report` with the report's name. Do not work the answer out from
   `search_code` results: the tool already holds the dependency chain, the query stats and
   the ranked proposals.
2. Give the dependency chain first (report -> code -> stored procedure / view -> tables),
   one line, cited.
3. Give the query stats (calls, avg_ms, p95_ms) with the stats-file citation. If the tool
   returns no stats, write "query stats: unknown" and say none were ingested.
4. Name each SQL smell the tool reports (for example a correlated subquery, `SELECT *`, a
   function on an indexed column), with its own citation. Do not leave one out.
5. Then the proposals, in the tool's ranked order, ONE line per proposal: what it is, the
   estimated gain labelled "estimate", the key detail (for a cache: the cache key, which
   must include tenant and role; for time-dependent SQL: the as-of date), ending with that
   proposal's `cite`. No sub-bullets under a proposal.
6. Close with one line: these are recommendations only, nothing was changed, and each one
   needs the parity tests and a before/after benchmark before it is applied.
