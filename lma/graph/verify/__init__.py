"""Graph verification (CLAUDE.md layer 4). Later steps trust the graph, so it is checked
first: edges against the compiler's symbol resolution (compiler.py), and a second build of
the graph against the first and against what Neo4j holds (rebuild.py)."""
