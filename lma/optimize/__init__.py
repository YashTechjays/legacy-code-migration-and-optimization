"""Optimization execution (CLAUDE.md "Optimization track"), only after parity.

Candidates come from the report analysis (index DDL, set-based rewrites) or from the
agent; each is applied to a throwaway sandbox database (synthetic data at scale, NOW()
frozen) and kept only if, for every probe, the results are IDENTICAL to the legacy SQL and
the measured time drops. The output is a reviewed migration script plus its evidence;
nothing is ever applied to a client database."""
