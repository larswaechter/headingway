"""Property tests: generated, often malformed markdown must chunk without errors or loss."""

import os

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from headingway import Document, MarkdownChunker
from headingway._text import split_lines
from headingway.tokens import estimate_tokens

WORDS = st.sampled_from(
    ["alpha", "Beta", "gamma", "BL-307", "über", "naïve", "日本語", "🌱", "x" * 40, "a.", "b!"]
)
INLINE = st.lists(WORDS, min_size=1, max_size=30).map(" ".join)
TITLE = st.one_of(
    INLINE,
    st.just(""),
    st.just("Setup"),  # duplicates
    st.sampled_from(
        [
            "`code` title",
            "**bold**",
            "[link](x.md)",
            "#hash",
            "a/b c?d",
            "T { #setup }",
            "T {#setup-1}",
        ]
    ),
)


@st.composite
def heading(draw):
    level = draw(st.integers(1, 7))  # 7 is not a heading
    return "#" * level + " " + draw(TITLE)


@st.composite
def setext(draw):
    return draw(INLINE) + "\n" + draw(st.sampled_from(["===", "---", "-"]))


@st.composite
def table(draw):
    cols = draw(st.integers(1, 5))
    rows = draw(st.integers(0, 40))
    header = "| " + " | ".join(f"h{i}" for i in range(cols)) + " |"
    sep = "|" + "---|" * cols
    body = [
        "| " + " | ".join(draw(WORDS) for _ in range(draw(st.integers(1, cols + 1)))) + " |"
        for _ in range(rows)
    ]
    return "\n".join([header, sep, *body])


@st.composite
def fence(draw):
    marker = draw(st.sampled_from(["```", "~~~", "````"]))
    lines = draw(
        st.lists(st.one_of(INLINE, st.just("# not a heading"), st.just("```")), max_size=60)
    )
    closed = draw(st.booleans())
    return "\n".join(
        [marker + draw(st.sampled_from(["", "python"])), *lines, *([marker] if closed else [])]
    )


@st.composite
def listing(draw):
    items = draw(st.lists(INLINE, min_size=1, max_size=15))
    return "\n".join(
        ("  " * draw(st.integers(0, 3))) + draw(st.sampled_from(["- ", "* ", "1. "])) + item
        for item in items
    )


LONG_LINE = st.one_of(
    st.integers(200, 3000).map(lambda n: "word " * n),
    st.integers(200, 6000).map(lambda n: "x" * n),  # no spaces at all
    st.integers(50, 500).map(lambda n: "Sentence one. " * n),
)

BLOCK = st.one_of(
    INLINE,
    heading(),
    setext(),
    table(),
    fence(),
    listing(),
    LONG_LINE,
    INLINE.map(lambda t: "> " + t),
    INLINE.map(lambda t: "    " + t),  # indented code
    st.just("<div>\n<b>html</b>\n</div>"),
    st.just("---"),
    st.just(""),
    st.text(max_size=80),  # anything at all
)

FRONTMATTER = st.sampled_from(
    [
        "",
        "---\ntitle: T\ntags: [a, b]\n---\n",
        "---\nnot: [valid\n---\n",
        "---\n- a list\n---\n",
        "---\nunclosed: true\n",
    ]
)


@st.composite
def markdown(draw):
    blocks = draw(st.lists(BLOCK, max_size=25))
    text = draw(FRONTMATTER) + "\n\n".join(blocks)
    newline = draw(st.sampled_from(["\n", "\r\n", "\r"]))
    return text.replace("\n", newline)


CHUNKERS = st.builds(
    MarkdownChunker,
    chunk_size=st.sampled_from([20, 60, 200, 500]),
    chunk_overlap=st.sampled_from([0, 5, 15]),
    include_headings=st.booleans(),
)

# HYPOTHESIS_EXAMPLES=5000 pytest tests/test_chunking_properties.py searches deeper.
SETTINGS = settings(
    max_examples=int(os.environ.get("HYPOTHESIS_EXAMPLES", 300)),
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)


@SETTINGS
@given(markdown(), CHUNKERS)
def test_chunks_are_well_formed(text, chunker):
    document = Document("doc.md", text)
    result = chunker.chunk(document)
    lines = split_lines(text)

    section_ids = [s.id for s in result.sections]
    assert len(section_ids) == len(set(section_ids))
    assert result.sections[0].id == "doc.md" and result.sections[0].level == 0
    known = set(section_ids)
    for section in result.sections[1:]:
        assert section.parent_id in known
        assert 1 <= section.level <= 6

    chunk_ids = [c.id for c in result.chunks]
    assert len(chunk_ids) == len(set(chunk_ids))
    for chunk in result.chunks:
        assert chunk.section_id in known
        assert 1 <= chunk.start_line <= chunk.end_line <= len(lines)
        assert chunk.text.strip()
        prefix = (
            " > ".join(chunk.heading_path or ("doc.md",)) + "\n\n"
            if chunker.include_headings
            else ""
        )
        limit = max(chunker.chunk_size, estimate_tokens(prefix) + chunker.chunk_size // 4)
        assert chunk.token_count <= limit, (chunk.token_count, limit)


@SETTINGS
@given(markdown(), CHUNKERS)
def test_no_short_line_is_lost(text, chunker):
    """Every line that fits in a chunk appears verbatim in one (long lines may be split)."""
    result = chunker.chunk(Document("doc.md", text))
    body = "\n".join(c.text for c in result.chunks)
    lines = split_lines(text)
    from headingway._frontmatter import split_frontmatter

    start = split_frontmatter(lines).body_start
    heading_lines = {s.start_line for s in result.sections[1:]}
    for number, line in enumerate(lines[start:], start=start + 1):
        stripped = line.strip()
        if not stripped or number in heading_lines or number - 1 in heading_lines:
            continue  # headings live in the prefix; setext underlines follow them
        if stripped in {"===", "---", "-", "***", "```", "~~~", "````"}:
            continue

        section = max(
            (s for s in result.sections if s.start_line <= number),
            key=lambda s: (s.start_line, s.position),
        )
        prefix = " > ".join(section.heading_path or ("doc.md",)) + "\n\n"
        size = chunker.chunk_size
        budget = (
            max(size - estimate_tokens(prefix), size // 4) if chunker.include_headings else size
        )
        if estimate_tokens(line) > budget // 2 - 10:
            continue  # may be split; repeated table headers and fences take room too

        assert stripped in body, (number, line)


@settings(max_examples=100, deadline=None)
@given(markdown())
def test_chunking_is_deterministic(text):
    chunker = MarkdownChunker(chunk_size=60, chunk_overlap=10)
    document = Document("doc.md", text)
    assert chunker.chunk(document) == chunker.chunk(document)
