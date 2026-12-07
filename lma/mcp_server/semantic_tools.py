"""Read-only `semantic_search`: nearest embedded summaries / facts cards to a question.

The question is embedded with the same LOCAL model that embedded the rows (`lma embed`),
and compared by cosine similarity inside one project and one model. Every hit carries
repo/path/lines evidence and says where its text came from (model summary, feature node, or
a deterministic facts card). Similarity is a lead, not proof: callers confirm with
read_source / get_symbol. Inputs are validated here as well as by the MCP schema.
"""

from __future__ import annotations

from typing import Any

from lma.summarise.embed import Embedder, EmbedderUnavailable
from lma.summarise.vectors import VectorStore

LEVELS = ("function", "file", "module", "repo", "feature")
MAX_QUERY = 500
MAX_LIMIT = 50
SNIPPET = 300
Result = dict[str, Any]


class ToolInputError(ValueError):
    """Bad tool input; the message is safe to show to the model."""


def check_inputs(
    query: Any, level: Any, repo: Any, limit: Any
) -> tuple[str, str | None, str | None, int]:
    if not isinstance(query, str) or not query.strip():
        raise ToolInputError("query is required")
    if len(query) > MAX_QUERY:
        raise ToolInputError(f"query must be at most {MAX_QUERY} characters")
    if level not in (None, "", *LEVELS):
        raise ToolInputError(f"level must be one of {', '.join(LEVELS)}")
    if repo is not None and (not isinstance(repo, str) or len(repo) > 200 or "\n" in repo):
        raise ToolInputError("repo must be one line of at most 200 characters")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_LIMIT:
        raise ToolInputError(f"limit must be an integer from 1 to {MAX_LIMIT}")
    return query.strip(), level or None, repo or None, limit


def _evidence(repo: Any, path: Any, start: Any, end: Any) -> dict[str, Any] | None:
    if not repo or not path or start is None:
        return None
    end = end or start
    return {
        "repo": repo, "path": path, "line_start": int(start), "line_end": int(end),
        "cite": f"[{repo}/{path}:L{int(start)}-L{int(end)}]",
    }  # fmt: skip


class SemanticTools:
    def __init__(self, project: str, vectors: VectorStore, embedder: Embedder) -> None:
        self.project = project
        self.vectors = vectors
        self.embedder = embedder

    async def semantic_search(
        self, query: str, level: str | None = None, repo: str | None = None, limit: int = 10
    ) -> Result:
        try:
            q, lv, rp, n = check_inputs(query, level, repo, limit)
        except ToolInputError as e:
            return {"results": [], "evidence": [], "notes": [str(e)]}
        info = self.embedder.info
        hits = await self.vectors.search(
            self.project, info.model_id, self.embedder.query(q), n, lv, rp
        )
        results, ev, seen = [], [], set()
        for h in hits:
            r = h.row
            item = _evidence(r.repo, r.path, r.line_start, r.line_end)
            results.append({
                "node": r.node_id, "level": r.level, "source": r.source,
                "score": round(h.score, 4), "text": r.text[:SNIPPET],
                "cite": item["cite"] if item else None,
            })  # fmt: skip
            if item and item["cite"] not in seen:
                seen.add(item["cite"])
                ev.append(item)
        notes = [
            f"ranked by cosine similarity with a local model ({info.model_id}, {info.library}); "
            "similar text is a lead, not proof: confirm with read_source or get_symbol",
            "source: 'summary' = model-written summary (cited claims), 'feature' = feature "
            "node (model-named), 'facts' = deterministic card from the graph (no model)",
        ]
        if not hits:
            notes.append(
                f"no embeddings for project {self.project!r} and model {info.model_id}"
                f"{' with this filter' if lv or rp else ''}; run `lma embed <target>`"
            )
        return {"results": results, "evidence": ev, "notes": notes}


def unavailable(e: EmbedderUnavailable) -> Result:
    return {"results": [], "evidence": [], "notes": [str(e)]}
