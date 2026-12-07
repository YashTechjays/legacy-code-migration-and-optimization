# F1 run: demo / shop-web

F1 PHP templates / jQuery -> React + TypeScript. Legacy runtime lma-php:5.6 (runs with stand-ins); base data: synthetic seed (3 rows per table, Mode B seed). Output repo `workspaces/demo/f1/shop-web-react` at `4256344dea2d`. Worker claude_sdk (claude-opus-5-5), agent cost $0.12.

Verified = type-checks and builds, and every case (incl. hidden ones) shows the same text, forms, links, interaction results and screenshot (within the threshold) as the legacy page; guards clean.

| Page | Status | Attempts | Cost | Cases passed | Detail |
|---|---|---:|---:|---:|---|
| /checkout.php | **verified** | 1 | $0.12 | 3/3 | rung 1 passed, rung 6 passed |
