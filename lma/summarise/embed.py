"""Text embeddings from a LOCAL model: fastembed (ONNX Runtime, CPU), default
BAAI/bge-small-en-v1.5 (384 dimensions). No code or summary text leaves the machine.

The weights are fetched once (`lma embed --download`) into LMA_EMBED_CACHE; every other run
loads them with `local_files_only`, so embedding works offline. The model identity that is
stored with every vector is `<name>@<first 12 hex of the ONNX file's sha256>`: a different
weight file is a different model, and its vectors are never compared with the old ones.

`HashEmbedder` is a deterministic bag-of-words stand-in for unit tests only (no model).
"""

from __future__ import annotations

import hashlib
import math
import os
import re
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path
from typing import Any, Protocol

_WORD = re.compile(r"[a-z0-9]+")


@dataclass(frozen=True)
class ModelInfo:
    name: str  # the name asked for, e.g. BAAI/bge-small-en-v1.5
    source: str  # where the weights come from (fastembed's model description)
    library: str  # e.g. fastembed 0.9.1
    file: str  # ONNX file name inside the model folder
    sha256: str  # of that ONNX file
    dim: int

    @property
    def model_id(self) -> str:
        return f"{self.name}@{self.sha256[:12]}"


class Embedder(Protocol):
    info: ModelInfo

    def passages(self, texts: list[str]) -> list[list[float]]: ...
    def query(self, text: str) -> list[float]: ...


class EmbedderUnavailable(RuntimeError):
    """The local model is not on disk (run `lma embed --download` once) or failed to load."""


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


class LocalEmbedder:
    """fastembed TextEmbedding, loaded once per process (see `local_embedder`)."""

    def __init__(self, model: str, cache_dir: Path, *, download: bool = False) -> None:
        os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
        if not download:
            os.environ.setdefault("HF_HUB_OFFLINE", "1")
        try:
            from fastembed import TextEmbedding
        except ImportError as e:  # pragma: no cover - fastembed is a dependency
            raise EmbedderUnavailable("fastembed is not installed") from e
        try:
            self._model: Any = TextEmbedding(
                model_name=model, cache_dir=str(cache_dir), local_files_only=not download
            )
        except Exception as e:  # fastembed raises plain ValueError / OSError here
            raise EmbedderUnavailable(
                f"embedding model {model} is not available in {cache_dir.name}: run "
                "`lma embed --download` once (fetches the ONNX weights), then it runs offline"
            ) from e
        inner: Any = self._model.model
        desc = inner.model_description
        onnx = Path(inner._model_dir) / desc.model_file
        src = desc.sources
        self.info = ModelInfo(
            name=model,
            source=str(src.hf or src.url or ""),
            library=f"fastembed {metadata.version('fastembed')}",
            file=desc.model_file,
            sha256=_sha256(onnx),
            dim=int(desc.dim),
        )

    def passages(self, texts: list[str]) -> list[list[float]]:
        return [[float(x) for x in v] for v in self._model.passage_embed(texts, batch_size=64)]

    def query(self, text: str) -> list[float]:
        return [float(x) for x in next(iter(self._model.query_embed([text])))]


_LOADED: dict[tuple[str, str], LocalEmbedder] = {}


def local_embedder(model: str, cache_dir: Path, *, download: bool = False) -> LocalEmbedder:
    key = (model, str(cache_dir))
    if key not in _LOADED:
        _LOADED[key] = LocalEmbedder(model, cache_dir, download=download)
    return _LOADED[key]


class HashEmbedder:
    """Tests only: each word hashed into one of `dim` buckets, L2-normalised. Shares words
    = similar; no semantics. Never used by the CLI or the MCP tool."""

    def __init__(self, dim: int = 64) -> None:
        self.info = ModelInfo("test/hash-bow", "none", "lma", "-", "0" * 64, dim)

    def _vec(self, text: str) -> list[float]:
        v = [0.0] * self.info.dim
        for w in _WORD.findall(text.lower()):
            v[int(hashlib.blake2b(w.encode(), digest_size=8).hexdigest(), 16) % self.info.dim] += (
                1.0
            )
        n = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / n for x in v]

    def passages(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def query(self, text: str) -> list[float]:
        return self._vec(text)


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (na * nb)
