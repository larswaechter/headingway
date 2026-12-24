import json
from types import SimpleNamespace

import pytest

from headingway import Index, LoggedSearch, SearchLog, TextSource

DOCS = {
    "warranty.md": "# Warranty\n\nThe hub has a warranty of 30 months.\n",
    "refunds.md": "# Refunds\n\nRefunds are paid within 9 days.\n",
}


def logged_index(log, **kwargs):
    index = Index(TextSource(DOCS), capture_content=True, **kwargs)
    index.on_event(log)
    return index


def test_logs_searches_and_finds_the_weakest():
    log = SearchLog()
    index = logged_index(log)
    index.search("warranty months")
    index.search("warranty")
    index.search("mascot")
    index.search("Mascot")
    assert len(log) == 4
    weakest = log.weakest()
    assert weakest[0].query == "mascot" and weakest[0].top_score is None
    assert [e.query for e in weakest] == ["mascot", "warranty", "warranty months"]
    report = log.report()
    assert "4 searches, 3 different queries" in report
    assert "no results  'mascot' (2x)" in report


def test_tool_searches_are_logged():
    log = SearchLog()
    session = logged_index(log).session()
    session.execute("search", {"query": "refunds"})
    assert log.entries[0].query == "refunds"
    assert log.entries[0].results[0].startswith("refunds.md")


def test_needs_captured_content():
    log = SearchLog()
    index = Index(TextSource(DOCS))
    index.on_event(log)
    with pytest.warns(UserWarning, match="capture_content=True"):
        index.search("warranty")
    index.search("refunds")  # warns only once
    assert len(log) == 0


def test_scores_of_different_modes_are_not_mixed():
    log = SearchLog()
    log.add(LoggedSearch("a", "keyword", 0.0, ("x",), (2.0,)))
    log.add(LoggedSearch("b", "hybrid", 0.0, ("x",), (0.4,)))
    with pytest.raises(ValueError, match="several modes"):
        log.weakest()
    assert [e.query for e in log.weakest(mode="hybrid")] == ["b"]


def test_searches_with_rrf_are_a_mode_of_their_own():
    log = SearchLog()
    embedder = SimpleNamespace(
        identifier="fake",
        max_input_tokens=None,
        embed_documents=lambda texts: [[1.0] for _ in texts],
        embed_query=lambda text: [1.0],
    )
    for fusion in ("score", "rrf"):
        source = TextSource({"a.md": "# A\n\nwarranty\n"})
        index = Index(source, embedder=embedder, fusion=fusion, capture_content=True)
        index.on_event(log)
        index.search("warranty")
        index.search("warranty", mode="keyword")

    assert [e.mode for e in log.entries] == ["hybrid", "keyword", "hybrid-rrf", "keyword"]
    assert "Weakest hybrid-rrf searches:" in log.report()


def test_file_round_trip(tmp_path):
    path = tmp_path / "searches.jsonl"
    log = SearchLog(path)
    logged_index(log).search("warranty")
    line = json.loads(path.read_text().splitlines()[0])
    assert line["query"] == "warranty" and line["mode"] == "keyword"

    loaded = SearchLog.load(path)
    assert loaded.entries == log.entries
    loaded.add(LoggedSearch("more", "keyword", 1.0, (), ()))
    assert len(path.read_text().splitlines()) == 2

    path.write_text("not json\n")
    with pytest.raises(ValueError, match="Line 1"):
        SearchLog.load(path)


def test_keeps_only_the_newest_entries():
    log = SearchLog(max_entries=2)
    for query in "abc":
        log.add(LoggedSearch(query, "keyword", 0.0, (), ()))
    assert [e.query for e in log.entries] == ["b", "c"]


def test_report_lists_each_mode_separately():
    # As after an embedder outage, when tool searches fall back to keywords.
    log = SearchLog()
    log.add(LoggedSearch("a", "hybrid", 0.0, ("a.md:0",), (0.9,)))
    log.add(LoggedSearch("b", "keyword", 0.0, ("b.md:0",), (7.0,)))
    lines = log.report().splitlines()
    assert lines[0] == "2 searches, 2 different queries."
    assert lines[1] == "Weakest hybrid searches:" and "'a'" in lines[2]
    assert lines[3] == "Weakest keyword searches:" and "'b'" in lines[4]
    assert "'a'" not in log.report(mode="keyword")
