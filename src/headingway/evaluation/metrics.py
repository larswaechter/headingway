"""Retrieval metrics scored by evidence text, so systems that chunk differently compare fairly."""

from __future__ import annotations

import os
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml

from ..filters import Filter
from ..models import SearchResult
from ..search import SearchMode

if TYPE_CHECKING:
    from ..index import Index

_MARKUP = re.compile(r"[*`]")
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")  # [text](target) -> text


@dataclass(frozen=True, slots=True)
class RetrievalCase:
    """A question and the evidence text a good search result must contain.

    Several evidence pieces mean the answer needs all of them, as in questions across
    files. A case without evidence (an unanswerable question) is left out of retrieval
    metrics. ``labels`` group results in reports, for example ``{"wording": "exact"}``.
    """

    question: str
    evidence: tuple[str, ...] = ()
    id: str = ""
    filters: dict[str, Any] | None = field(default=None, hash=False)
    labels: dict[str, Any] = field(default_factory=dict, hash=False)

    def __post_init__(self) -> None:
        if isinstance(self.evidence, str):
            object.__setattr__(self, "evidence", (self.evidence,))
        else:
            object.__setattr__(self, "evidence", tuple(self.evidence))
        if not all(_normalize(e) for e in self.evidence):
            raise ValueError(f"Empty evidence for {self.question!r}, which any text would contain")
        if not self.question.strip():
            raise ValueError("A case needs a question")


@dataclass(frozen=True, slots=True)
class CaseResult:
    case: RetrievalCase
    found: tuple[bool, ...]  # per evidence piece, within the top k
    rank: int | None  # rank of the first result containing any evidence
    results: tuple[SearchResult, ...] = field(repr=False)

    @property
    def evidence_recall(self) -> float:
        """Share of the evidence pieces found in the top k."""
        return sum(self.found) / len(self.found) if self.found else 0.0

    @property
    def complete(self) -> bool:
        """Whether all evidence was found in the top k."""
        return bool(self.found) and all(self.found)

    @property
    def reciprocal_rank(self) -> float:
        """1 / rank of the first result with evidence, or 0 if none has any."""
        return 1 / self.rank if self.rank else 0.0


@dataclass(frozen=True, slots=True)
class RetrievalReport:
    """Results over many cases. Cases without evidence are counted but not scored."""

    k: int
    results: tuple[CaseResult, ...]

    @property
    def scored(self) -> tuple[CaseResult, ...]:
        """Results of the cases with evidence; the metrics use only these."""
        return tuple(r for r in self.results if r.case.evidence)

    @property
    def recall_at_k(self) -> float:
        """Share of evidence pieces found in the top k, averaged over cases."""
        return _mean(r.evidence_recall for r in self.scored)

    @property
    def hit_rate(self) -> float:
        """Share of cases where all evidence was found in the top k."""
        return _mean(float(r.complete) for r in self.scored)

    @property
    def mrr(self) -> float:
        """Mean reciprocal rank of the first result containing evidence."""
        return _mean(r.reciprocal_rank for r in self.scored)

    def by(self, label: str) -> dict[Any, RetrievalReport]:
        """Split the report by a case label, in order of first appearance."""
        groups: dict[Any, list[CaseResult]] = {}
        for result in self.results:
            groups.setdefault(result.case.labels.get(label), []).append(result)
        return {key: RetrievalReport(self.k, tuple(items)) for key, items in groups.items()}

    def failures(self) -> tuple[CaseResult, ...]:
        """Scored cases where some evidence was not found in the top k."""
        return tuple(r for r in self.scored if not r.complete)

    def summary(self, *labels: str) -> str:
        """A plain-text table, overall and split by each given label."""
        rows = [("all", "", self)]
        for label in labels:
            rows += [
                (label, str(key), report)
                for key, report in self.by(label).items()
                if key is not None and report.scored
            ]

        width = max(len(f"{a} {b}".strip()) for a, b, _ in rows)
        lines = [
            f"{'':<{width}}  {'cases':>5}  {'recall@' + str(self.k):>9}  {'hits':>5}  {'MRR':>5}"
        ]
        for a, b, report in rows:
            name = f"{a} {b}".strip() if b else a
            lines.append(
                f"{name:<{width}}  {len(report.scored):>5}  {report.recall_at_k:>9.2f}"
                f"  {report.hit_rate:>5.2f}  {report.mrr:>5.2f}"
            )

        return "\n".join(lines)


def contains_evidence(text: str, evidence: str) -> bool:
    """Whether text contains the evidence, ignoring case, whitespace, ``*``, backticks
    and link targets, so evidence quoted from rendered text matches the markdown."""
    return _normalize(evidence) in _normalize(text)


def evaluate_retrieval(
    index: Index, cases: Iterable[RetrievalCase], *, k: int = 5, mode: SearchMode | None = None
) -> RetrievalReport:
    """Search each question and check whether the top k results contain its evidence.

    ``mode`` overrides the index's search mode (keyword, vector or hybrid).
    """
    if k < 1:
        raise ValueError("k must be at least 1")

    outcomes = []
    for case in cases:
        results = tuple(index.search(case.question, limit=k, filters=case.filters, mode=mode))
        texts = [r.chunk.text for r in results]
        found = tuple(any(contains_evidence(t, e) for t in texts) for e in case.evidence)
        rank = next(
            (
                r.rank
                for r, t in zip(results, texts, strict=True)
                if any(contains_evidence(t, e) for e in case.evidence)
            ),
            None,
        )
        outcomes.append(CaseResult(case, found, rank, results))

    return RetrievalReport(k, tuple(outcomes))


def _unfindable(index: Index, cases: Iterable[RetrievalCase]) -> list[tuple[RetrievalCase, str]]:
    """Evidence no search can find, because no chunk the case's filters allow contains it."""
    chunks = [(chunk, _normalize(chunk.text)) for chunk in index.chunks()]
    found = []
    for case in cases:
        allowed = Filter.of(case.filters)
        for evidence in case.evidence:
            wanted = _normalize(evidence)
            if not any(wanted in text and allowed.matches_chunk(c) for c, text in chunks):
                found.append((case, evidence))

    return found


def load_cases(path: str | os.PathLike[str]) -> list[RetrievalCase]:
    """Load cases from a YAML or JSON file: a list of mappings with ``question``,
    ``evidence`` (text or list), and optional ``id``, ``filters`` and ``labels``."""
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ValueError(f"{path}: not valid YAML or JSON: {exc}") from exc

    if not isinstance(data, list):
        raise ValueError(f"{path}: expected a list of cases")

    cases = []
    for i, item in enumerate(data, start=1):
        if not isinstance(item, Mapping) or _is_empty(item.get("question")):
            raise ValueError(f"{path}: case {i} needs a 'question'")

        unknown = set(item) - {"question", "evidence", "id", "filters", "labels"}
        if unknown:
            raise ValueError(f"{path}: case {i} has unknown keys {sorted(unknown, key=str)}")

        labels = item.get("labels") or {}
        if not isinstance(labels, Mapping) or any(
            isinstance(value, (list, dict)) for value in labels.values()
        ):
            raise ValueError(f"{path}: case {i}: labels must be names with one value each")

        evidence = item.get("evidence")
        if evidence is None or evidence == "":
            evidence = []
        elif not isinstance(evidence, list):
            evidence = [evidence]

        cases.append(
            RetrievalCase(
                question=str(item["question"]),
                # YAML reads 2017 as a number, and an empty list item as None.
                evidence=tuple("" if e is None else str(e) for e in evidence),
                id=str(item.get("id", i)),
                filters=item.get("filters"),
                labels=dict(labels),
            )
        )

    return cases


def _is_empty(value: object) -> bool:
    return value is None or not str(value).strip()


def _normalize(text: str) -> str:
    return " ".join(_MARKUP.sub("", _LINK.sub(r"\1", text)).casefold().split())


def _mean(values: Iterable[float]) -> float:
    items = list(values)
    return sum(items) / len(items) if items else 0.0
