# F1 run: legacy-solution / shop

F1 PHP templates / jQuery -> React + TypeScript. Legacy runtime None (needs the Windows host); base data: None. Output repo `workspaces/legacy-solution/f1/shop-react` at `674cbb97089f`. Worker claude_sdk (claude-opus-5-5), agent cost $0.19.

Verified = type-checks and builds, and every case (incl. hidden ones) shows the same text, forms, links, interaction results and screenshot (within the threshold) as the legacy page; guards clean.

| Page | Status | Attempts | Cost | Cases passed | Detail |
|---|---|---:|---:|---:|---|
| /Checkout.aspx | **needs-review** | 1 | $0.19 | - | the page data API writes to the database: a person checks it (rung 4 is not run for F1); Web Forms page: a person reviews every port (CLAUDE.md); UI parity needs the Windows host |
