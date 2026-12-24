"""Stores hold the indexed documents, sections and chunks, and run keyword search."""

from __future__ import annotations

import heapq
import math
import operator
from array import array
from collections import Counter, defaultdict
from collections.abc import Callable, Collection, Sequence
from typing import Any, Protocol, runtime_checkable

from .chunking import ChunkResult
from .embeddings import EmbeddingError, Vector, normalize
from .models import Chunk
from .search import Query, tokenize

ChunkPredicate = Callable[[Chunk], bool]

try:  # optional: much faster vector search
    import numpy as _np
except ImportError:  # pragma: no cover - depends on the environment
    _np = None  # type: ignore[assignment]


@runtime_checkable
class Store(Protocol):
    """Storage behind an index. This interface may still change before 0.1."""

    name: str

    def document_hashes(self) -> dict[str, str]:
        """Content hash of every stored document, by name. Refresh compares them."""
        ...

    def add(self, result: ChunkResult, vectors: Sequence[Sequence[float]] | None = None) -> None:
        """Add a document's sections and chunks, replacing any earlier version.

        ``vectors`` has one vector per chunk, in order, when an embedder is used. They may
        be compact arrays instead of lists.
        """
        ...

    def remove(self, document: str) -> None:
        """Delete a document with its sections, chunks and vectors."""
        ...

    def clear(self) -> None:
        """Delete all documents with their sections, chunks and vectors."""
        ...

    def get_meta(self, key: str) -> Any:
        """A value stored with ``set_meta``, or ``None``."""
        ...

    def set_meta(self, key: str, value: Any) -> None:
        """Store a JSON-serializable value, such as the settings the index was built with."""
        ...

    def results(self, document: str | None = None) -> list[ChunkResult]:
        """Every document with its sections and chunks, sorted by name, or only the given
        one. Empty if it is not stored."""
        ...

    def vectors(self, texts: Collection[str]) -> dict[str, Sequence[float]]:
        """The stored vectors of chunks with these texts, so they are not embedded again."""
        ...

    def keyword_search(
        self,
        query: Query,
        limit: int,
        predicate: ChunkPredicate | None = None,
        ids: Collection[str] | None = None,
    ) -> list[tuple[Chunk, float]]:
        """The best ``limit`` chunks for ``query`` with their BM25 scores, best first.

        ``predicate`` (filters and quoted phrases) must hold for every returned chunk; apply
        it before ranking, so filtered chunks never take a place in the top ``limit``.
        With ``ids``, only the chunks with these ids are searched; their scores stay the same.
        """
        ...

    def keyword_score_scale(self, query: Query) -> float:
        """The score of a chunk of average length containing every query word once.

        Hybrid search divides keyword scores by this, so a chunk that matches only
        common words scores low even when it is the best keyword match.
        """
        ...

    def vector_search(
        self,
        vector: Vector,
        limit: int,
        predicate: ChunkPredicate | None = None,
        ids: Collection[str] | None = None,
    ) -> list[tuple[Chunk, float]]:
        """The best ``limit`` chunks by cosine similarity to ``vector``, best first.

        ``predicate`` and ``ids`` work as in ``keyword_search``.
        """
        ...

    def size_bytes(self) -> int | None:
        """Approximate size of the stored index, or ``None`` if unknown."""
        ...

    def commit(self) -> None:
        """Make the changes since the last commit permanent."""
        ...

    def rollback(self) -> None:
        """Undo the changes since the last commit."""
        ...

    def close(self) -> None:
        """Release files and connections."""
        ...


class MemoryStore:
    """Keeps everything in memory and ranks chunks with BM25. Nothing is written to disk."""

    name = "memory"

    def __init__(self, *, k1: float = 1.2, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self._meta: dict[str, Any] = {}
        self._old_meta: dict[str, Any] | None = None
        self._reset()
        self.commit()

    def _reset(self) -> None:
        self._results: dict[str, ChunkResult] = {}
        self._chunks: dict[str, Chunk] = {}
        # Ties are broken by document name, then position: the same documents always
        # give the same order, however they were added.
        self._order: dict[str, tuple[str, int]] = {}
        self._lengths: dict[str, int] = {}
        self._chunk_terms: dict[str, tuple[str, ...]] = {}  # to find postings on removal
        self._postings: dict[str, dict[str, int]] = defaultdict(dict)
        self._total_length = 0

        # Normalized, 4 bytes per number. With numpy, rows of the matrix once it is built.
        self._vectors: dict[str, Any] = {}
        self._matrix: Any = None
        self._matrix_ids: list[str] = []
        self._matrix_rows: dict[str, int] = {}

    def clear(self) -> None:
        for name in self._results:
            self._remember(name)
        self._reset()

    def document_hashes(self) -> dict[str, str]:
        return {name: r.document.content_hash for name, r in self._results.items()}

    def add(self, result: ChunkResult, vectors: Sequence[Sequence[float]] | None = None) -> None:
        if vectors is not None and len(vectors) != len(result.chunks):
            raise ValueError(
                f"{result.document.name}: got {len(vectors)} vectors for "
                f"{len(result.chunks)} chunks"
            )
        # Before any change: a bad vector must not leave half a document behind.
        normalized = None if vectors is None else [array("f", normalize(v)) for v in vectors]
        self.remove(result.document.name)
        self._insert(result, normalized)

    def _insert(self, result: ChunkResult, vectors: Sequence[Any] | None) -> None:
        self._results[result.document.name] = result
        if vectors is not None:
            for chunk, vector in zip(result.chunks, vectors, strict=True):
                self._vectors[chunk.id] = vector
            self._matrix = None

        for position, chunk in enumerate(result.chunks):
            counts = Counter(tokenize(chunk.text))
            self._chunks[chunk.id] = chunk
            self._order[chunk.id] = (chunk.document, position)
            self._chunk_terms[chunk.id] = tuple(counts)
            length = sum(counts.values())
            self._lengths[chunk.id] = length
            self._total_length += length
            for term, count in counts.items():
                self._postings[term][chunk.id] = count

    def remove(self, document: str) -> None:
        self._remember(document)
        self._delete(document)

    def _delete(self, document: str) -> None:
        result = self._results.pop(document, None)
        if result is None:
            return
        if any(chunk.id in self._vectors for chunk in result.chunks):
            self._matrix = None

        for chunk in result.chunks:
            self._vectors.pop(chunk.id, None)
            del self._chunks[chunk.id], self._order[chunk.id]
            self._total_length -= self._lengths.pop(chunk.id)
            for term in self._chunk_terms.pop(chunk.id):
                postings = self._postings[term]
                del postings[chunk.id]
                if not postings:
                    del self._postings[term]

    def get_meta(self, key: str) -> Any:
        return self._meta.get(key)

    def set_meta(self, key: str, value: Any) -> None:
        if self._old_meta is None:
            self._old_meta = dict(self._meta)
        self._meta[key] = value

    def results(self, document: str | None = None) -> list[ChunkResult]:
        if document is None:
            return [self._results[name] for name in sorted(self._results)]
        result = self._results.get(document)
        return [result] if result else []

    def vectors(self, texts: Collection[str]) -> dict[str, Sequence[float]]:
        return {
            chunk.text: array("f", self._vectors[chunk_id])
            for chunk_id, chunk in self._chunks.items()
            if chunk.text in texts and chunk_id in self._vectors
        }

    def keyword_search(
        self,
        query: Query,
        limit: int,
        predicate: ChunkPredicate | None = None,
        ids: Collection[str] | None = None,
    ) -> list[tuple[Chunk, float]]:
        total = len(self._chunks)
        if not total or not query.terms or limit < 1:
            return []

        average = self._total_length / total or 1.0
        scores: dict[str, float] = defaultdict(float)
        for term in sorted(set(query.terms)):  # fixed order: float sums stay identical
            postings = self._postings.get(term)
            if not postings:
                continue
            df = len(postings)
            idf = math.log(1 + (total - df + 0.5) / (df + 0.5))
            matches = (
                postings.items()
                if ids is None
                else [(chunk_id, postings[chunk_id]) for chunk_id in ids if chunk_id in postings]
            )
            for chunk_id, tf in matches:
                norm = 1 - self.b + self.b * self._lengths[chunk_id] / average
                scores[chunk_id] += idf * tf * (self.k1 + 1) / (tf + self.k1 * norm)

        def best_first(item: tuple[str, float]) -> tuple[float, tuple[str, int]]:
            return -item[1], self._order[item[0]]

        if predicate is None:
            best = heapq.nsmallest(limit, scores.items(), key=best_first)
            return [(self._chunks[chunk_id], score) for chunk_id, score in best]

        hits: list[tuple[Chunk, float]] = []
        for chunk_id, score in sorted(scores.items(), key=best_first):
            chunk = self._chunks[chunk_id]
            if not predicate(chunk):
                continue
            hits.append((chunk, score))
            if len(hits) == limit:
                break

        return hits

    def keyword_score_scale(self, query: Query) -> float:
        total = len(self._chunks)
        # With tf = 1 at average length, a word adds exactly its idf to the BM25 score.
        # Words that occur nowhere count with the highest idf: the question asks for
        # something the keyword index cannot find.
        return sum(
            math.log(1 + (total - df + 0.5) / (df + 0.5))
            for df in (len(self._postings.get(term, ())) for term in sorted(set(query.terms)))
        )

    def vector_search(
        self,
        vector: Vector,
        limit: int,
        predicate: ChunkPredicate | None = None,
        ids: Collection[str] | None = None,
    ) -> list[tuple[Chunk, float]]:
        if not self._vectors or limit < 1:
            return []

        query = normalize(vector)
        dimensions = len(next(iter(self._vectors.values())))
        if len(query) != dimensions:
            raise EmbeddingError(
                f"Query vector has {len(query)} dimensions, the index has {dimensions}. "
                "Was the embedder changed without a refresh?"
            )

        if _np is not None:
            if self._matrix is None:
                self._matrix_ids = sorted(self._vectors, key=self._order.__getitem__)
                self._matrix = _np.empty((len(self._matrix_ids), dimensions), dtype=_np.float32)
                for row, chunk_id in enumerate(self._matrix_ids):
                    self._matrix[row] = self._vectors[chunk_id]
                # Rows are views of the matrix, so the vectors are not kept twice.
                self._vectors = dict(zip(self._matrix_ids, self._matrix, strict=True))
                self._matrix_rows = {chunk_id: i for i, chunk_id in enumerate(self._matrix_ids)}

            # Always the whole matrix: a smaller product could differ in the last digit.
            scores = self._matrix @ _np.asarray(query, dtype=_np.float32)
            if ids is None:
                order = _np.argsort(-scores, kind="stable")
            else:
                rows = sorted(self._matrix_rows[i] for i in ids if i in self._matrix_rows)
                order = _np.asarray(sorted(rows, key=lambda row: -scores[row]), dtype=int)

            ranked = ((self._matrix_ids[i], float(scores[i])) for i in order)
        else:
            pairs = [
                (chunk_id, sum(map(operator.mul, stored, query)))
                for chunk_id, stored in self._vectors.items()
                if ids is None or chunk_id in ids
            ]
            pairs.sort(key=lambda item: (-item[1], self._order[item[0]]))
            ranked = iter(pairs)

        hits: list[tuple[Chunk, float]] = []
        for chunk_id, score in ranked:
            chunk = self._chunks[chunk_id]
            if predicate is not None and not predicate(chunk):
                continue
            hits.append((chunk, score))
            if len(hits) == limit:
                break

        return hits

    def size_bytes(self) -> int | None:
        return None

    def commit(self) -> None:
        # Documents changed since the last commit, as they were before (None: not there).
        self._undo: dict[str, tuple[ChunkResult, list[Any] | None] | None] = {}
        self._old_meta = None

    def rollback(self) -> None:
        for name, before in self._undo.items():
            self._delete(name)
            if before is not None:
                self._insert(*before)
        if self._old_meta is not None:
            self._meta = self._old_meta
        self.commit()

    def _remember(self, document: str) -> None:
        if document in self._undo:
            return
        result = self._results.get(document)
        if result is None:
            self._undo[document] = None
            return
        vectors = [self._vectors[c.id] for c in result.chunks if c.id in self._vectors]
        self._undo[document] = (result, vectors or None)

    def close(self) -> None:
        pass

    def __repr__(self) -> str:
        return f"MemoryStore({len(self._results)} documents)"
