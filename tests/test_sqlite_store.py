import random
import sqlite3
import tracemalloc
from datetime import date

import pytest
from helpers import DictSource, ToyEmbedder

from headingway import EmbeddingError, Index, SQLiteStore, TextSource, stores

DOCS = {
    "warranty.md": (
        "# Warranty\n\nThe warranty lasts 30 months.\n\n## Claims\n\nSend a photo.\n",
        {"lang": "en", "updated": date(2026, 3, 1)},
    ),
    "refunds.md": ("# Refunds\n\nRefund within 9 days.\n", {"lang": "en", "tags": ["billing"]}),
    "preise.md": ("# Preise\n\nDer price ist 19 Euro.\n", {"lang": "de"}),
}


def test_index_file_survives_restart(tmp_path):
    path = tmp_path / "docs.sqlite"
    source = DictSource(dict(DOCS))
    first = Index(source, index_path=path)
    expected = [(r.chunk.id, r.score) for r in first.search("warranty photo")]
    first.close()

    second = Index(source, index_path=path)
    report = second.refresh()
    assert report.unchanged == 3
    assert not report.added and not report.changed
    assert [(r.chunk.id, r.score) for r in second.search("warranty photo")] == expected
    assert second.chunks() == first.chunks()
    assert second.sections() == first.sections()
    assert second.document("refunds.md").metadata["tags"] == ["billing"]
    info = second.info()
    assert info.store == "sqlite" and info.size_bytes > 0
    second.close()


def test_only_changed_documents_are_embedded_again(tmp_path):
    path = tmp_path / "docs.sqlite"
    docs = dict(DOCS)
    embedder = ToyEmbedder()
    with Index(DictSource(docs), index_path=path, embedder=embedder) as index:
        index.refresh()

    assert len(embedder.embedded) == 4

    docs["refunds.md"] = ("# Refunds\n\nRefund within 5 days.\n", {})
    del docs["preise.md"]
    embedder = ToyEmbedder()
    with Index(DictSource(docs), index_path=path, embedder=embedder) as index:
        report = index.refresh()
        assert report.changed == ("refunds.md",)
        assert report.removed == ("preise.md",)
        assert len(embedder.embedded) == 1
        assert index.search("warranty", mode="vector")[0].chunk.document == "warranty.md"
        assert index.search("refund", mode="vector")[0].chunk.text.endswith("5 days.")


def test_filters_work_after_reload(tmp_path):
    path = tmp_path / "docs.sqlite"
    Index(DictSource(dict(DOCS)), index_path=path).refresh()
    index = Index(DictSource(dict(DOCS)), index_path=path)
    index.refresh()
    hits = index.search("price warranty refund", filters={"updated": {"after": "2026-01-01"}})
    assert {r.chunk.document for r in hits} == {"warranty.md"}


def test_changing_settings_rebuilds_the_file(tmp_path):
    path = tmp_path / "docs.sqlite"
    Index(DictSource(dict(DOCS)), index_path=path).refresh()
    index = Index(DictSource(dict(DOCS)), index_path=path, embedder=ToyEmbedder())
    report = index.refresh()
    assert len(report.changed) == 3
    assert index.search("warranty", mode="vector")


def test_failed_refresh_leaves_the_file_unchanged(tmp_path):
    path = tmp_path / "docs.sqlite"
    docs = dict(DOCS)
    Index(DictSource(docs), index_path=path).refresh()

    docs["new.md"] = ("# New\n\ntext\n", {})
    store = SQLiteStore(path)

    def failing_add(result, vectors=None):
        raise RuntimeError("disk full")

    original = store.add
    store.add = failing_add
    index = Index(DictSource(docs), store=store)
    with pytest.raises(RuntimeError, match="disk full"):
        index.refresh()

    store.add = original
    assert store.results("new.md") == []
    assert len(store.document_hashes()) == 3
    store.close()
    assert sqlite3.connect(path).execute("SELECT COUNT(*) FROM documents").fetchone()[0] == 3


def test_incompatible_file_is_rebuilt(tmp_path):
    path = tmp_path / "docs.sqlite"
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)")
    db.execute("INSERT INTO meta VALUES ('schema', '0')")
    db.commit()
    db.close()
    index = Index(TextSource({"a.md": "# A\n\nalpha\n"}), index_path=path)
    assert index.search("alpha")[0].chunk.document == "a.md"


def test_index_path_and_store_are_exclusive(tmp_path):
    with pytest.raises(ValueError, match="either"):
        Index(
            TextSource({}),
            index_path=tmp_path / "x.sqlite",
            store=SQLiteStore(tmp_path / "y.sqlite"),
        )
    with pytest.raises(FileNotFoundError):
        SQLiteStore(tmp_path / "missing" / "x.sqlite")


def test_keyword_weight(tmp_path):
    index = Index(
        TextSource({k: v[0] for k, v in DOCS.items()}), embedder=ToyEmbedder(), keyword_weight=0
    )
    hybrid = index.search("warranty refund", mode="hybrid")
    vector = index.search("warranty refund", mode="vector")
    assert [(r.chunk.id, r.score) for r in hybrid] == [(r.chunk.id, r.score) for r in vector]
    with pytest.raises(ValueError, match="keyword_weight"):
        Index(TextSource({}), keyword_weight=-1)
    for weight in (float("nan"), float("inf")):
        with pytest.raises(ValueError, match="keyword_weight"):
            Index(TextSource({}), keyword_weight=weight)


@pytest.mark.parametrize("table", ["documents", "meta", "users"])
def test_other_databases_are_refused_and_left_alone(tmp_path, table):
    path = tmp_path / "app.db"
    with sqlite3.connect(path) as db:
        db.execute(f"CREATE TABLE {table} (id INTEGER, body TEXT)")
        db.execute(f"INSERT INTO {table} VALUES (1, 'customer data')")
    before = path.read_bytes()
    with pytest.raises(ValueError, match="not a headingway index"):
        Index(TextSource({"a.md": "# A\n"}), index_path=path)
    assert path.read_bytes() == before


def test_files_that_are_not_databases_are_refused(tmp_path):
    path = tmp_path / "notes.md"
    path.write_text("# Notes\n\n" + "text " * 500)
    with pytest.raises(ValueError, match="not a headingway index"):
        SQLiteStore(path)
    assert path.read_text().startswith("# Notes")


class RandomEmbedder:
    identifier = "random"
    max_input_tokens = None

    def __init__(self, dimensions):
        self.dimensions = dimensions

    def embed_query(self, text):
        source = random.Random(text)
        return [source.gauss(0, 1) for _ in range(self.dimensions)]

    def embed_documents(self, texts):
        return [self.embed_query(t) for t in texts]


@pytest.fixture(params=["numpy", "python"])
def vector_math(request, monkeypatch):
    if request.param == "numpy":
        pytest.importorskip("numpy")
    else:
        monkeypatch.setattr(stores, "_np", None)


def test_reopened_file_gives_exactly_the_same_scores(tmp_path, vector_math):
    docs = {f"d{n}.md": f"# D{n}\n\ntext {n}\n" for n in range(60)}
    embedder = RandomEmbedder(50)

    def search(index):
        return [
            [(r.chunk.id, r.score) for r in index.search(q, limit=60, mode="vector")] for q in "abc"
        ]

    expected = search(Index(TextSource(docs), embedder=embedder))
    for _ in range(2):  # built, then loaded
        with Index(TextSource(docs), embedder=embedder, index_path=tmp_path / "i.sqlite") as index:
            assert search(index) == expected


@pytest.mark.parametrize("stored", ["memory", "sqlite"])
def test_vectors_take_about_four_bytes_per_number(tmp_path, vector_math, stored):
    docs = {f"d{n}.md": f"# D{n}\n\ntext {n}\n" for n in range(300)}
    path = tmp_path / "i.sqlite" if stored == "sqlite" else None
    embedder = RandomEmbedder(1000)
    if path:
        Index(TextSource(docs), embedder=embedder, index_path=path).refresh()

    tracemalloc.start()
    try:
        index = Index(TextSource(docs), embedder=embedder, index_path=path)
        index.search("text", mode="vector")
        used = tracemalloc.get_traced_memory()[0]
    finally:
        tracemalloc.stop()

    vectors = 300 * 1000 * 4
    assert vectors < used < 2 * vectors


class OfflineEmbedder(ToyEmbedder):
    def embed_documents(self, texts):
        raise EmbeddingError("server is down")


def test_an_earlier_index_file_answers_while_the_embedder_is_down(tmp_path):
    path = tmp_path / "docs.sqlite"
    docs = dict(DOCS)
    with Index(DictSource(docs), embedder=ToyEmbedder(), index_path=path) as index:
        index.refresh()

    docs["new.md"] = ("# New\n\nzebra\n", {})
    with Index(DictSource(docs), embedder=OfflineEmbedder(), index_path=path) as index:
        with pytest.warns(UserWarning, match="using the index from the last run"):
            assert index.search("warranty", mode="keyword")
        assert not index.search("zebra", mode="keyword")
        with pytest.raises(EmbeddingError):
            index.refresh()

    # Vectors of another model or other chunks must not be used.
    other = OfflineEmbedder("toy-v2")
    with Index(DictSource(docs), embedder=other, index_path=path) as index:
        for _ in range(2):
            with pytest.raises(EmbeddingError):
                index.search("warranty", mode="keyword")

    with Index(DictSource(docs), embedder=ToyEmbedder(), index_path=path) as index:
        assert index.refresh().added == ("new.md",)


def test_a_file_damaged_in_the_middle_is_refused(tmp_path):
    path = tmp_path / "docs.sqlite"
    docs = {f"d{n}.md": f"# D{n}\n\n" + f"text {n} " * 200 for n in range(20)}
    with Index(TextSource(docs), index_path=path) as index:
        index.refresh()

    data = bytearray(path.read_bytes())
    data[len(data) // 4 :] = b"\xff" * (len(data) - len(data) // 4)
    path.write_bytes(data)
    with pytest.raises(ValueError, match="is damaged"):
        Index(TextSource(docs), index_path=path)
    assert path.read_bytes() == data


def test_a_file_with_a_damaged_meta_table_is_refused(tmp_path):
    path = tmp_path / "docs.sqlite"
    with Index(TextSource({"a.md": "# A\n\ntext\n"}), index_path=path) as index:
        index.refresh()

    with sqlite3.connect(path) as db:
        (page,) = db.execute("SELECT rootpage FROM sqlite_master WHERE name = 'meta'").fetchone()
        (size,) = db.execute("PRAGMA page_size").fetchone()
    db.close()

    data = bytearray(path.read_bytes())
    data[(page - 1) * size : page * size] = b"\xff" * size
    path.write_bytes(data)
    with pytest.raises(ValueError, match="is damaged"):
        Index(TextSource({"a.md": "# A\n"}), index_path=path)


@pytest.mark.parametrize(
    "metadata",
    [
        {"a": {"$date": "nope"}},
        {"a": {"$datetime": "nope", "$$b": 1}},
        {"a": [{"$date": date(2026, 1, 1)}]},
        {"$date": "nope"},
    ],
)
def test_metadata_that_looks_like_a_stored_date_survives_a_restart(tmp_path, metadata):
    path = tmp_path / "docs.sqlite"
    source = DictSource({"a.md": ("# A\n\ntext\n", metadata)})
    with Index(source, index_path=path) as index:
        index.refresh()
    with Index(source, index_path=path) as index:
        assert index.refresh().unchanged == 1
        assert index.document("a.md").metadata == metadata


def test_dates_as_nested_field_names_are_stored_as_text(tmp_path):
    path = tmp_path / "docs.sqlite"
    text = "---\nevents:\n  2026-01-01: launch\n---\n# A\n\ntext\n"
    for _ in range(2):
        with Index(TextSource({"a.md": text}), index_path=path) as index:
            assert index.search("text")
    with Index(TextSource({"a.md": text}), index_path=path) as index:
        assert index.refresh().unchanged == 1
        assert index.document("a.md").metadata == {"events": {"2026-01-01": "launch"}}
