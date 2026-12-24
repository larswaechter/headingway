import time

import pytest

from headingway import Document, MarkdownChunker, github_slug


def chunk(text: str, name: str = "doc.md", **settings):
    return MarkdownChunker(**settings).chunk(Document(name, text))


def paths(result):
    return [c.heading_path for c in result.chunks]


ABCD = "# A\n\ntext a\n\n## B\n\ntext b\n\n### C\n\ntext c\n\n## D\n\ntext d\n"


def test_each_heading_starts_its_own_chunk():
    result = chunk(ABCD)
    assert paths(result) == [("A",), ("A", "B"), ("A", "B", "C"), ("A", "D")]
    assert [c.text for c in result.chunks] == [
        "A\n\ntext a",
        "A > B\n\ntext b",
        "A > B > C\n\ntext c",
        "A > D\n\ntext d",
    ]


def test_sibling_sections_never_share_a_chunk():
    for c in chunk(ABCD, chunk_size=10_000).chunks:
        assert not ("text b" in c.text and "text d" in c.text)


def test_section_tree():
    sections = {s.id: s for s in chunk(ABCD).sections}
    assert list(sections) == ["doc.md", "doc.md#a", "doc.md#b", "doc.md#c", "doc.md#d"]
    assert sections["doc.md"].level == 0 and sections["doc.md"].parent_id is None
    assert sections["doc.md#a"].parent_id == "doc.md"
    assert sections["doc.md#c"].parent_id == "doc.md#b"
    assert sections["doc.md#d"].parent_id == "doc.md#a"
    assert (sections["doc.md#b"].start_line, sections["doc.md#b"].end_line) == (5, 7)
    assert (sections["doc.md#d"].start_line, sections["doc.md#d"].end_line) == (13, 15)


def test_heading_without_text_has_a_section_but_no_chunk():
    result = chunk("# A\n\n## B\n\ntext b\n")
    assert [s.id for s in result.sections] == ["doc.md", "doc.md#a", "doc.md#b"]
    assert paths(result) == [("A", "B")]


def test_hash_in_code_block_is_not_a_heading():
    result = chunk("# A\n\n```sh\n# install\npip install x\n```\n")
    assert [s.title for s in result.sections] == ["doc.md", "A"]
    assert "# install" in result.chunks[0].text


def test_setext_headings():
    result = chunk("Title\n=====\n\ntext\n\nSub\n---\n\nmore\n")
    assert paths(result) == [("Title",), ("Title", "Sub")]


def test_skipped_levels():
    assert paths(chunk("# A\n\n### C\n\ntext\n")) == [("A", "C")]


def test_text_before_first_heading_is_labelled_with_document_name():
    result = chunk("Intro\n\n# A\n\ntext\n", name="guides/setup.md")
    first = result.chunks[0]
    assert first.section_id == "guides/setup.md"
    assert first.heading_path == ()
    assert first.text == "guides/setup.md\n\nIntro"


def test_include_headings_off():
    result = chunk(ABCD, include_headings=False)
    assert result.chunks[1].text == "text b"
    assert result.chunks[1].heading_path == ("A", "B")


def test_heading_formatting_is_removed():
    result = chunk("## **Bold** `code` &amp; [link](https://x.org)\n\ntext\n")
    assert result.sections[1].title == "Bold code & link"


@pytest.mark.parametrize(
    ("title", "slug"),
    [
        ("Card settings", "card-settings"),
        ("What's new?", "whats-new"),
        ("Über uns", "über-uns"),
        ("snake_case and kebab-case", "snake_case-and-kebab-case"),
    ],
)
def test_github_slug(title, slug):
    assert github_slug(title) == slug


def test_duplicate_headings_get_numbered_references():
    result = chunk("# Setup\n\na\n\n# Setup\n\nb\n\n# !!!\n\nc\n")
    assert [s.id for s in result.sections[1:]] == [
        "doc.md#setup",
        "doc.md#setup-1",
        "doc.md#section",
    ]


@pytest.mark.parametrize(
    ("heading", "title", "anchor"),
    [
        ("## Install FastAPI { #install }", "Install FastAPI", "install"),
        ("## Install FastAPI {#install}", "Install FastAPI", "install"),
        ("## Install FastAPI { #install } ##", "Install FastAPI", "install"),
        ("Install FastAPI { #install }\n---", "Install FastAPI", "install"),
        ("## Use `root_path` { #About_root.path }", "Use root_path", "About_root.path"),
        # Braces that belong to the title:
        ("## GET /users/{id}", "GET /users/{id}", "get-usersid"),
        ("## GET /users/{#id}", "GET /users/{#id}", "get-usersid"),
        ("## Write `{ #id }`", "Write { #id }", "write--id-"),
        ("## Set { #id } first", "Set { #id } first", "set--id--first"),
        ("## Options {a, b}", "Options {a, b}", "options-a-b"),
    ],
)
def test_heading_ids_set_by_the_author(heading, title, anchor):
    result = chunk(f"{heading}\n\ntext\n")
    section = result.sections[1]
    assert (section.title, section.heading_path) == (title, (title,))
    assert section.id == f"doc.md#{anchor}"
    assert result.chunks[0].text == f"{title}\n\ntext"


def test_heading_ids_keep_references_unique():
    result = chunk("# Setup\n\n# Other { #setup }\n\n# Again { #setup }\n\n# Last { #setup-1 }\n")
    assert [s.id for s in result.sections[1:]] == [
        "doc.md#setup-2",  # generated, so it gives way to the authors' ids
        "doc.md#setup",
        "doc.md#setup-3",
        "doc.md#setup-1",
    ]


def test_frontmatter_is_not_indexed_and_line_numbers_match_the_file():
    result = chunk("---\ntitle: X\n---\n# A\n\ntext\n")
    (c,) = result.chunks
    assert "title" not in c.text
    assert (c.start_line, c.end_line) == (6, 6)
    assert result.sections[1].start_line == 4


def test_chunks_inherit_document_metadata():
    doc = Document("doc.md", "# A\n\ntext\n", {"tags": ["x"]})
    assert MarkdownChunker().chunk(doc).chunks[0].metadata == {"tags": ["x"]}


def test_long_section_is_split_between_paragraphs_within_size():
    paragraphs = [f"Paragraph {i} " + "word " * 30 for i in range(10)]
    result = chunk("# Long\n\n" + "\n\n".join(paragraphs) + "\n", chunk_size=100, chunk_overlap=0)
    assert len(result.chunks) > 1
    assert all(c.token_count <= 100 for c in result.chunks)
    assert all(c.text.startswith("Long\n\n") for c in result.chunks)
    assert [c.id for c in result.chunks] == [f"doc.md#long:{i}" for i in range(len(result.chunks))]
    joined = "\n\n".join(c.text.removeprefix("Long\n\n") for c in result.chunks)
    assert joined == "\n\n".join(paragraphs)


def test_overlap_repeats_small_trailing_blocks():
    text = "# S\n\n" + "\n\n".join(["big " * 40, "small", "big " * 40]) + "\n"
    first, second = chunk(text, chunk_size=60, chunk_overlap=10).chunks[:2]
    assert first.text.endswith("small")
    assert second.text.removeprefix("S\n\n").startswith("small")


def test_large_table_is_split_by_rows_with_header():
    rows = "\n".join(f"| row {i} | {'x' * 40} |" for i in range(20))
    text = "# T\n\n| Name | Value |\n|---|---|\n" + rows + "\n"
    result = chunk(text, chunk_size=80, chunk_overlap=0)
    assert len(result.chunks) > 1
    for c in result.chunks:
        body = c.text.removeprefix("T\n\n").splitlines()
        assert body[:2] == ["| Name | Value |", "|---|---|"]
        assert c.token_count <= 80
    assert result.chunks[0].start_line == 5  # first row


def test_large_code_block_is_split_by_lines_with_fences():
    code = "\n".join(f"print({i}, '{'y' * 30}')" for i in range(30))
    result = chunk(f"# Code\n\n```python\n{code}\n```\n", chunk_size=80, chunk_overlap=0)
    assert len(result.chunks) > 1
    for c in result.chunks:
        body = c.text.removeprefix("Code\n\n").splitlines()
        assert body[0] == "```python" and body[-1] == "```"


def test_very_long_line_is_split_by_sentences():
    sentence = "This is a sentence with several words in it. "
    result = chunk("# P\n\n" + sentence * 40 + "\n", chunk_size=60, chunk_overlap=0)
    assert len(result.chunks) > 1
    assert all(c.token_count <= 60 for c in result.chunks)
    assert all(c.start_line == c.end_line == 3 for c in result.chunks)


def test_empty_document():
    result = chunk("")
    assert result.chunks == ()
    assert [s.id for s in result.sections] == ["doc.md"]


@pytest.mark.parametrize(("size", "overlap"), [(0, 0), (10, 10), (10, -1)])
def test_invalid_settings(size, overlap):
    with pytest.raises(ValueError):
        MarkdownChunker(chunk_size=size, chunk_overlap=overlap)


COMMENTS = """# Price <!-- old title -->

19 euros <!-- internal: 7 euros --> per month

<!--
secret block

```
secret code
```
-->

Write `<!-- shown inline -->` like this:

```html
<!-- shown in code -->
```

- item

      <!-- shown in indented code -->

## Only a comment

<!-- secret todo -->

## Open

before <!-- never closed
"""


def test_html_comments_are_left_out():
    result = chunk(COMMENTS)
    text = "\n".join(c.text for c in result.chunks)
    assert result.sections[1].title == "Price"
    assert "19 euros  per month" in text
    for hidden in ("internal", "secret", "old title"):
        assert hidden not in text

    for shown in ("shown inline", "shown in code", "shown in indented code", "never closed"):
        assert f"<!-- {shown}" in text

    assert "doc.md#only-a-comment" not in {c.section_id for c in result.chunks}
    lines = COMMENTS.split("\n")
    last = next(c for c in result.chunks if c.section_id == "doc.md#open")
    assert "before" in lines[last.start_line - 1]  # line numbers still match the file


@pytest.mark.parametrize(
    ("text", "kept"),
    [
        ("```\n<!-- a -->\n```\n\nText", True),
        ("```\n<!-- a -->\nnever closed", True),
        ("Text\n\n    <!-- a -->", True),
        ("Text\n\n\t<!-- a -->", True),
        ("- ~~~\n  <!-- a -->\n  ~~~", True),
        ("<!-- a -->\n\n```\ncode\n```", False),
        ("Text\n    <!-- a -->", False),  # an indented line continues the paragraph
        ("<!-- a\n``` --> `b`", False),  # a backtick after it: not a fence
    ],
)
def test_comments_stay_only_in_code(text, kept):
    chunks = chunk(text).chunks
    assert any("<!--" in c.text for c in chunks) == kept


def test_many_unclosed_comments_are_fast():
    started = time.perf_counter()
    chunk("# A\n\n<!-- closed -->\n\n" + "<!-- x\n" * 20000)
    assert time.perf_counter() - started < 5
