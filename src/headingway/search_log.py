"""A log of searches, to find questions your docs answer badly."""

from __future__ import annotations

import json
import os
import threading
import warnings
from collections import Counter, deque
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .models import Step


@dataclass(frozen=True, slots=True)
class LoggedSearch:
    """One search: the query, how it was run, and the chunks and scores it returned.

    ``mode`` is the search mode, or ``"hybrid-rrf"`` for hybrid search with
    ``fusion="rrf"``, whose scores are on another scale.
    """

    query: str
    mode: str
    started_at: float
    results: tuple[str, ...]
    scores: tuple[float, ...]
    filtered: bool = False

    @property
    def top_score(self) -> float | None:
        """The best result's score, or ``None`` without results."""
        return self.scores[0] if self.scores else None


class SearchLog:
    """Collects every search an index runs, including the model's tool searches.

    Register it as a hook. Queries are user content, so the index must be created with
    ``capture_content=True``::

        log = SearchLog("searches.jsonl")
        index = Index("docs", embedder=embedder, capture_content=True)
        index.on_event(log)
        ...
        print(log.report())

    ``weakest()`` lists searches that found nothing or only weak matches, usually because
    the docs use different words than the people asking. Scores are compared only within
    one search mode, and only mean something relative to each other.

    A strong score does not mean the docs answer the question: a question about a CFO
    the docs never mention still matches the leadership section well. On the Kalvesta
    corpus, most unanswerable questions scored in the middle of the field. Whether an
    answer was found is only known after a model has read the results.

    With ``path``, each search is also appended to a JSON Lines file; ``SearchLog.load``
    reads it back. Only the last ``max_entries`` searches are kept in memory.
    """

    def __init__(self, path: str | os.PathLike[str] | None = None, *, max_entries: int = 10_000):
        if max_entries < 1:
            raise ValueError("max_entries must be at least 1")
        self.path = Path(path) if path is not None else None
        self._entries: deque[LoggedSearch] = deque(maxlen=max_entries)
        self._lock = threading.Lock()
        self._warned = False

    def __call__(self, step: Step) -> None:
        if step.kind != "search":
            return

        details = step.details
        if "query" not in details:
            if not self._warned:
                self._warned = True
                warnings.warn(
                    "SearchLog got a search without its query. "
                    "Create the index with capture_content=True.",
                    stacklevel=2,
                )
            return

        mode = str(details.get("mode", ""))
        if details.get("fusion") == "rrf":
            mode += "-rrf"

        self.add(
            LoggedSearch(
                query=str(details["query"]),
                mode=mode,
                started_at=step.started_at,
                results=tuple(details.get("results", ())),
                scores=tuple(float(s) for s in details.get("scores", ())),
                filtered=bool(details.get("filtered", False)),
            )
        )

    def add(self, entry: LoggedSearch) -> None:
        """Record a search, and append it to the file if there is one."""
        with self._lock:
            self._entries.append(entry)
            if self.path is not None:
                with self.path.open("a", encoding="utf-8") as file:
                    file.write(json.dumps(asdict(entry), ensure_ascii=False) + "\n")

    @property
    def entries(self) -> list[LoggedSearch]:
        """The recorded searches, oldest first."""
        with self._lock:
            return list(self._entries)

    def weakest(self, n: int = 10, *, mode: str | None = None) -> list[LoggedSearch]:
        """The ``n`` weakest searches: no results first, then the lowest top scores.

        Repeated queries count once, with their weakest run. If the log holds searches in
        several modes, pass ``mode``, because scores of different modes do not compare.
        """
        entries = self.entries
        modes = {e.mode for e in entries}
        if mode is None and len(modes) > 1:
            raise ValueError(
                f"The log has searches in several modes ({', '.join(sorted(modes))}); pass mode=..."
            )

        weakest: dict[str, LoggedSearch] = {}
        for entry in entries:
            if mode is not None and entry.mode != mode:
                continue
            key = query_key(entry.query)
            if key not in weakest or _weakness(entry) < _weakness(weakest[key]):
                weakest[key] = entry

        return sorted(weakest.values(), key=_weakness)[:n]

    def report(self, n: int = 10, *, mode: str | None = None) -> str:
        """The weakest searches and how often each query was asked, as text.

        With searches in several modes, each mode gets its own list of ``n``, because their
        scores do not compare. ``mode`` limits the report to one.
        """
        entries = self.entries
        if not entries:
            return "No searches logged."

        counts = Counter(query_key(e.query) for e in entries)
        summary = f"{len(entries)} searches, {len(counts)} different queries."
        modes = [mode] if mode is not None else sorted({e.mode for e in entries})
        lines = [f"{summary} Weakest:"] if len(modes) == 1 else [summary]
        for each in modes:
            if len(modes) > 1:
                lines.append(f"Weakest {each} searches:")
            for entry in self.weakest(n, mode=each):
                score = "no results" if entry.top_score is None else f"{entry.top_score:.3f}"
                asked = counts[query_key(entry.query)]
                top = entry.results[0] if entry.results else "-"
                times = f" ({asked}x)" if asked > 1 else ""
                lines.append(f"  {score:>10}  {entry.query!r}{times}  -> {top}")

        return "\n".join(lines)

    @classmethod
    def load(cls, path: str | os.PathLike[str], *, max_entries: int = 10_000) -> SearchLog:
        """Read a JSON Lines log written by a SearchLog. New searches append to it."""
        log = cls(path, max_entries=max_entries)
        with Path(path).open(encoding="utf-8") as file:
            log._entries.extend(_parse(file))
        return log

    def __len__(self) -> int:
        return len(self._entries)


def query_key(query: str) -> str:
    """The same for queries that differ only in case or spaces."""
    return " ".join(query.casefold().split())


def _weakness(entry: LoggedSearch) -> tuple[int, float]:
    return (0, 0.0) if entry.top_score is None else (1, entry.top_score)


def _check_entry(data: dict[str, Any]) -> None:
    results, scores = data["results"], data["scores"]
    if not (isinstance(data["query"], str) and isinstance(data["mode"], str)):
        raise TypeError("query and mode must be text")
    if not (isinstance(results, list) and all(isinstance(r, str) for r in results)):
        raise TypeError("results must be a list of texts")
    if not (isinstance(scores, list) and all(isinstance(s, (int, float)) for s in scores)):
        raise TypeError("scores must be a list of numbers")
    if scores and not results:
        raise ValueError("scores without results")
    if not isinstance(data["started_at"], (int, float)):
        raise TypeError("started_at must be a number")


def _parse(lines: Iterable[str]) -> Iterable[LoggedSearch]:
    for number, line in enumerate(lines, start=1):
        if not line.strip():
            continue

        try:
            data = json.loads(line)
            _check_entry(data)
            yield LoggedSearch(
                query=data["query"],
                mode=data["mode"],
                started_at=data["started_at"],
                results=tuple(data["results"]),
                scores=tuple(float(s) for s in data["scores"]),
                filtered=data.get("filtered", False),
            )
        except (ValueError, KeyError, TypeError, OverflowError) as exc:
            raise ValueError(f"Line {number} is not a logged search: {exc}") from exc
