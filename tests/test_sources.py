import os

import pytest

from marksift import (
    Document,
    FileSource,
    FolderSource,
    Index,
    SkippedDocument,
    Source,
    TextSource,
)


def write(path, text="# Title\n\ntext\n"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def names(source):
    return [d.name for d in source.documents()]


def test_folder_source_finds_markdown_recursively_in_order(tmp_path):
    write(tmp_path / "b.md")
    write(tmp_path / "a.md")
    write(tmp_path / "guides" / "setup.md")
    write(tmp_path / "notes.txt")
    assert names(FolderSource(tmp_path)) == ["a.md", "b.md", "guides/setup.md"]


def test_folder_source_excludes_hidden_and_node_modules(tmp_path):
    write(tmp_path / "a.md")
    write(tmp_path / ".hidden.md")
    write(tmp_path / ".git" / "x.md")
    write(tmp_path / "pkg" / "node_modules" / "lib" / "readme.md")
    assert names(FolderSource(tmp_path)) == ["a.md"]


def test_folder_source_include_exclude_and_prefix(tmp_path):
    write(tmp_path / "guides" / "a.md")
    write(tmp_path / "guides" / "drafts" / "b.md")
    write(tmp_path / "other" / "c.md")
    source = FolderSource(
        tmp_path, include=["guides/**/*.md"], exclude=["**/drafts/**"], prefix="docs"
    )
    assert names(source) == ["docs/guides/a.md"]


def test_folder_source_reads_frontmatter(tmp_path):
    write(tmp_path / "a.md", "---\ntags: Billing, cards\nlang: de\n---\n# A\n")
    (doc,) = FolderSource(tmp_path).documents()
    assert doc.metadata == {"tags": ["Billing", "cards"], "lang": "de"}
    assert doc.text.startswith("---")


def test_invalid_frontmatter_warns_and_keeps_document(tmp_path):
    write(tmp_path / "a.md", "---\ntags: [unclosed\n---\n# A\n")
    with pytest.warns(UserWarning, match="a.md"):
        (doc,) = FolderSource(tmp_path).documents()
    assert list(doc.metadata) == ["frontmatter_error"]


def test_invalid_utf8_is_skipped(tmp_path):
    (tmp_path / "bad.md").write_bytes(b"\xff\xfe\x00bad")
    write(tmp_path / "good.md")
    items = list(FolderSource(tmp_path).documents())
    assert items[0] == SkippedDocument("bad.md", "not valid UTF-8")
    assert isinstance(items[1], Document)


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="symlinks not supported")
def test_links_outside_the_folder_are_skipped(tmp_path):
    outside = tmp_path / "outside.md"
    write(outside)
    root = tmp_path / "docs"
    write(root / "a.md")
    try:
        (root / "link.md").symlink_to(outside)
    except OSError:
        pytest.skip("cannot create symlinks")
    items = list(FolderSource(root).documents())
    assert SkippedDocument("link.md", "link points outside the folder") in items


def test_folder_source_requires_a_folder(tmp_path):
    with pytest.raises(NotADirectoryError):
        list(FolderSource(tmp_path / "missing").documents())


def test_file_source_names_relative_to_common_folder(tmp_path):
    write(tmp_path / "docs" / "a.md")
    write(tmp_path / "docs" / "sub" / "b.md")
    source = FileSource([tmp_path / "docs" / "a.md", tmp_path / "docs" / "sub" / "b.md"])
    assert names(source) == ["a.md", "sub/b.md"]


def test_file_source_with_root_and_missing_file(tmp_path):
    write(tmp_path / "docs" / "a.md")
    source = FileSource([tmp_path / "docs" / "a.md", tmp_path / "docs" / "gone.md"], root=tmp_path)
    items = list(source.documents())
    assert items[0].name == "docs/a.md"
    assert items[1] == SkippedDocument("docs/gone.md", "file not found")


def test_text_source_from_mapping_with_metadata():
    source = TextSource(
        {"faq.md": "---\nlang: en\n---\n# FAQ\n", "about.md": "# About\n"},
        metadata={"faq.md": {"lang": "de", "team": "support"}},
    )
    docs = {d.name: d for d in source.documents()}
    assert docs["faq.md"].metadata == {"lang": "de", "team": "support"}
    assert docs["about.md"].metadata == {}


def test_text_source_from_documents_and_duplicates():
    source = TextSource([Document("a.md", "# A\n", {"x": 1})])
    assert [d.metadata for d in source.documents()] == [{"x": 1}]
    with pytest.raises(ValueError, match="Duplicate"):
        TextSource([Document("a.md", "a"), Document("a.md", "b")])
    with pytest.raises(ValueError, match="unknown"):
        TextSource({"a.md": "a"}, metadata={"b.md": {}})


def test_content_hash_covers_text_and_metadata():
    assert Document("a.md", "x").content_hash == Document("a.md", "x").content_hash
    assert Document("a.md", "x").content_hash != Document("a.md", "y").content_hash
    assert Document("a.md", "x").content_hash != Document("a.md", "x", {"k": 1}).content_hash
    assert Document("a.md", "x", {1: "a", "b": 2}).content_hash  # mixed key types


def test_empty_document_name_is_rejected():
    with pytest.raises(ValueError):
        Document(" ", "text")


def test_custom_source():
    class Notes:
        def documents(self):
            yield Document("db/1.md", "# Note\n")
            yield SkippedDocument("db/2.md", "empty")

    assert isinstance(Notes(), Source)
    assert isinstance(FolderSource("."), Source)


def test_byte_order_mark_does_not_hide_frontmatter():
    from marksift import TextSource

    (document,) = TextSource({"a.md": "\ufeff---\ntitle: T\n---\n# A\n\ntext\n"}).documents()
    assert document.metadata == {"title": "T"}
    assert not document.text.startswith("\ufeff")


def test_yaml_alias_bomb_is_rejected_quickly():
    import time
    import warnings

    from marksift import TextSource

    levels = ["a: &a [x,x,x,x,x,x,x,x,x]"]
    for prev, name in zip("abcdefghi", "bcdefghij", strict=True):
        levels.append(f"{name}: &{name} [" + ",".join([f"*{prev}"] * 9) + "]")
    text = "---\n" + "\n".join(levels) + "\n---\n# A\n\ntext\n"
    started = time.perf_counter()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        (document,) = TextSource({"bomb.md": text}).documents()
    assert time.perf_counter() - started < 2
    assert list(document.metadata) == ["frontmatter_error"]
    assert "more than 10,000 values" in str(caught[0].message)


def test_impossible_date_in_frontmatter_does_not_fail_the_index():
    text = "---\nupdated: 2026-02-30\n---\n# A\n"
    with pytest.warns(UserWarning, match="a.md: invalid YAML"):
        (document,) = TextSource({"a.md": text}).documents()
    assert list(document.metadata) == ["frontmatter_error"]


def test_file_name_that_is_not_utf8_is_skipped(tmp_path):
    from marksift.sources import _read_file

    write(tmp_path / "a.md", "# A\n")
    skipped = _read_file(tmp_path / "a.md", "caf\udce9.md")
    assert skipped == SkippedDocument("caf\ufffd.md", "file name is not valid UTF-8")


class YieldsDocuments:
    def __init__(self, *documents):
        self._documents = documents

    def documents(self):
        yield from self._documents


def test_custom_source_reads_frontmatter():
    text = "---\naudience: internal\nlang: en\n---\n# Pay\n\nSalary bands.\n"
    index = Index(YieldsDocuments(Document("pay.md", text, {"lang": "de"})))
    assert index.document("pay.md").metadata == {"audience": "internal", "lang": "de"}
    assert index.search("salary", filters={"audience": {"not": "internal"}}) == []
    assert index.refresh().unchanged == 1


def test_custom_source_with_invalid_frontmatter_stays_hidden():
    index = Index(YieldsDocuments(Document("pay.md", "---\na: [\n---\n# Pay\n\nSalary.\n")))
    with pytest.warns(UserWarning, match="invalid YAML"):
        index.refresh()
    assert index.search("salary", filters={"audience": {"not": "internal"}}) == []
