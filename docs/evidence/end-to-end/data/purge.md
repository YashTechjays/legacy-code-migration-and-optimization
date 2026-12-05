# Data script dry run: `<scratch>/003_purge.sql`

Sandbox: MariaDB 11.4 in Docker, offline, synthetic seed. Script ran without errors.

Production: a person runs it (the agent never touches a client database).

| table | rows before | rows after | checksum | columns added | columns removed |
|---|---:|---:|---|---|---|
| invoices | 3 | 2 | changed |  |  |
| orders | 3 | 3 | same |  |  |
| users | 3 | 3 | same |  |  |
| v_monthly_revenue | 1 | 1 | same |  |  |

**Rows lost in: invoices** (check before any real run)
