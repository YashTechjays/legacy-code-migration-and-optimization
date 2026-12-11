"""Question memory: accepted answers of one project, offered to later similar questions.

- What is kept: only answers that passed the citation check, and of those only the lines
  that carry a citation (facts with evidence). Stored per project in
  `workspaces/<project>/memory/qa.json`; it never leaves the project (CLAUDE.md principle 6).
- Freshness: every remembered line is tied to the sha256 of the files it cites, taken from
  the ingested checkout when the answer was accepted. At recall each file is hashed again;
  a line whose file changed, moved or is gone is dropped, so a remembered citation always
  points at the same content it was checked against.
- Recall: by word overlap between questions, or by meaning when a local embedding model is
  given (the one `lma embed` uses; nothing leaves the machine, no LLM call). Embeddings
  alone rate "what touches orders?" and "what touches invoices?" as near-identical
  (measured: 0.89, above real paraphrases at 0.75-0.82), so both paths also require the two
  questions to be about the same tables (the planner's graph lookup); without tables, they
  must share a graph symbol. The lines go into the briefing marked as memory, their spans
  into the evidence the citation check uses. They are a starting point: the agent still
  has to answer the question asked.
- Remembered lines were written by a model from client code. They are data: lines that
  read like instructions to an AI are not recalled (lma.gateway.injection).

Same file handling as the project memory (lma/memory/playbook.py). Framework-free.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from lma.gateway.injection import scan
from lma.gateway.redact import redact
from lma.memory.playbook import _load, _save

CITE = re.compile(r"\[([A-Za-z0-9._-]+)/([^\]\s:]+):L(\d+)(?:-L(\d+))?\]")
MAX_ENTRIES = 200  # per project; the least recently used entry goes first
MAX_LINES = 12  # remembered lines per answer
MAX_LINE_CHARS = 400
MIN_SCORE = 0.6  # word overlap (Jaccard) needed to recall an entry
# Cosine needed to recall by meaning. Measured with BAAI/bge-small-en-v1.5 on the demo
# questions: paraphrases 0.75-0.92, unrelated questions 0.53-0.74, the same question about
# another table 0.89-0.91. So the threshold only drops loosely related questions; telling
# "orders" from "invoices" is the job of `same_subject`.
MIN_COSINE = 0.74
RECALL_LIMIT = 2  # entries offered to one question
_WORD = re.compile(r"[a-z0-9_]{3,}")
_STOP = {
    "the", "and", "for", "what", "where", "which", "how", "does", "are", "with", "from", "into",
    "that", "this", "when", "who", "why", "all", "any", "its", "they", "them", "there", "would",
    "you", "across", "repos", "repo", "code",
}  # fmt: skip


class QuestionEmbedder(Protocol):
    """The part of lma.summarise.embed.Embedder this module needs."""

    def passages(self, texts: list[str]) -> list[list[float]]: ...


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na, nb = sum(x * x for x in a) ** 0.5, sum(y * y for y in b) ** 0.5
    return dot / (na * nb) if na and nb else 0.0


def same_subject(a: dict[str, list[str]] | None, b: dict[str, list[str]] | None) -> bool:
    """Are two questions about the same things in the graph? Tables decide when either
    question names one; otherwise one shared symbol is enough. Unknown subjects (None, e.g.
    an entry saved without a plan) do not block recall by words, see `recall`."""
    if a is None or b is None:
        return True
    ta, tb = set(a.get("tables", [])), set(b.get("tables", []))
    if ta or tb:
        return ta == tb
    sa, sb = set(a.get("symbols", [])), set(b.get("symbols", []))
    return bool(sa & sb) or not (sa or sb)


def terms(question: str) -> set[str]:
    return {w for w in _WORD.findall(question.lower()) if w not in _STOP}


def similarity(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def cited_files(line: str) -> set[str]:
    return {f"{m.group(1)}/{m.group(2)}" for m in CITE.finditer(line)}


def spans(line: str) -> list[dict[str, Any]]:
    return [
        {"repo": m.group(1), "path": m.group(2), "line_start": int(m.group(3)),
         "line_end": int(m.group(4) or m.group(3))}
        for m in CITE.finditer(line)
    ]  # fmt: skip


def file_hashes(roots: dict[str, Path], files: set[str]) -> dict[str, str]:
    """sha256 of each 'repo/path' in the ingested checkout (path-jailed, read-only). A file
    that cannot be read has no entry, so nothing about it is remembered or recalled."""
    out: dict[str, str] = {}
    for key in sorted(files):
        repo, _, path = key.partition("/")
        root = roots.get(repo)
        if root is None or not path:
            continue
        base = Path(root).resolve()
        target = (base / path).resolve()
        if target.is_relative_to(base) and target.is_file():
            out[key] = hashlib.sha256(target.read_bytes()).hexdigest()
    return out


@dataclass
class Recalled:
    id: str
    question: str
    score: float
    saved_at: str
    matched_by: str  # "words" | "meaning"
    lines: list[str]
    dropped_stale: int = 0
    dropped_suspect: int = 0
    evidence: list[dict[str, Any]] = field(default_factory=list)


def _id(question: str) -> str:
    return hashlib.sha256(" ".join(sorted(terms(question))).encode()).hexdigest()[:12]


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class QAMemory:
    def __init__(
        self, root: Path, project: str, embedder: QuestionEmbedder | None = None,
        embed_model: str = "",
    ) -> None:  # fmt: skip
        self.project = project
        self.file = Path(root) / project / "memory" / "qa.json"
        self.embedder = embedder
        self.embed_model = embed_model  # vectors of another model are never compared

    def _vector(self, question: str) -> list[float] | None:
        if self.embedder is None:
            return None
        return [round(x, 5) for x in self.embedder.passages([question])[0]]

    def load(self) -> dict[str, Any]:
        return _load(self.file, {"project": self.project, "version": 1, "entries": {}})

    def entries(self) -> list[dict[str, Any]]:
        return sorted(self.load()["entries"].values(), key=lambda e: e["saved_at"], reverse=True)

    # ------------------------------------------------------------------ write
    def remember(
        self, question: str, answer: str, roots: dict[str, Path], *, model: str = "",
        prompt_version: str = "", run_id: str = "", subject: dict[str, list[str]] | None = None,
    ) -> dict[str, Any] | None:  # fmt: skip
        """Keep the cited lines of an ACCEPTED answer (the caller checks that). Returns the
        entry, or None when no line could be tied to a readable file."""
        question = redact(question).text
        kept: list[str] = []
        for raw in answer.splitlines():
            line = redact(raw.strip().lstrip("-* ").strip()).text
            if line and CITE.search(line) and len(line) <= MAX_LINE_CHARS:
                kept.append(line)
        hashes = file_hashes(roots, {f for ln in kept for f in cited_files(ln)})
        kept = [ln for ln in kept if cited_files(ln) <= hashes.keys()][:MAX_LINES]
        if not kept or not terms(question):
            return None
        used = {f for ln in kept for f in cited_files(ln)}
        data = self.load()
        entry = {
            "id": _id(question), "question": question, "terms": sorted(terms(question)),
            "lines": kept, "files": {f: hashes[f] for f in sorted(used)},
            "saved_at": _now(), "last_used": _now(), "uses": 0,
            "model": model, "prompt_version": prompt_version, "run_id": run_id,
            "subject": subject, "vector": self._vector(question),
            "embed_model": self.embed_model if self.embedder is not None else "",
        }  # fmt: skip
        entry["uses"] = int(data["entries"].get(entry["id"], {}).get("uses", 0))  # a refresh
        data["entries"][entry["id"]] = entry
        while len(data["entries"]) > MAX_ENTRIES:
            oldest = min(data["entries"].values(), key=lambda e: e["last_used"])
            del data["entries"][oldest["id"]]
        _save(self.file, data)
        return entry

    def forget(self, entry_id: str | None = None) -> int:
        """Remove one entry, or all of them. Returns how many were removed."""
        data = self.load()
        before = len(data["entries"])
        if entry_id is None:
            data["entries"] = {}
        else:
            data["entries"].pop(entry_id, None)
        _save(self.file, data)
        return before - len(data["entries"])

    # ------------------------------------------------------------------ read
    def recall(
        self, question: str, roots: dict[str, Path], *, limit: int = RECALL_LIMIT,
        min_score: float = MIN_SCORE, subject: dict[str, list[str]] | None = None,
    ) -> list[Recalled]:  # fmt: skip
        """The most similar earlier questions, with the lines that are still fresh."""
        data = self.load()
        question = redact(question).text
        want = terms(question)
        vec = self._vector(question) if data["entries"] else None
        scored: list[tuple[float, str, dict[str, Any]]] = []
        for e in data["entries"].values():
            if not same_subject(subject, e.get("subject")):
                continue
            words = similarity(want, set(e["terms"]))
            if words >= min_score:
                scored.append((words, "words", e))
                continue
            comparable = vec and e.get("vector") and e.get("embed_model") == self.embed_model
            if comparable and subject is not None and e.get("subject") is not None:
                cos = _cosine(vec or [], e["vector"])
                if cos >= MIN_COSINE:
                    scored.append((cos, "meaning", e))
        scored.sort(key=lambda t: (-t[0], t[2]["id"]))
        out: list[Recalled] = []
        touched = False
        for score, how, e in scored:
            if len(out) >= limit:
                break
            now = file_hashes(roots, set(e["files"]))
            fresh = [ln for ln in e["lines"]
                     if all(now.get(f) == e["files"][f] for f in cited_files(ln))]  # fmt: skip
            safe = [ln for ln in fresh if not scan(ln)]
            if not safe:
                continue
            e["uses"], e["last_used"], touched = int(e.get("uses", 0)) + 1, _now(), True
            out.append(Recalled(
                id=e["id"], question=e["question"], score=round(score, 2),
                saved_at=e["saved_at"], matched_by=how, lines=safe,
                dropped_stale=len(e["lines"]) - len(fresh),
                dropped_suspect=len(fresh) - len(safe),
                evidence=[s for ln in safe for s in spans(ln)],
            ))  # fmt: skip
        if touched:
            _save(self.file, data)
        return out
