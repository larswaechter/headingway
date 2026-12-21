import sys

import pytest

from marksift import Index, Reranker, SentenceTransformerReranker, TextSource

DOCS = {
    "a.md": "# Settings\n\nChange settings in the app.\n",
    "b.md": "# Warranty\n\nThe settings page shows the warranty of 30 months.\n",
    "c.md": "# Refunds\n\nRefund settings are under billing.\n",
    "internal.md": "---\naudience: internal\n---\n# Ops\n\nInternal settings for the warranty.\n",
}


class WordReranker:
    """Scores a text by how often it contains ``word``; records what it was asked."""

    identifier = "word-reranker"

    def __init__(self, word: str) -> None:
        self.word = word
        self.calls: list[tuple[str, list[str]]] = []

    def rerank(self, query, texts):
        self.calls.append((query, list(texts)))
        return [float(t.lower().count(self.word)) for t in texts]


def test_reranker_orders_the_candidates_and_keeps_the_limit():
    reranker = WordReranker("warranty")
    index = Index(TextSource(DOCS), reranker=reranker)
    results = index.search("settings", limit=2)
    assert [r.chunk.document for r in results] == ["b.md", "internal.md"]
    assert [r.rank for r in results] == [1, 2]
    assert results[0].rerank_score == results[0].score == 2.0  # heading and text
    assert results[0].keyword_score is not None  # the search's own score is kept
    query, texts = reranker.calls[0]
    assert query == "settings"
    assert len(texts) == 4  # every match is a candidate, not just the top 2


def test_rerank_candidates_caps_what_the_reranker_reads():
    reranker = WordReranker("warranty")
    index = Index(TextSource(DOCS), reranker=reranker, rerank_candidates=2)
    index.search("settings", limit=1)
    assert len(reranker.calls[0][1]) == 2


def test_filters_and_phrases_apply_before_reranking():
    reranker = WordReranker("warranty")
    index = Index(TextSource(DOCS), reranker=reranker)
    results = index.search("settings", filters={"audience": {"not": "internal"}})
    assert all(r.chunk.document != "internal.md" for r in results)
    assert all("Internal" not in t for t in reranker.calls[-1][1])
    results = index.search('"under billing"')
    assert [r.chunk.document for r in results] == ["c.md"]


def test_tools_and_context_use_the_reranked_order():
    index = Index(TextSource(DOCS), reranker=WordReranker("warranty"))
    session = index.session(filters={"audience": {"not": "internal"}})
    content = session.execute("search", {"query": "settings", "limit": 1}).content
    assert 'ref="b.md#warranty"' in content
    assert index.context("settings", limit=1).refs == ["b.md#warranty"]


def test_searches_report_reranking():
    index = Index(TextSource(DOCS), reranker=WordReranker("warranty"))
    steps = []
    index.on_event(steps.append)
    index.search("settings")
    assert steps[-1].details["reranked"] == 4
    assert steps[-1].details["rerank_seconds"] >= 0


def test_no_results_skip_the_reranker():
    reranker = WordReranker("warranty")
    assert Index(TextSource(DOCS), reranker=reranker).search("zebra") == []
    assert reranker.calls == []


def test_wrong_number_of_scores_is_an_error():
    class Broken:
        identifier = "broken"

        def rerank(self, query, texts):
            return [1.0]

    with pytest.raises(ValueError, match="1 scores for"):
        Index(TextSource(DOCS), reranker=Broken()).search("settings")


def test_rerank_candidates_must_be_positive():
    with pytest.raises(ValueError, match="rerank_candidates"):
        Index(TextSource(DOCS), rerank_candidates=0)


def test_protocol_and_missing_package(monkeypatch):
    assert isinstance(WordReranker("x"), Reranker)
    monkeypatch.setitem(sys.modules, "sentence_transformers", None)
    with pytest.raises(ImportError, match=r"marksift\[local\]"):
        SentenceTransformerReranker("BAAI/bge-reranker-v2-m3")
