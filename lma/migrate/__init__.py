"""Execution layer (framework-independent): work units, the migration workspace (mirror +
worktrees), the build sandbox, the unit tools, the deterministic-upgrade + agent fix loop,
catch-up on legacy commits. Agent backends live in lma/agents/workers (claude_fix.py) and
the LangGraph migration workflow in lma/agents/workflow/migrate_graph.py.
"""
