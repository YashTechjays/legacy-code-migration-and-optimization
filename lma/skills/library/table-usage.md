---
name: table-usage
description: What reads or writes a database table, across repos ("what touches table X").
version: 1
---
Use this for questions about every piece of code that touches a table.

1. Call `find_db_usage` with the table name. It returns functions grouped by repo, writers
   first, plus the SQL views and stored procedures that read the table.
2. Answer grouped by repo. Within a repo, writers before readers. One line per function
   or entry point, each with its citation.
3. If a repo has more than about eight users of the table, list the writers in full, then
   the most important readers, then the count of the rest. Never drop a writer.
4. Say whether the repos share the table through one database or through HTTP calls
   (`find_cross_repo_links` shows both).
5. Add the SQL views, stored procedures and reports that read the table.
6. Completeness caveats belong in the "Unknown / unresolved:" line: SQL built at run time,
   table names held in variables, and modules loaded by configuration (if the writers
   include plug-in modules, also load the `plugin-dispatch` skill).
