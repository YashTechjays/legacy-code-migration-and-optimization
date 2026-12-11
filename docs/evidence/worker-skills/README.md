# Evidence: skills for the migration workers (11 Dec 2026, D31)

Skills now have a `scope`. The question workflow sees `qa` skills (5); the Mode A fix worker
sees `dotnet` skills (3: `json-serializer-swap`, `config-and-sqlclient`, `nunit2-to-nunit3`);
the PHP -> Python worker sees `modeb` skills (2: `php-loose-comparison`,
`php-number-formatting`). A worker gets the index of its scope in its system prompt and one
extra tool, `load_skill`. A worker cannot load another scope's skill.

One live run, once: the loose-comparison endpoint from `docs/evidence/d25/juggling-invoice.php`
(`if ($raw == 0)` on request input) in a scratch copy of the demo project, PHP 5.6 -> FastAPI.

- [`modeb-run.md`](modeb-run.md): verified, 16/16 recorded cases (hidden ones included),
  1 attempt, $0.27.
- [`modeb-attempts.json`](modeb-attempts.json): the worker loaded `php-loose-comparison` by
  itself (13 turns, 11 tool calls). The port contains a `php_intval` helper, as the skill asks.

What this does not show: the same endpoint was already verified 16/16 in 1 attempt for $0.25
without skills on 6 Dec (`docs/evidence/d25/juggling-agent-run.md`). So the skill was loaded
and followed, but this run gives no evidence that it improved the result. The three `dotnet`
skills are unit-tested only (index, tool, scope); no Mode A run was made with them.
