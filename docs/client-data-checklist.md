# What we ask a client for (data and traffic)

Policy D25. We ask for three things, most useful first. Anything the client declines
is replaced by synthetic data, and every evidence report says which source was used, so
weaker proof is never hidden.

## 1. Query statistics export (always ask)
- **What:** an export of database query statistics. No customer data is in it.
  - SQL Server: Query Store export, or `sys.dm_exec_query_stats` with plan handles.
  - MySQL / MariaDB: the slow query log, or a `performance_schema` digest export.
  - Postgres: `pg_stat_statements`.
- **Why:** it shows which reports and queries are actually slow and how often they run.
  Optimization then works on the client's real priorities.
- **Their effort:** one export by a DBA. Read-only.

## 2. A masked copy of the staging database
- **What:** a copy of staging, or of production restored to staging, with personal data
  masked before it leaves the client: names, emails, addresses, phone numbers, payment
  data, free-text notes. We can supply a masking script for them to review and run. The
  schema, keys, row counts and value distributions stay as they are.
- **Why:**
  - data migration dry runs reconcile real row counts and checksums;
  - optimization benchmarks run on real data shapes (synthetic speed-ups may not hold);
  - characterization tests can seed from realistic rows.
- **Their effort:** one masked backup, delivered by their usual secure transfer.

## 3. Permission to record traffic on staging (never production)
- **What:** a recording proxy in front of the legacy app on staging. It captures
  requests, responses and database changes while their QA team clicks through the
  normal flows.
- **Why:** real behaviour to replay against the migrated code (ladder rungs 3 and 4),
  instead of generated test cases only.
- **Production recording:** only with separate written approval and masking at capture.
- **Their effort:** a staging environment and a QA session.

## How we handle what we receive
- It stays in an isolated sandbox. Nothing is written back to any client system, and
  production runs stay with the client's people.
- It is deleted at the end of the project, and the deletion is confirmed in writing.
- Credentials are read-only and scoped. They live only in the project's local `.env`,
  never in code, logs or model prompts.
- Secrets in code or config are redacted before any model call.
- Each evidence report states its data source: real staging, masked copy or synthetic.

## Questions to settle with the client
- Who signs off the masking rules?
- Which staging environment can host the recording proxy, and for how long?
- Is a second AI model allowed for cross-checks on this project (D25)? If yes, which
  model, and who approves it? This goes in the manifest as `second_model.approved_by`.
- May client code be processed on our cloud Windows VM for legacy .NET builds (D25)?
