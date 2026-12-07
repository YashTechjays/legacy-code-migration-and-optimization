# Traced recording: phx-demo / shop-web (run phx-9e215826)

Legacy runtime lma-php:5.6-phx with Xdebug function traces (computerized format), one trace per case. Data: synthetic seed (Mode B). Facts below are observed only; nothing is removed.

- static CALLS edges in scope: 4, runtime-confirmed: 4 (1.0); of these 0 were low-confidence candidates (resolved by method name)
- dynamic call sites in scope: 1, settled: 1 (2 target edge(s) added as runtime-confirmed)
- static edges not observed: 0; missing edges (call seen, no graph edge): 0

## /checkout.php

11 case(s), 364 trace frames. Static edges confirmed 4/4.
Untraced vs traced recording: 11/11 cases identical.
- settled `$handler` at lib/notify.php:5: Function:shop-web:notify_by_email (cases post-0, post-1, post-2, post-3, post-4, post-5, post-6, post-missing, case-post-0.xt:66); Function:shop-web:notify_by_sms (cases session-1, case-session-1.xt:66)

Graph writes: [{"confirmed": 4, "settled_edges": 2, "unresolved_marked": 1}]
