"""Property tests for the index, stores, tools and filters."""

import os
import tempfile

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from marksift import Document, Filter, Index, ToolResult

EXAMPLES = int(os.environ.get("HYPOTHESIS_EXAMPLES", 100))
SETTINGS = settings(
    max_examples=EXAMPLES,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow, HealthCheck.function_scoped_fixture],
)

WORDS = ["warranty", "hub", "sensor", "error", "BL-307", "price", "über", "the", "is"]
TEXT = st.lists(st.sampled_from(WORDS), min_size=1, max_size=12).map(" ".join)
DOC = st.builds(
    lambda title, paras, lang: (
        f"---\nlang: {lang}\n---\n# {title}\n\n" + "\n\n## Part\n\n".join(paras)
    ),
    TEXT,
    st.lists(TEXT, min_size=1, max_size=4),
    st.sampled_from(["en", "de"]),
)
NAMES = st.sampled_from(["a.md", "b.md", "dir/c.md", "dir/d.md", "e.md"])
CORPUS = st.dictionaries(NAMES, DOC, max_size=5)
QUERIES = st.lists(
    st.one_of(TEXT, st.just('"warranty hub"'), st.just("BL-307")), min_size=1, max_size=4
)


class Source:
    def __init__(self, docs):
        self.docs = docs

    def documents(self):
        return [Document(name, text) for name, text in sorted(self.docs.items())]


def snapshot(index, queries):
    chunks = [(c.id, c.text, c.start_line, c.end_line) for c in index.chunks()]
    searches = [
        [(r.chunk.id, round(r.score, 9)) for r in index.search(q, limit=10)] for q in queries
    ]
    filtered = [r.chunk.id for r in index.search("hub sensor", filters={"lang": "de"}, limit=10)]
    return chunks, searches, filtered


@SETTINGS
@given(CORPUS, CORPUS, QUERIES)
def test_incremental_refresh_matches_a_fresh_index(first, second, queries):
    """Refreshing after changes gives the same chunks and search results as a rebuild."""
    source = Source(dict(first))
    index = Index(source)
    index.refresh()
    source.docs = dict(second)
    index.refresh()
    assert snapshot(index, queries) == snapshot(Index(Source(dict(second))), queries)


@SETTINGS
@given(CORPUS, CORPUS, QUERIES)
def test_index_file_matches_memory(first, second, queries):
    """An index file, changed and reopened, behaves exactly like the in-memory index."""
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "index.sqlite")
        source = Source(dict(first))
        with Index(source, index_path=path) as index:
            index.refresh()
            source.docs = dict(second)
            index.refresh()
        with Index(source, index_path=path) as reopened:
            report = reopened.refresh()
            assert not report.added and not report.changed and not report.removed
            assert snapshot(reopened, queries) == snapshot(Index(Source(dict(second))), queries)


JSON = st.recursive(
    st.none() | st.booleans() | st.integers() | st.floats(allow_nan=False) | st.text(max_size=20),
    lambda children: (
        st.lists(children, max_size=4) | st.dictionaries(st.text(max_size=8), children, max_size=4)
    ),
    max_leaves=10,
)
ARGUMENTS = st.one_of(
    st.dictionaries(
        st.sampled_from(["query", "limit", "path", "depth", "part", "include_subsections", "lang"]),
        JSON,
        max_size=4,
    ),
    st.text(max_size=40),  # raw strings, often invalid JSON
    st.none(),
)


@SETTINGS
@given(
    CORPUS,
    st.lists(
        st.tuples(st.sampled_from(["search", "outline", "read", "delete", ""]), ARGUMENTS),
        max_size=8,
    ),
)
def test_tools_never_raise(docs, calls):
    """Whatever a model sends, tools answer with text instead of raising."""
    session = Index(Source(docs)).session(model_filters={"lang": ["en", "de"]}, max_searches=3)
    for name, arguments in calls:
        result = session.execute(name, arguments)
        assert isinstance(result, ToolResult)
        assert isinstance(result.content, str) and result.content


SPEC = st.dictionaries(
    st.sampled_from(["lang", "tags", "path", "folder", "updated", "n"]),
    st.one_of(
        JSON,
        st.dictionaries(
            st.sampled_from(
                [
                    "eq",
                    "any",
                    "all",
                    "not",
                    "gt",
                    "gte",
                    "lt",
                    "lte",
                    "after",
                    "before",
                    "glob",
                    "exists",
                    "bogus",
                ]
            ),
            JSON,
            max_size=3,
        ),
    ),
    max_size=3,
)
METADATA = st.dictionaries(st.sampled_from(["lang", "tags", "updated", "n", "x"]), JSON, max_size=4)


@SETTINGS
@given(SPEC, METADATA)
def test_filters_reject_bad_specs_and_never_fail_on_metadata(spec, metadata):
    try:
        compiled = Filter(spec)
    except (ValueError, TypeError):
        return
    assert isinstance(compiled.matches(metadata), bool)
