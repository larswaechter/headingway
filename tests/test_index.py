import asyncio

import pytest

from marksift import Document, Index, MarkdownChunker, SkippedDocument, TextSource

CARDS = """---
tags: [Cards]
lang: en
---
# Cards

## Card settings

You can change your settings in the app.

## Limits

Error ERR_402 means the daily limit was reached.
"""

FAQ = """---
lang: de
---
# FAQ

Settings are under your profile.
"""


def make_index(**kwargs):
    return Index(TextSource({"cards.md": CARDS, "faq.md": FAQ}), **kwargs)


def ids(results):
    return [r.chunk.id for r in results]


def test_search_ranks_the_best_section_first():
    results = make_index().search("card settings")
    assert ids(results) == ["cards.md#card-settings:0", "faq.md#faq:0"]
    assert [r.rank for r in results] == [1, 2]
    assert results[0].score > results[1].score
    assert results[0].mode == "keyword"


def test_heading_path_makes_sections_findable():
    assert ids(make_index().search("limits"))[0] == "cards.md#limits:0"


def test_quoted_phrase_must_match_exactly():
    index = make_index()
    assert ids(index.search('"ERR_402"')) == ["cards.md#limits:0"]
    assert ids(index.search('"settings in the app"')) == ["cards.md#card-settings:0"]
    assert index.search('"settings under the app"') == []


def test_filters_apply_before_ranking():
    index = make_index()
    assert ids(index.search("settings", filters={"lang": "de"})) == ["faq.md#faq:0"]
    assert ids(index.search("settings", limit=1, filters={"tags": "cards"})) == [
        "cards.md#card-settings:0"
    ]
    assert index.search("settings", filters={"lang": "fr"}) == []


def test_limit_and_top_k():
    assert len(make_index(top_k=1).search("settings")) == 1
    assert len(make_index().search("settings", limit=1)) == 1
    with pytest.raises(ValueError):
        make_index().search("x", limit=0)


def test_no_matching_words():
    assert make_index().search("zebra") == []
    assert make_index().search("!!!") == []


def test_refresh_reports_changes():
    docs = {"a.md": "# A\n\nalpha\n", "b.md": "# B\n\nbeta\n"}

    class Mutable:
        def documents(self):
            return [Document(name, text) for name, text in docs.items()]

    index = Index(Mutable())
    first = index.refresh()
    assert first.added == ("a.md", "b.md") and first.unchanged == 0

    docs["a.md"] = "# A\n\nalpha changed\n"
    del docs["b.md"]
    docs["c.md"] = "# C\n\ngamma\n"
    second = index.refresh()
    assert second.added == ("c.md",)
    assert second.changed == ("a.md",)
    assert second.removed == ("b.md",)
    assert index.search("beta") == []
    assert ids(index.search("changed")) == ["a.md#a:0"]

    assert index.refresh().unchanged == 2


def test_changed_chunk_settings_rebuild_everything():
    index = make_index()
    index.refresh()
    index.chunker = MarkdownChunker(include_headings=False)
    report = index.refresh()
    assert set(report.changed) == {"cards.md", "faq.md"}
    assert index.chunks("faq.md")[0].text == "Settings are under your profile."


def test_skipped_documents_are_reported():
    class WithSkips:
        def documents(self):
            yield Document("a.md", "# A\n")
            yield SkippedDocument("b.md", "not valid UTF-8")

    index = Index(WithSkips())
    assert index.refresh().skipped == (SkippedDocument("b.md", "not valid UTF-8"),)
    assert index.info().skipped == (SkippedDocument("b.md", "not valid UTF-8"),)


def test_duplicate_names_across_sources_raise():
    index = Index(TextSource({"a.md": "x"}), TextSource({"a.md": "y"}))
    with pytest.raises(ValueError, match="prefixes"):
        index.refresh()


def test_paths_as_sources(tmp_path):
    for folder in ("handbook", "api"):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "readme.md").write_text(f"# {folder}\n\ntext\n")
    single = Index(tmp_path / "api")
    assert [c.document for c in single.chunks()] == ["readme.md"]
    both = Index(tmp_path / "handbook", tmp_path / "api")
    assert sorted(c.document for c in both.chunks()) == ["api/readme.md", "handbook/readme.md"]
    file_only = Index(tmp_path / "api" / "readme.md")
    assert [c.document for c in file_only.chunks()] == ["readme.md"]
    with pytest.raises(FileNotFoundError):
        Index(tmp_path / "missing")


def test_info():
    info = make_index().info()
    assert (info.documents, info.chunks, info.store, info.embedder) == (2, 3, "memory", None)
    assert info.sections == 6
    assert info.tokens > 0
    assert info.metadata == {"lang": {"en": 1, "de": 1}, "tags": {"Cards": 1}}


def test_chunks_and_sections_per_document():
    index = make_index()
    assert [s.id for s in index.sections("cards.md")] == [
        "cards.md",
        "cards.md#cards",
        "cards.md#card-settings",
        "cards.md#limits",
    ]
    assert len(index.chunks()) == 3
    assert index.chunks("missing.md") == []


def test_async_methods():
    index = make_index()

    async def run():
        await index.arefresh()
        return await index.asearch("limits")

    assert ids(asyncio.run(run()))[0] == "cards.md#limits:0"


def test_invalid_arguments():
    with pytest.raises(ValueError):
        Index()
    with pytest.raises(ValueError):
        make_index(top_k=0)
    with pytest.raises(TypeError):
        Index(42)
