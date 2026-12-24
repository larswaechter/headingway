import asyncio
import threading
import time

import pytest
from helpers import DictSource

from headingway import (
    Document,
    EmbeddingError,
    Index,
    MarkdownChunker,
    SkippedDocument,
    TextSource,
)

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


class FlakyEmbedder:
    """Returns a zero vector for texts with "broken", which cannot be stored."""

    identifier = "flaky"
    max_input_tokens = None

    def __init__(self, delay=0.0):
        self.delay = delay
        self.embedded = 0

    def embed_documents(self, texts):
        time.sleep(self.delay)
        self.embedded += len(texts)
        return [[0.0, 0.0] if "broken" in t else [1.0, 0.5] for t in texts]

    def embed_query(self, text):
        return [1.0, 0.5]


@pytest.mark.parametrize("stored", ["memory", "sqlite"])
def test_failed_refresh_leaves_the_index_unchanged(tmp_path, stored):
    source = DictSource(
        {"a.md": "# A\n\nold apple\n", "b.md": "# B\n\nold banana\n", "c.md": "# C\n\ncherry\n"}
    )
    index_path = tmp_path / "docs.sqlite" if stored == "sqlite" else None
    index = Index(source, embedder=FlakyEmbedder(), index_path=index_path)
    index.refresh()
    before = index.chunks(), [ids(index.search(q)) for q in ("apple", "banana", "cherry")]

    source.docs = {"a.md": "# A\n\nnew apple\n", "b.md": "# B\n\nbroken banana\n", "d.md": "# D\n"}
    for _ in range(2):  # the second attempt must not think the documents are up to date
        with pytest.raises(EmbeddingError):
            index.refresh()
        assert index.chunks() == before[0]
        assert [ids(index.search(q)) for q in ("apple", "banana", "cherry")] == before[1]

    source.docs["b.md"] = "# B\n\nnew banana\n"
    report = index.refresh()
    assert (report.added, report.changed, report.removed) == (
        ("d.md",),
        ("a.md", "b.md"),
        ("c.md",),
    )
    assert "new banana" in index.search("banana", limit=1, mode="keyword")[0].chunk.text


def test_simultaneous_first_searches_load_the_index_once():
    embedder = FlakyEmbedder(delay=0.05)
    index = Index(
        DictSource({"a.md": "# A\n\napple\n", "b.md": "# B\n\nbanana\n"}), embedder=embedder
    )
    found = []
    threads = [
        threading.Thread(target=lambda: found.append(len(index.search("apple")))) for _ in range(8)
    ]
    for thread in threads:
        thread.start()

    for thread in threads:
        thread.join()

    assert found == [2] * 8
    assert embedder.embedded == 2


def test_simultaneous_refreshes_run_one_after_the_other():
    embedder = FlakyEmbedder(delay=0.05)
    index = Index(DictSource({"a.md": "# A\n\napple\n"}), embedder=embedder)
    reports = []
    threads = [threading.Thread(target=lambda: reports.append(index.refresh())) for _ in range(4)]
    for thread in threads:
        thread.start()

    for thread in threads:
        thread.join()

    assert sorted(len(r.added) for r in reports) == [0, 0, 0, 1]
    assert embedder.embedded == 1


def test_a_retried_refresh_embeds_only_what_is_missing():
    class Fails(FlakyEmbedder):
        down = True

        def embed_documents(self, texts):
            if self.embedded and self.down:
                raise EmbeddingError("server went away")
            return super().embed_documents(texts)

    embedder = Fails()
    index = Index(
        DictSource({f"d{n}.md": f"# D{n}\n\ntext {n}\n" for n in range(300)}), embedder=embedder
    )
    with pytest.raises(EmbeddingError):
        index.refresh()

    done = embedder.embedded
    assert 0 < done < 300
    embedder.down = False
    index.refresh()
    assert embedder.embedded == 300
    assert len(index.chunks()) == 300


def test_empty_query_finds_nothing_and_is_not_embedded():
    class Embedder(FlakyEmbedder):
        def embed_query(self, text):
            raise AssertionError("must not be called")

    index = Index(DictSource({"a.md": "# A\n\napple\n"}), embedder=Embedder())
    assert index.search("  ") == []


@pytest.mark.parametrize("stored", ["memory", "sqlite"])
def test_half_an_emoji_does_not_stop_the_index(tmp_path, stored):
    path = tmp_path / "i.sqlite" if stored == "sqlite" else None
    broken = Document("a.md", "# A \ud83d\n\napple \ud83c\udf4e\n", {"title": "x \ud83d"})
    index = Index(TextSource([broken, Document("b.md", "# B\n")]), index_path=path)
    assert index.refresh().added == ("a.md", "b.md")
    assert index.search("apple")[0].chunk.text == "A \ufffd\n\napple \U0001f34e"


def test_chunk_heading_body_and_lines():
    index = Index(TextSource({"a.md": "Intro.\n\n# Cards\n\n## Limits\n\nOne.\nTwo.\n"}))
    shown = [(c.heading, c.body, c.lines) for c in index.chunks()]
    assert shown == [("a.md", "Intro.", "1"), ("Cards > Limits", "One.\nTwo.", "7-8")]


@pytest.mark.parametrize("stored", ["memory", "sqlite"])
def test_unchanged_text_is_not_embedded_again(tmp_path, stored):
    page = "# A\n\napple\n\n## B\n\nbanana\n\n## C\n\ncherry\n"
    source = DictSource({"a.md": page})
    path = tmp_path / "docs.sqlite" if stored == "sqlite" else None
    embedder = FlakyEmbedder()
    index = Index(source, embedder=embedder, index_path=path)
    index.refresh()
    assert embedder.embedded == 3

    page = page.replace("banana", "blueberry")
    source.docs = {"a.md": page}
    index.refresh()
    assert embedder.embedded == 4

    source.docs = {"renamed.md": "---\nlang: en\n---\n" + page}
    index.refresh()
    assert embedder.embedded == 4
    assert index.search("blueberry", limit=1)[0].chunk.id == "renamed.md#b:0"

    index.chunker = MarkdownChunker(chunk_size=400)
    assert index.refresh().changed == ("renamed.md",)
    assert embedder.embedded == 4

    embedder.identifier = "another model"
    index.refresh()
    assert embedder.embedded == 7


def test_sources_without_documents_do_not_empty_the_index(tmp_path):
    (tmp_path / "a.md").write_text("# A\n\napple\n")
    index = Index(tmp_path)
    assert index.search("apple")

    (tmp_path / "a.md").unlink()
    with pytest.raises(ValueError, match="no documents, but the index has 1"):
        index.refresh()
    assert index.search("apple")


def test_an_empty_folder_can_be_indexed(tmp_path):
    index = Index(tmp_path)
    assert index.search("apple") == []

    (tmp_path / "a.md").write_text("# A\n\napple\n")
    index.refresh()
    assert index.search("apple")
