# Data script dry run: `<scratch>/002_add_tax.sql`

Sandbox: MariaDB 11.4 in Docker, offline, synthetic seed. Script ran without errors.

Production: a person runs it (the agent never touches a client database).

| table | rows before | rows after | checksum | columns added | columns removed |
|---|---:|---:|---|---|---|
| invoices | 3 | 3 | same |  |  |
| orders | 3 | 3 | changed | tax |  |
| users | 3 | 3 | same |  |  |
| v_monthly_revenue | 1 | 1 | same |  |  |
