"""The index: documents from sources, chunked, stored and searchable."""

from __future__ import annotations

import asyncio
import dataclasses
import math
import os
import threading
import time
import warnings
from array import array
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from .chunking import Chunker, ChunkResult, MarkdownChunker
from .context import Context, Message, search_context
from .embeddings import Embedder, EmbeddingError, Vector
from .filters import Filter, FilterSpec
from .models import (
    Chunk,
    Document,
    IndexInfo,
    RefreshReport,
    SearchResult,
    Section,
    SkippedDocument,
    Step,
)
from .rerankers import Reranker
from .search import SEARCH_MODES, Fusion, Query, SearchMode, normalize_phrase
from .sources import FileSource, FolderSource, Source, TextSource, with_frontmatter
from .stores import ChunkPredicate, MemoryStore, Store
from .tokens import TokenCounter, estimate_tokens
from .tools import RetrievalSession

SourceLike = Source | str | os.PathLike[str]
Hook = Callable[[Step], None]

_INDEX_KEY = "index"
_EMBED_AT_ONCE = 256  # texts per embedder call; finished calls survive a failed refresh
# The ways hybrid search can combine both searches, each with its default keyword weight.
FUSIONS: dict[Fusion, float] = {"score": 0.3, "rrf": 1.0}
_RRF_K = 60  # the usual constant: a higher one makes the first ranks count less


class Index:
    """Markdown documents from one or more sources, ready to search.

    Sources can be ``Source`` objects or paths: a folder path becomes a
    ``FolderSource``, a file path a ``FileSource``. With several folder paths, each
    folder's name becomes its documents' prefix.

    The index refreshes itself on first use. Call ``refresh()`` after files change.
    Chunking settings are ignored when a custom ``chunker`` is given.

    With an ``embedder``, search is hybrid by default: vector similarity plus
    ``keyword_weight`` (default 0.3) times a normalized keyword score, so exact words
    and codes still count while search by meaning leads. 0 means vector only.
    ``fusion="rrf"`` combines the two result lists by rank instead (reciprocal rank
    fusion), which ranked worse on our test sets.
    Changing the embedder or chunking settings rebuilds the index on the next refresh.

    By default everything is kept in memory and rebuilt on each start. Pass
    ``index_path`` to keep the index, including vectors, in a SQLite file, so only
    changed documents are processed again.

    With a ``reranker``, each search first finds ``rerank_candidates`` (default 20)
    results, then the reranker reads the query with each of them and keeps the best
    ``limit`` in its order. Slower, and usually better ranked. Filters and quoted phrases
    apply before reranking.

    Register hooks with ``on_event`` to receive a ``Step`` for every search and tool
    call. Steps hold queries, arguments and text only with ``capture_content=True``.

    Args:
        sources: Folder or file paths, or ``Source`` objects. At least one.
        chunker: Your own chunker, instead of ``MarkdownChunker``.
        chunk_size: Maximum tokens per chunk.
        chunk_overlap: Tokens that may be repeated when a section is split. Only whole
            blocks that fit are repeated.
        include_headings: Start every chunk with its heading path.
        count_tokens: Counts tokens for chunk sizes and for the budgets of ``context()``
            and the tools; those also use it with your own ``chunker``.
        index_path: SQLite file to keep the index in. Its folder must exist.
        store: Your own store, instead of ``index_path``.
        embedder: Turns text into vectors, for vector and hybrid search.
        search_mode: ``"keyword"``, ``"vector"`` or ``"hybrid"``. By default hybrid with
            an embedder, otherwise keyword.
        fusion: How hybrid search combines both searches: ``"score"``, weighted score
            fusion (recommended), or ``"rrf"``, reciprocal rank fusion.
        keyword_weight: Weight of keyword matches in hybrid search. Defaults to 0.3 with
            ``fusion="score"`` and to 1, equal weights, with ``"rrf"``.
        top_k: Results per search when no ``limit`` is given.
        reranker: Reorders the best results of each search.
        rerank_candidates: How many results the reranker reads.
        capture_content: Include queries, tool arguments and text in steps. They are user
            content, so this is off by default.
    """

    def __init__(
        self,
        *sources: SourceLike,
        chunker: Chunker | None = None,
        chunk_size: int = 500,
        chunk_overlap: int = 50,
        include_headings: bool = True,
        count_tokens: TokenCounter = estimate_tokens,
        index_path: str | os.PathLike[str] | None = None,
        store: Store | None = None,
        embedder: Embedder | None = None,
        search_mode: SearchMode | None = None,
        fusion: Fusion = "score",
        keyword_weight: float | None = None,
        top_k: int = 5,
        reranker: Reranker | None = None,
        rerank_candidates: int = 20,
        capture_content: bool = False,
    ) -> None:
        if not sources:
            raise ValueError("Index needs at least one source")
        if top_k < 1:
            raise ValueError("top_k must be at least 1")
        if fusion not in FUSIONS:
            raise ValueError(f"fusion must be one of {', '.join(FUSIONS)}, not {fusion!r}")
        if keyword_weight is None:
            keyword_weight = FUSIONS[fusion]
        if not 0 <= keyword_weight < math.inf:  # also refuses NaN
            raise ValueError("keyword_weight must be at least 0, and finite")
        if rerank_candidates < 1:
            raise ValueError("rerank_candidates must be at least 1")
        if index_path is not None and store is not None:
            raise ValueError("Pass either index_path or store, not both")

        self.sources: tuple[Source, ...] = _resolve_sources(sources)
        self.chunker: Chunker = chunker or MarkdownChunker(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            include_headings=include_headings,
            count_tokens=count_tokens,
        )
        if index_path is not None:
            from .sqlite_store import SQLiteStore

            store = SQLiteStore(index_path)

        self.store: Store = store if store is not None else MemoryStore()
        self.fusion = fusion
        self.keyword_weight = keyword_weight
        self.embedder = embedder
        self.search_mode = _check_mode(search_mode, embedder) or (
            "hybrid" if embedder else "keyword"
        )
        self.top_k = top_k
        self.reranker = reranker
        self.rerank_candidates = rerank_candidates
        self.count_tokens = count_tokens
        self.capture_content = capture_content
        self._hooks: list[Hook] = []
        self._lock = threading.RLock()  # guards the store
        self._refresh_lock = threading.RLock()  # one refresh at a time; searches go on
        self._embedded: dict[tuple[str, str], array[float]] = {}  # left over from a failed refresh
        self._refreshed = False
        self._skipped: tuple[SkippedDocument, ...] = ()

    # Indexing

    def refresh(self) -> RefreshReport:
        """Load all sources and update changed, new and removed documents.

        If it fails, the index stays as it was. Searches continue during a refresh; a
        second refresh waits for the first.

        Raises:
            EmbeddingError: The embedder failed. An index file from an earlier run still
                answers searches, without the changes since then.
            ValueError: The sources have no documents any more, although the index has some,
                as when a drive is not mounted.
        """
        with self._refresh_lock:
            try:
                return self._refresh()
            except EmbeddingError:
                with self._lock:
                    if self.store.get_meta(_INDEX_KEY) == _fingerprint(self.chunker, self.embedder):
                        self._refreshed = True  # an index file, usable as it is
                raise

    def _refresh(self) -> RefreshReport:
        documents, skipped = self._load()
        fingerprint = _fingerprint(self.chunker, self.embedder)
        with self._lock:
            rebuild = self.store.get_meta(_INDEX_KEY) != fingerprint
            previous = self.store.document_hashes()

        if previous and not documents:
            raise ValueError(
                f"The sources have no documents, but the index has {len(previous)}. It stays as "
                "it is, because the folder may only be missing for now. If they were removed on "
                "purpose, create a new Index, and delete the index file if you use one."
            )

        known = {} if rebuild else previous
        stale = set(previous) - set(documents)

        added: list[str] = []
        changed: list[str] = []
        results: list[ChunkResult] = []
        unchanged = 0
        for name, document in documents.items():
            if known.get(name) == document.content_hash:
                unchanged += 1
                continue
            (changed if name in previous else added).append(name)
            result = self.chunker.chunk(document)
            _check_result(result)
            results.append(result)

        vectors = self._embed(results)
        if vectors:
            self._check_dimensions(vectors, known.keys() - stale - set(changed))

        with self._lock:
            try:
                if rebuild:
                    self.store.clear()
                else:
                    for name in stale:
                        self.store.remove(name)

                for result in results:
                    self.store.add(
                        result,
                        [vectors[c.text] for c in result.chunks] if vectors is not None else None,
                    )

                self.store.set_meta(_INDEX_KEY, fingerprint)
                self.store.commit()
            except BaseException:
                self.store.rollback()
                raise

            self._refreshed = True
            self._skipped = tuple(skipped)

        return RefreshReport(
            added=tuple(added),
            changed=tuple(changed),
            removed=tuple(sorted(stale)),
            unchanged=unchanged,
            skipped=tuple(skipped),
        )

    async def arefresh(self) -> RefreshReport:
        """``refresh()`` in a worker thread, for async code."""
        return await asyncio.to_thread(self.refresh)

    # Searching

    def search(
        self,
        query: str,
        *,
        limit: int | None = None,
        filters: Filter | FilterSpec | None = None,
        mode: SearchMode | None = None,
    ) -> list[SearchResult]:
        """Search in ``mode`` (default: the index's ``search_mode``).

        Quoted phrases must match exactly, in every mode. Filters apply before ranking.
        An empty query finds nothing.

        Args:
            query: The words or question to search for.
            limit: Number of results. Defaults to the index's ``top_k``.
            filters: Only search chunks that match, such as ``{"lang": "en"}``.
            mode: ``"keyword"``, ``"vector"`` or ``"hybrid"``.

        Raises:
            EmbeddingError: The embedder failed. There is no fallback to keywords here;
                only a session's ``search`` tool has one.
        """
        limit = self.top_k if limit is None else limit
        if limit < 1:
            raise ValueError("limit must be at least 1")

        mode = _check_mode(mode, self.embedder) or self.search_mode
        compiled = Filter.of(filters)
        parsed = Query.parse(query)
        self._ensure_refreshed()
        started, clock = time.time(), time.perf_counter()
        reranker = self.reranker
        fetch = max(limit, self.rerank_candidates) if reranker else limit
        if not query.strip():
            results = []
        elif mode == "keyword":
            results = self._keyword(parsed, fetch, compiled)
        elif mode == "vector":
            results = self._vector(parsed, fetch, compiled)
        else:
            results = self._hybrid(parsed, fetch, compiled)

        details: dict[str, object] = {"mode": mode, "limit": limit, "filtered": bool(compiled)}
        if mode == "hybrid":
            details["fusion"] = self.fusion

        if reranker:
            rerank_clock = time.perf_counter()
            details["reranked"] = len(results)
            results = _rerank(reranker, query, results, limit)
            details["rerank_seconds"] = round(time.perf_counter() - rerank_clock, 4)

        details["results"] = [r.chunk.id for r in results]
        details["scores"] = [round(r.score, 4) for r in results]
        if self.capture_content:
            details["query"] = query

        self.emit(Step("search", "search", started, time.perf_counter() - clock, details))
        return results

    async def asearch(
        self,
        query: str,
        *,
        limit: int | None = None,
        filters: Filter | FilterSpec | None = None,
        mode: SearchMode | None = None,
    ) -> list[SearchResult]:
        """``search()`` in a worker thread, for async code."""
        return await asyncio.to_thread(self.search, query, limit=limit, filters=filters, mode=mode)

    def _keyword(self, query: Query, limit: int, filters: Filter) -> list[SearchResult]:
        with self._lock:
            hits = self.store.keyword_search(query, limit, _allowed(query, filters))
        return [
            SearchResult(chunk=c, score=s, rank=i, mode="keyword", keyword_score=s)
            for i, (c, s) in enumerate(hits, start=1)
        ]

    def _vector(
        self, query: Query, limit: int, filters: Filter, vector: Vector | None = None
    ) -> list[SearchResult]:
        assert self.embedder is not None
        if vector is None:
            vector = self.embedder.embed_query(query.text)
        with self._lock:
            hits = self.store.vector_search(vector, limit, _allowed(query, filters))
        return [
            SearchResult(chunk=c, score=s, rank=i, mode="vector", vector_score=s)
            for i, (c, s) in enumerate(hits, start=1)
        ]

    def _hybrid(self, query: Query, limit: int, filters: Filter) -> list[SearchResult]:
        """Vector similarity plus a weighted, normalized keyword score.

        The keyword score is divided by ``keyword_score_scale``, the score of a chunk that
        contains every query word once, and capped at 1. A chunk matching all the rare
        words of the question gets close to the full ``keyword_weight``; one matching only
        common words gets little, so it cannot outrank a strong vector match. The best
        chunks of either search are compared by both scores, also when one search did not
        rank them among its best.

        With ``fusion="rrf"``, only the ranks in the two lists count, so a weak keyword
        match counts as much as a strong one. The lists then always have 50 chunks (more
        only for a larger ``limit``): longer lists would change the order at the top.
        """
        assert self.embedder is not None
        embedded = self.embedder.embed_query(query.text)
        candidates = max(limit if self.fusion == "rrf" else limit * 5, 50)
        with self._lock:  # once for all steps, so a refresh cannot come in between
            by_keyword = self._keyword(query, candidates, filters)
            by_vector = self._vector(query, candidates, filters, embedded)

            chunks = {r.chunk.id: r.chunk for r in [*by_vector, *by_keyword]}
            keyword = {r.chunk.id: r.score for r in by_keyword}
            vector = {r.chunk.id: r.score for r in by_vector}

            no_keyword = chunks.keys() - keyword.keys()
            no_vector = chunks.keys() - vector.keys()
            if no_keyword:
                hits = self.store.keyword_search(query, len(no_keyword), ids=no_keyword)
                keyword.update((c.id, score) for c, score in hits)

            if no_vector:
                hits = self.store.vector_search(embedded, len(no_vector), ids=no_vector)
                vector.update((c.id, score) for c, score in hits)

            scale = self.store.keyword_score_scale(query) or 1.0

        def combined(chunk_id: str) -> float:
            keyword_part = min(keyword.get(chunk_id, 0.0) / scale, 1.0)
            return vector.get(chunk_id, 0.0) + self.keyword_weight * keyword_part

        if self.fusion == "rrf":
            scores = dict.fromkeys(chunks, 0.0)
            for weight, ranked in ((1.0, by_vector), (self.keyword_weight, by_keyword)):
                for r in ranked:
                    scores[r.chunk.id] += weight / (_RRF_K + r.rank)
        else:
            scores = {chunk_id: combined(chunk_id) for chunk_id in chunks}

        # Ties keep the order of ``chunks``: vector order first, then keyword order.
        ids = sorted(chunks, key=lambda i: -scores[i])
        return [
            SearchResult(
                chunk=chunks[chunk_id],
                score=scores[chunk_id],
                rank=rank,
                mode="hybrid",
                keyword_score=keyword.get(chunk_id),
                vector_score=vector.get(chunk_id),
            )
            for rank, chunk_id in enumerate(ids[:limit], start=1)
        ]

    def _embed(self, results: list[ChunkResult]) -> dict[str, Sequence[float]] | None:
        """The vectors of the chunks of changed documents, by text.

        Texts that are already in the index keep their vectors. The others are embedded in
        batches across documents.
        """
        if self.embedder is None:
            return None

        texts = [c.text for r in results for c in r.chunks]
        limit = self.embedder.max_input_tokens
        if limit:
            too_long = sum(1 for r in results for c in r.chunks if c.token_count > limit)
            if too_long:
                warnings.warn(
                    f"{too_long} chunks are longer than the embedder reads ({limit} tokens) "
                    "and will be cut off. Use a smaller chunk_size.",
                    stacklevel=3,
                )

        # Finished vectors are kept until all are done, so a refresh retried after an
        # error does not pay for them again.
        model = self.embedder.identifier
        with self._lock:
            same_model = _same_embedder(self.store.get_meta(_INDEX_KEY), self.embedder)
            known = self.store.vectors(set(texts)) if texts and same_model else {}

        missing = [
            t for t in dict.fromkeys(texts) if t not in known and (model, t) not in self._embedded
        ]
        for start in range(0, len(missing), _EMBED_AT_ONCE):
            batch = missing[start : start + _EMBED_AT_ONCE]
            embedded = self.embedder.embed_documents(batch)
            if len(embedded) != len(batch):
                raise ValueError(
                    f"Embedder returned {len(embedded)} vectors for {len(batch)} texts"
                )

            # Compact arrays: Python lists would need 8 times the memory.
            self._embedded.update(
                ((model, t), array("f", v)) for t, v in zip(batch, embedded, strict=True)
            )

        vectors = {t: known[t] if t in known else self._embedded[model, t] for t in texts}
        self._embedded = {}
        return vectors

    def _check_dimensions(self, vectors: dict[str, Sequence[float]], kept: Iterable[str]) -> None:
        """Vectors of different lengths cannot be compared, so never store them together."""
        with self._lock:
            texts = next(
                (
                    {c.text for c in r.chunks}
                    for n in kept
                    for r in self.store.results(n)
                    if r.chunks
                ),
                set(),
            )
            stored = self.store.vectors(texts) if texts else {}

        sizes = sorted({len(v) for v in [*vectors.values(), *stored.values()]})
        if len(sizes) > 1:
            raise EmbeddingError(
                f"The embedder returned vectors of different lengths ({', '.join(map(str, sizes))} "
                "dimensions, with those in the index). Does the server use another model under "
                "the same name? Delete the index file, or create a new Index."
            )

    def context(
        self,
        question: str,
        *,
        history: Sequence[Message] = (),
        history_limit: int = 1,
        limit: int | None = None,
        max_tokens: int = 3000,
        min_score: float | None = None,
        filters: Filter | FilterSpec | None = None,
        mode: SearchMode | None = None,
    ) -> Context:
        """Search and format the top results for your prompt, with their sources.

        For a single model call without tools. ``history`` holds earlier messages
        (strings, or dicts with ``role`` and ``content``); the last
        ``history_limit`` user messages are added to the search query, so
        follow-ups like "and for sensors?" find the right sections. The question is
        then also searched alone, in case it is about something new, and each section
        keeps its higher score. Results are added in rank order while they fit
        ``max_tokens``. ``min_score`` drops weak results; it is off by default because
        scores do not compare across queries.

        Args:
            question: The user's question. Quoted phrases must match, as in ``search()``; if
                nothing does, it searches again without the quotes.
            history: Earlier messages, without the current question.
            history_limit: How many earlier user messages to add to the search query; 0
                searches for the question alone.
            limit: Number of results. Defaults to the index's ``top_k``.
            max_tokens: Token budget for the instruction and the sections together.
            min_score: Drop results that score lower.
            filters: Only search chunks that match.
            mode: ``"keyword"``, ``"vector"`` or ``"hybrid"``.

        Raises:
            EmbeddingError: The embedder failed.
        """
        context, step = search_context(
            self,
            question,
            history=history,
            history_limit=history_limit,
            limit=limit,
            max_tokens=max_tokens,
            min_score=min_score,
            filters=filters,
            mode=mode,
        )
        self.emit(step)
        return context

    async def acontext(self, question: str, **kwargs: Any) -> Context:
        """``context()`` in a worker thread, for async code. Takes the same arguments."""
        return await asyncio.to_thread(self.context, question, **kwargs)

    def session(
        self,
        *,
        filters: Filter | FilterSpec | None = None,
        model_filters: Mapping[str, Sequence[str] | None] | None = None,
        max_searches: int = 5,
        max_results: int = 10,
        timeout: float | None = None,
        outline_tool: bool = True,
        max_read_tokens: int = 2000,
        min_score: float | None = None,
    ) -> RetrievalSession:
        """Start a session for one question in your own model loop.

        ``filters`` are set by your application and cannot be changed by the model.
        ``model_filters`` lists metadata fields the model may filter on, each with its
        allowed values or ``None`` for any value. The model can only narrow results.

        Args:
            filters: What this user may see. Applies to every tool; the model never sees it.
            model_filters: Fields the ``search`` tool accepts. Write allowed values as
                strings; ``"2"`` also matches the number 2 and ``"true"`` the boolean.
            max_searches: Searches per question. Further ones tell the model to answer.
            max_results: Highest ``limit`` the model may ask for.
            timeout: Seconds for the whole question. Later tool calls tell the model to
                answer; a call that is already running is not interrupted.
            outline_tool: Whether to offer the ``outline`` tool.
            max_read_tokens: How much text ``read`` and ``outline`` return at once.
            min_score: Drop results that score lower, in the ``search`` tool and in
                ``session.context()``. Meant for a reranker whose scores mean the same for
                every question; the search's own scores do not.
        """
        return RetrievalSession(
            self,
            filters=filters,
            model_filters=model_filters,
            max_searches=max_searches,
            max_results=max_results,
            timeout=timeout,
            outline_tool=outline_tool,
            max_read_tokens=max_read_tokens,
            min_score=min_score,
        )

    # Hooks

    def on_event(self, hook: Hook) -> Hook:
        """Call ``hook`` with a ``Step`` for every search and tool call. Usable as a decorator."""
        self._hooks.append(hook)
        return hook

    def emit(self, step: Step) -> None:
        """Pass ``step`` to every hook. A hook that raises only causes a warning."""
        for hook in list(self._hooks):
            try:
                hook(step)
            except Exception as exc:  # a broken hook must not break a search
                warnings.warn(f"headingway hook {hook!r} failed: {exc!r}", stacklevel=2)

    # Inspection

    def document(self, name: str) -> Document | None:
        """The document with this name, with its text and metadata, or ``None``."""
        return next((r.document for r in self._results(name)), None)

    def chunks(self, document: str | None = None) -> list[Chunk]:
        """All chunks, or those of one document, in document order."""
        return [c for r in self._results(document) for c in r.chunks]

    def sections(self, document: str | None = None) -> list[Section]:
        """All sections (the heading tree), or those of one document, in document order."""
        return [s for r in self._results(document) for s in r.sections]

    def _results(self, document: str | None = None) -> list[ChunkResult]:
        """Documents with their sections and chunks, all from the same refresh."""
        self._ensure_refreshed()
        with self._lock:
            return self.store.results(document)

    def info(self, *, max_values: int = 20) -> IndexInfo:
        """Counts, store details and the metadata fields with their most common values."""
        self._ensure_refreshed()
        with self._lock:
            results = self.store.results()
            size = self.store.size_bytes()

        chunks = [c for r in results for c in r.chunks]
        values: dict[str, Counter[str]] = {}
        seen: set[str] = set()
        for chunk in chunks:
            if chunk.document in seen:
                continue
            seen.add(chunk.document)
            for key, value in chunk.metadata.items():
                items = value if isinstance(value, (list, tuple, set)) else [value]
                values.setdefault(key, Counter()).update(str(v) for v in items)

        return IndexInfo(
            documents=len(results),
            sections=sum(len(r.sections) for r in results),
            chunks=len(chunks),
            tokens=sum(c.token_count for c in chunks),
            store=self.store.name,
            embedder=self.embedder.identifier if self.embedder else None,
            size_bytes=size,
            metadata={k: dict(c.most_common(max_values)) for k, c in sorted(values.items())},
            skipped=self._skipped,
        )

    def close(self) -> None:
        """Release the store's resources, such as an open index file."""
        with self._lock:
            self.store.close()

    def __enter__(self) -> Index:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def _ensure_refreshed(self) -> None:
        if self._refreshed:
            return
        with self._refresh_lock:
            if self._refreshed:  # another thread may have done it meanwhile
                return
            try:
                self.refresh()
            except EmbeddingError as exc:
                if not self._refreshed:  # there is no earlier index to use
                    raise
                warnings.warn(
                    f"Refresh failed, using the index from the last run: {exc} "
                    "Call refresh() to try again.",
                    stacklevel=3,
                )

    def _load(self) -> tuple[dict[str, Document], list[SkippedDocument]]:
        documents: dict[str, Document] = {}
        skipped: list[SkippedDocument] = []
        for source in self.sources:
            built_in = isinstance(source, (FolderSource, FileSource, TextSource))
            for item in source.documents():
                if isinstance(item, SkippedDocument):
                    skipped.append(item)
                elif isinstance(item, Document):
                    if item.name in documents:
                        raise ValueError(
                            f"Two documents are named {item.name!r}. "
                            "Give the sources different prefixes."
                        )
                    documents[item.name] = item if built_in else with_frontmatter(item)
                else:
                    raise TypeError(
                        f"{source!r} yielded {type(item).__name__}, "
                        "expected Document or SkippedDocument"
                    )

        return documents, skipped

    def __repr__(self) -> str:
        return f"Index({', '.join(map(repr, self.sources))})"


def _allowed(query: Query, filters: Filter) -> ChunkPredicate | None:
    """What a result must pass: the filters, and every quoted phrase in its text."""
    if not query.phrases:
        return filters.matches_chunk if filters else None

    def allowed(chunk: Chunk) -> bool:
        text = normalize_phrase(chunk.text)
        return all(p in text for p in query.phrases) and filters.matches_chunk(chunk)

    return allowed


def _rerank(
    reranker: Reranker, query: str, results: list[SearchResult], limit: int
) -> list[SearchResult]:
    """Order the candidates by the reranker's scores and keep the best ``limit``.

    Ties keep the search's order. ``score`` becomes the reranker's score; the search's
    own scores stay in ``keyword_score`` and ``vector_score``.
    """
    if not results:
        return results

    scores = reranker.rerank(query, [r.chunk.text for r in results])
    if len(scores) != len(results):
        raise ValueError(f"Reranker returned {len(scores)} scores for {len(results)} texts")

    if any(math.isnan(s) for s in scores):
        raise ValueError("Reranker returned NaN as a score")

    order = sorted(range(len(results)), key=lambda i: -scores[i])[:limit]
    return [
        dataclasses.replace(results[i], score=scores[i], rank=rank, rerank_score=scores[i])
        for rank, i in enumerate(order, start=1)
    ]


def _resolve_sources(sources: Iterable[SourceLike]) -> tuple[Source, ...]:
    items = list(sources)
    folders = [s for s in items if isinstance(s, (str, os.PathLike)) and Path(s).is_dir()]
    resolved: list[Source] = []
    for item in items:
        if not isinstance(item, (str, os.PathLike)):
            if not isinstance(item, Source):
                raise TypeError(f"Not a source: {item!r}")
            resolved.append(item)
            continue

        path = Path(item)
        if path.is_dir():
            prefix = path.resolve().name if len(folders) > 1 else None
            resolved.append(FolderSource(path, prefix=prefix))
        elif path.is_file():
            resolved.append(FileSource([path]))
        else:
            raise FileNotFoundError(f"No such file or folder: {path}")

    return tuple(resolved)


def _fingerprint(chunker: Chunker, embedder: Embedder | None) -> str:
    """Identifies settings whose change requires rebuilding the index."""
    chunking = getattr(chunker, "fingerprint", None)
    if not isinstance(chunking, str):
        chunking = type(chunker).__qualname__
    return chunking + _embedder_part(embedder)


def _embedder_part(embedder: Embedder | None) -> str:
    return f"|embedder={embedder.identifier if embedder else None}"


def _same_embedder(fingerprint: object, embedder: Embedder) -> bool:
    """Whether an index with this fingerprint has vectors from ``embedder``."""
    return isinstance(fingerprint, str) and fingerprint.endswith(_embedder_part(embedder))


def _check_mode(mode: SearchMode | None, embedder: Embedder | None) -> SearchMode | None:
    if mode is None:
        return None
    if mode not in SEARCH_MODES:
        raise ValueError(f"search mode must be one of {', '.join(SEARCH_MODES)}, not {mode!r}")
    if mode != "keyword" and embedder is None:
        raise ValueError(f"{mode} search needs an embedder")
    return mode


def _check_result(result: ChunkResult) -> None:
    name = result.document.name
    for chunk in result.chunks:
        if chunk.document != name:
            raise ValueError(f"Chunker returned a chunk of {chunk.document!r} for {name!r}")
